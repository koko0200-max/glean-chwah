"""DuckDB-backed Frame and Backend.

DuckDB runs columnar aggregation directly on Parquet / Arrow without pulling
the full dataset into Python memory, which is what makes the engine scale to
100M+ rows. ``duckdb`` is an *optional* dependency: this module lazy-imports
it so importing the substrate never fails when it is absent — callers simply
get the pandas backend via the registry fallback.
"""

from __future__ import annotations

import uuid

import numpy as np
import pandas as pd

from .aggregator import default_registry
from .base import Backend, Frame, Predicate, UnsupportedBackendError


def _require_duckdb():
    try:
        import duckdb  # noqa: F401
    except Exception as exc:  # pragma: no cover - exercised only without duckdb
        raise UnsupportedBackendError(
            "duckdb is not installed; install with `pip install duckdb` or use the pandas backend."
        ) from exc
    return __import__("duckdb")


def _lit(value) -> str:
    """Render a Python value as a SQL literal (safe for trusted internal specs)."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return "'" + str(value).replace("'", "''") + "'"


def _parquet_dtypes(path: str) -> dict:
    """Read a Parquet file's column dtypes (metadata only) for dtype re-casting."""
    try:
        import pyarrow.parquet as pq

        schema = pq.read_schema(path)
        return {f.name: f.type.to_pandas_dtype() for f in schema}
    except Exception as _exc:
        return {}


class DuckDBFrame(Frame):
    """A :class:`Frame` backed by a DuckDB relation."""

    def __init__(self, relation: object, alias: str | None = None) -> None:
        object.__setattr__(self, "id", uuid.uuid4().hex)
        self._rel = relation
        self._alias = alias or ("t" + uuid.uuid4().hex[:8])
        self._df_cache: pd.DataFrame | None = None
        self._dtypes: dict = {}
        if isinstance(relation, pd.DataFrame):
            self._df_cache = relation.reset_index(drop=True)
            self._dtypes = {c: relation[c].dtype for c in relation.columns}

    def _run(self, sql: str) -> DuckDBFrame:
        new = DuckDBFrame.__new__(DuckDBFrame)
        object.__setattr__(new, "id", uuid.uuid4().hex)
        new._rel = self._rel.query(self._alias, sql)
        new._alias = self._alias
        new._df_cache = None
        new._dtypes = self._dtypes
        return new

    @property
    def nrows(self) -> int:
        return self._rel.count("*")

    @property
    def columns(self) -> list[str]:
        return list(self._rel.columns)

    def filter(self, predicates: list[Predicate]) -> DuckDBFrame:
        if not predicates:
            return self
        parts: list[str] = []
        for p in predicates:
            c = f'"{p.column}"'
            if p.op == "in":
                vals = ", ".join(_lit(v) for v in p.value)
                parts.append(f"{c} IN ({vals})")
            else:
                sym = {"==": "=", "!=": "<>", "<": "<", ">": ">", "<=": "<=", ">=": ">="}[p.op]
                parts.append(f"{c} {sym} {_lit(p.value)}")
        where = " AND ".join(parts)
        return self._run(f"SELECT * FROM {self._alias} WHERE {where}")

    def group_aggregate(
        self, group_cols: list[str], measure: str, agg: str, sort: bool = True
    ) -> pd.DataFrame:
        spec = default_registry().resolve(agg)
        valid = [c for c in group_cols if c in self.columns]
        measure_sql = f'{spec.sql(measure)} AS "{measure}"'
        if not valid:
            sql = f"SELECT {measure_sql} FROM {self._alias}"
        else:
            group_sql = ", ".join(f'"{c}"' for c in valid)
            sql = f"SELECT {group_sql}, {measure_sql} FROM {self._alias} GROUP BY {group_sql}"
            if sort:
                sql += f" ORDER BY {group_sql}"
        df = self._run(sql)._rel.df()
        df.columns = [str(c) for c in df.columns]
        df = self._recast(df, measure, agg)
        return df.reset_index(drop=True)

    def _recast(self, df: pd.DataFrame, measure: str, agg: str) -> pd.DataFrame:
        """Cast the aggregated measure back to its source dtype so results match
        the legacy pandas aggregation exactly (DuckDB returns BIGINT/float for
        aggregates even when the source is a narrow int)."""
        if measure in self._dtypes:
            src = self._dtypes[measure]
            if np.issubdtype(src, np.integer):
                if agg in ("sum", "count"):
                    df[measure] = df[measure].astype("int64")
                elif agg in ("min", "max"):
                    df[measure] = df[measure].astype(src)
        return df

    def _recast_pivot(self, df, rows, columns, measure, agg):
        if (
            measure in self._dtypes
            and np.issubdtype(self._dtypes[measure], np.integer)
            and agg in ("sum", "count")
        ):
            dimset = set(rows) | {columns}
            for col in df.columns:
                if col not in dimset:
                    df[col] = df[col].astype("int64")
        return df

    def pivot(
        self,
        rows: list[str],
        columns: str,
        measure: str,
        agg: str,
        fill_value: float = 0.0,
    ) -> pd.DataFrame:
        spec = default_registry().resolve(agg)
        idx = [c for c in rows if c in self.columns]
        if len(idx) < 1 or columns not in self.columns:
            return self.to_pandas()[[c for c in (idx + [columns]) if c in self.columns]]
        idx_sql = ", ".join(f'"{c}"' for c in idx)
        sql = f'PIVOT {self._alias} ON "{columns}" INDEX BY {idx_sql} USING {spec.sql(measure)}'
        try:
            df = self._run(sql)._rel.df().fillna(fill_value)
        except Exception as _exc:
            return PandasFrame(self.to_pandas()).pivot(rows, columns, measure, agg, fill_value)
        df.columns = [str(c) for c in df.columns]
        df = self._recast_pivot(df, rows, columns, measure, agg)
        return df.reset_index(drop=True)

    def to_pandas(self) -> pd.DataFrame:
        if self._df_cache is None:
            self._df_cache = self._rel.df()
        return self._df_cache


# Local import kept at bottom to avoid a hard dependency at module load time.
from .pandas_frame import PandasFrame  # noqa: E402


class DuckDBBackend(Backend):
    """Backend that materialises :class:`DuckDBFrame` objects."""

    name = "duckdb"

    def from_pandas(self, df: pd.DataFrame) -> DuckDBFrame:
        _require_duckdb()
        import duckdb

        frame = DuckDBFrame(duckdb.df(df))
        frame._dtypes = {c: df[c].dtype for c in df.columns}
        return frame

    def from_parquet(self, path: str) -> DuckDBFrame:
        _require_duckdb()
        import duckdb

        frame = DuckDBFrame(duckdb.read_parquet(path))
        frame._dtypes = _parquet_dtypes(path)
        return frame

    def from_sql(self, query: str, conn: object) -> DuckDBFrame:
        _require_duckdb()
        import duckdb

        con = duckdb.connect(conn) if isinstance(conn, str) else duckdb
        return DuckDBFrame(con.sql(query))
