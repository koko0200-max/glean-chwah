"""Pandas-backed Frame and Backend.

This is the always-available backend (pandas is a hard dependency). It is also
the automatic fallback when DuckDB / Arrow are not installed, so the whole
engine keeps working on a minimal install.
"""

from __future__ import annotations

import uuid

import pandas as pd

from .aggregator import default_registry
from .base import Backend, Frame, Predicate


class PandasFrame(Frame):
    """A :class:`Frame` backed by a pandas DataFrame."""

    def __init__(self, df: pd.DataFrame) -> None:
        object.__setattr__(self, "id", uuid.uuid4().hex)
        self._df = df.reset_index(drop=True)

    @property
    def nrows(self) -> int:
        return len(self._df)

    @property
    def columns(self) -> list[str]:
        return list(self._df.columns)

    def filter(self, predicates: list[Predicate]) -> PandasFrame:
        d = self._df
        for p in predicates:
            if p.column not in d.columns:
                continue
            col = d[p.column]
            if p.op == "in":
                d = d[col.isin(list(p.value))]
            elif p.op == "==":
                d = d[col == p.value]
            elif p.op == "!=":
                d = d[col != p.value]
            elif p.op == ">":
                d = d[col > p.value]
            elif p.op == "<":
                d = d[col < p.value]
            elif p.op == ">=":
                d = d[col >= p.value]
            elif p.op == "<=":
                d = d[col <= p.value]
        return PandasFrame(d)

    def group_aggregate(
        self, group_cols: list[str], measure: str, agg: str, sort: bool = True
    ) -> pd.DataFrame:
        df = self._df
        spec = default_registry().resolve(agg)
        g = [c for c in group_cols if c in df.columns]
        if not g:
            pa = spec.pandas_agg
            if callable(pa):
                val = pa(df[measure]) if measure in df.columns else 0
            else:
                val = getattr(df[measure], pa)() if measure in df.columns else 0
            return pd.DataFrame({measure: [val]})
        res = df.groupby(g, as_index=False)[measure].agg(spec.pandas_agg)
        # a callable agg renames the column; pin the measure name back.
        res.columns = list(res.columns[:-1]) + [measure]
        if sort:
            res = res.sort_values(g).reset_index(drop=True)
        res = res.reset_index(drop=True)
        res.columns = [str(c) for c in res.columns]
        return res

    def pivot(
        self,
        rows: list[str],
        columns: str,
        measure: str,
        agg: str,
        fill_value: float = 0.0,
    ) -> pd.DataFrame:
        df = self._df
        spec = default_registry().resolve(agg)
        all_dims = [c for c in list(rows) + [columns] if c in df.columns]
        if len(all_dims) < 2:
            return pd.DataFrame({measure: df[measure] if measure in df.columns else []})
        res = (
            df.pivot_table(
                index=list(rows),
                columns=columns,
                values=measure,
                aggfunc=spec.pandas_agg,
            )
            .fillna(fill_value)
            .reset_index()
        )
        res.columns = [str(c) for c in res.columns]
        return res

    def to_pandas(self) -> pd.DataFrame:
        return self._df


class PandasBackend(Backend):
    """Backend that materialises :class:`PandasFrame` objects."""

    name = "pandas"

    def from_pandas(self, df: pd.DataFrame) -> PandasFrame:
        return PandasFrame(df)

    def from_parquet(self, path: str) -> PandasFrame:
        return PandasFrame(pd.read_parquet(path))

    def from_sql(self, query: str, conn: object) -> PandasFrame:
        return PandasFrame(pd.read_sql(query, conn))
