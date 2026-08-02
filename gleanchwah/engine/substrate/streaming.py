"""Chunked streaming reader for files larger than memory (P1-4).

Reads CSV / Parquet in row-batches so the engine can aggregate over datasets
that do not fit in RAM. When DuckDB is available it is used to *scan the file
without materialising it in Python* — aggregations are pushed down into DuckDB
and run out-of-core against the on-disk file (the "DuckDB acceleration" path).
When DuckDB is not installed we fall back to pyarrow streaming (Parquet) /
pandas ``chunksize`` (CSV), still processing one chunk at a time.

The reader is intentionally backend-agnostic: it produces plain ``pd.DataFrame``
chunks and aggregated frames, which the OLAP layer (:class:`DataCube`,
:class:`MolapCube`) consumes without caring how the bytes were fetched.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pandas as pd

from .aggregator import SubstrateError, default_registry

_PARQUET_EXTS = {".parquet", ".pq", ".parq"}


def _is_parquet(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in _PARQUET_EXTS


class ChunkedReader:
    """Stream a CSV / Parquet file in chunks, with DuckDB-accelerated aggregation.

    Args:
        path: Path to a ``.csv`` / ``.tsv`` / ``.parquet`` file.
        chunk_size: Rows per chunk when yielding via :meth:`iter_chunks`.
        backend: ``"duckdb"`` (default, if DuckDB is installed) uses DuckDB for
            out-of-core scans and aggregation; ``"pandas"`` forces the pure-python
            fallback (pyarrow / pandas chunksize).
    """

    def __init__(
        self,
        path: str,
        chunk_size: int = 100_000,
        backend: str = "duckdb",
    ) -> None:
        if not os.path.exists(path):
            raise SubstrateError(f"File not found: {path}")
        self.path = path
        self.chunk_size = int(chunk_size)
        self._ext = os.path.splitext(path)[1].lower()
        self._is_pq = _is_parquet(path)
        self._scan_fn = "read_parquet" if self._is_pq else "read_csv_auto"
        from .registry import HAS_DUCKDB

        self._use_duckdb = (backend != "pandas") and HAS_DUCKDB

    # ── schema / metadata ─────────────────────────────────────────────────
    def columns(self) -> list[str]:
        """Column names of the underlying file (cheap; does not load data)."""
        if self._is_pq:
            import pyarrow.parquet as pq

            return list(pq.read_schema(self.path).names)
        return list(pd.read_csv(self.path, nrows=0).columns)

    def row_count(self) -> int:
        """Total row count, computed out-of-core."""
        if self._use_duckdb:
            import duckdb

            con = duckdb.connect()
            n = con.execute(f"SELECT COUNT(*) FROM {self._scan_fn}(?)", [self.path]).fetchone()[0]
            return int(n)
        total = 0
        for chunk in self._iter_chunks_fallback():
            total += len(chunk)
        return total

    # ── chunk iteration ───────────────────────────────────────────────────
    def iter_chunks(self) -> Iterator[pd.DataFrame]:
        """Yield the file row-batch by row-batch (out-of-core)."""
        if self._use_duckdb:
            yield from self._iter_chunks_duckdb()
        else:
            yield from self._iter_chunks_fallback()

    def _iter_chunks_duckdb(self) -> Iterator[pd.DataFrame]:
        import duckdb

        con = duckdb.connect()
        rel = con.execute(f"SELECT * FROM {self._scan_fn}(?)", [self.path])
        while True:
            chunk = rel.fetch_df_chunk(self.chunk_size)
            if chunk.shape[0] == 0:  # DuckDB signals exhaustion with an empty frame
                break
            yield chunk

    def _iter_chunks_fallback(self) -> Iterator[pd.DataFrame]:
        if self._is_pq:
            import pyarrow.parquet as pq

            pf = pq.ParquetFile(self.path)
            for batch in pf.iter_batches(batch_size=self.chunk_size):
                yield batch.to_pandas()
        else:
            yield from pd.read_csv(self.path, chunksize=self.chunk_size)

    # ── DuckDB-accelerated aggregation (the core "acceleration") ──────────
    def aggregate(
        self,
        group_cols: list[str],
        measure: str,
        agg: str = "sum",
        filters: dict[str, Any] | None = None,
    ) -> pd.DataFrame:
        """Aggregate *over the file* without loading it into Python memory.

        For the DuckDB path this compiles a single ``GROUP BY`` SQL statement and
        runs it out-of-core against the on-disk file. For the fallback path it
        streams chunks and combines distributive partial aggregates.

        Returns a DataFrame with columns ``group_cols + [measure]``.
        """
        group_cols = list(group_cols)
        if self._use_duckdb:
            return self._aggregate_duckdb(group_cols, measure, agg, filters)
        return self._aggregate_fallback(group_cols, measure, agg, filters)

    def _where_clause(self, filters: dict[str, Any] | None) -> tuple[str, list[Any]]:
        if not filters:
            return "", []
        parts: list[str] = []
        params: list[Any] = []
        for col, val in filters.items():
            if isinstance(val, list):
                ph = ",".join("?" for _ in val)
                parts.append(f'"{col}" IN ({ph})')
                params.extend(val)
            else:
                parts.append(f'"{col}" = ?')
                params.append(val)
        return "WHERE " + " AND ".join(parts), params

    def _aggregate_duckdb(
        self,
        group_cols: list[str],
        measure: str,
        agg: str,
        filters: dict[str, Any] | None,
    ) -> pd.DataFrame:
        import duckdb

        if agg not in default_registry().names():
            raise SubstrateError(f"Unknown aggregation: {agg}")
        agg_expr = default_registry().resolve(agg).sql(measure)
        where, where_params = self._where_clause(filters)
        params: list[Any] = [self.path, *where_params]

        if group_cols:
            grp = ", ".join(f'"{c}"' for c in group_cols)
            sql = (
                f'SELECT {grp}, {agg_expr} AS "{measure}" '
                f"FROM {self._scan_fn}(?) {where} GROUP BY {grp}"
            )
        else:
            sql = f'SELECT {agg_expr} AS "{measure}" FROM {self._scan_fn}(?) {where}'
        con = duckdb.connect()
        out = con.execute(sql, params).df()
        out.columns = [str(c) for c in out.columns]
        return out

    def _aggregate_fallback(
        self,
        group_cols: list[str],
        measure: str,
        agg: str,
        filters: dict[str, Any] | None,
    ) -> pd.DataFrame:
        # The pure-python fallback can only stream-combine *distributive* aggs.
        if agg not in ("sum", "count", "min", "max", "avg", "mean"):
            raise SubstrateError(
                "Fallback streaming only supports distributive aggregations "
                "(sum/count/min/max/avg); install DuckDB for the full set."
            )
        sums = None
        counts = None
        mins = None
        maxs = None
        for chunk in self._iter_chunks_fallback():
            for col, val in (filters or {}).items():
                if col in chunk.columns:
                    chunk = (
                        chunk[chunk[col].isin(val)]
                        if isinstance(val, list)
                        else chunk[chunk[col] == val]
                    )
            if chunk.empty or measure not in chunk.columns:
                continue
            g = chunk.groupby(list(group_cols))[measure]
            s = g.sum()
            c = g.count()
            mn = g.min()
            mx = g.max()
            sums = s if sums is None else sums.add(s, fill_value=0)
            counts = c if counts is None else counts.add(c, fill_value=0)
            mins = mn if mins is None else mins.combine(mn, min)
            maxs = mx if maxs is None else maxs.combine(mx, max)

        def _derive() -> pd.Series:
            if agg == "sum":
                return sums
            if agg in ("count",):
                return counts
            if agg == "min":
                return mins
            if agg == "max":
                return maxs
            return sums / counts  # avg / mean

        if not group_cols:
            val = 0.0 if sums is None else float(_derive().iloc[0])
            return pd.DataFrame({measure: [val]})

        val = _derive().reset_index(drop=True)
        out = sums.reset_index()
        out[measure] = val
        return out[[*group_cols, measure]]

    # ── pivot (crosstab) over the file, out-of-core ───────────────────────
    def pivot(
        self,
        rows: list[str],
        columns: str,
        measure: str,
        agg: str = "sum",
        filters: dict[str, Any] | None = None,
    ) -> pd.DataFrame:
        """Build a row x column crosstab without loading the file fully.

        Returns a DataFrame whose index columns are ``rows`` and whose remaining
        columns are the distinct values of ``columns`` (filled with 0 where the
        combination is absent), matching :meth:`DataCube.pivot` semantics.
        """
        long = self.aggregate([*list(rows), columns], measure, agg, filters)
        pt = long.pivot(index=list(rows), columns=columns, values=measure).fillna(0).reset_index()
        pt.columns = [str(c) for c in pt.columns]
        return pt
