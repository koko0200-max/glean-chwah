from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from ..planner import (
    PlanCache,
    ResultCache,
    build_drill,
    build_pivot,
    execute,
)
from ..substrate import default_backend, make_frame
from ..substrate.streaming import ChunkedReader
from .molap import CubeManager, MolapCube, NotMaterialized

logger = logging.getLogger(__name__)

# Regex for safe SQL identifier validation (table/column names).
# Only allows underscore-separated alphanumeric identifiers —
# no special characters, spaces, or SQL injection vectors.
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass
class OLAPResult:
    """Result of an OLAP operation."""

    data: pd.DataFrame
    operation: str  # "drill", "slice", "dice", "pivot"
    measure: str
    dimensions: list[str]
    rows: int
    columns: int
    summary: dict[str, Any] = field(default_factory=dict)


class DataCube:
    """Multi-dimensional OLAP analysis engine.

    Supports drill-down (adding dimensions), slice (fixing one dim),
    dice (filtering multiple dims), and pivot (row x column crosstab).

    Works with:
    - In-memory ``pd.DataFrame``
    - Any SQL database URL via ``pd.read_sql``
    """

    def __init__(
        self,
        data: pd.DataFrame | str | None = None,
        conn_string: str | None = None,
        table_name: str | None = None,
        backend: str | None = None,
    ) -> None:
        """Initialize the data cube.

        Args:
            data: Either a pandas DataFrame or a SQL connection string.
            conn_string: Database URL (used when *data* is a string).
            table_name: Table name for SQL-backed cubes.
            backend: Execution backend override (``"pandas"`` / ``"duckdb"``).
                Defaults to auto-selection (DuckDB for large in-memory frames or
                Parquet sources, pandas otherwise).
        """
        self._df: pd.DataFrame | None = None
        self._conn_string: str | None = conn_string
        self._table_name: str | None = None
        self._backend: str | None = backend
        # Two-level plan/result caches, shared across operations on this cube.
        self._plan_cache = PlanCache()
        self._result_cache = ResultCache()
        # Cached substrate Frame; rebuilt only when the underlying df changes.
        self._frame_cache = None
        self._frame_source = None
        # P1-3: optional partially-materialised MOLAP cube for hot-dimension
        # pre-aggregation, plus a manager that learns hot groupings.
        self._molap: MolapCube | None = None
        self._molap_manager: CubeManager | None = None
        # P1-4: optional chunked reader for >memory files (DuckDB-accelerated).
        self._chunked: ChunkedReader | None = None

        # Validate and set table_name — reject any name that doesn't match
        # the safe-identifier pattern to prevent SQL injection.
        if table_name is not None:
            if not _IDENT_RE.match(table_name):
                raise ValueError(
                    f"Invalid table name: {table_name!r}. Must match {_IDENT_RE.pattern}"
                )
            self._table_name = table_name

        if isinstance(data, pd.DataFrame):
            self._df = data
        elif isinstance(data, str):
            self._conn_string = data
        elif data is not None:
            logger.warning("Unsupported data type: %s", type(data).__name__)

        logger.info(
            "DataCube initialized (df=%s, conn=%s, table=%s)",
            self._df is not None,
            self._conn_string is not None,
            self._table_name,
        )

    # ── Lazy-load data from SQL ──────────────────────────────────────────────

    def _ensure_data(self, required_cols: list[str] | None = None) -> pd.DataFrame:
        """Return the working DataFrame, loading from SQL if needed."""
        if self._df is not None:
            return self._df

        if self._conn_string and self._table_name:
            try:
                # _table_name is validated at construction time to match
                # _IDENT_RE, so it is safe to interpolate into f-strings.
                self._df = pd.read_sql(
                    f"SELECT * FROM {self._table_name}",  # nosec B608 (identifier validated)
                    self._conn_string,
                )
                logger.info(
                    "Loaded %d rows from %s",
                    len(self._df),
                    self._table_name,
                )
                return self._df
            except Exception as e:
                logger.exception("Failed to load from SQL")
                raise RuntimeError(
                    f"Could not load data from {self._table_name}: {e}",
                ) from e

        raise RuntimeError(
            "No data source configured. Provide a DataFrame or (conn_string + table_name).",
        )

    def _get_data(self) -> pd.DataFrame:
        """Get the underlying DataFrame (must be loaded already)."""
        if self._df is None:
            self._ensure_data()
        return self._df

    def _frame(self):
        """Build (and cache) a substrate Frame from the current working data.

        The Frame is rebuilt only when the underlying DataFrame object changes,
        so repeated operations reuse the same (possibly DuckDB-backed) frame and
        benefit from the result cache.
        """
        df = self._ensure_data()
        if self._frame_cache is not None and self._frame_source is df:
            return self._frame_cache
        backend = self._backend or default_backend(nrows=len(df), source="pandas")
        frame = make_frame(df, backend=backend, nrows=len(df), source="pandas")
        self._frame_cache = frame
        self._frame_source = df
        return frame

    # ── P1-4: chunked streaming over >memory files ─────────────────────────
    @classmethod
    def from_file(
        cls,
        path: str,
        chunk_size: int = 100_000,
        backend: str = "duckdb-stream",
    ) -> DataCube:
        """Build a cube backed by a CSV/Parquet file larger than memory.

        Aggregations run out-of-core via :class:`ChunkedReader` (DuckDB scans the
        file without loading it into Python). Combine with :meth:`use_molap` to
        pre-aggregate hot dimension combinations for instant answers.

        Args:
            path: ``.csv`` / ``.tsv`` / ``.parquet`` file path.
            chunk_size: Rows per streamed chunk.
            backend: ``"duckdb-stream"`` (default) or ``"pandas"`` (fallback).
        """
        cube = cls.__new__(cls)
        cube._df = None
        cube._conn_string = None
        cube._table_name = None
        cube._backend = backend
        cube._plan_cache = PlanCache()
        cube._result_cache = ResultCache()
        cube._frame_cache = None
        cube._frame_source = None
        cube._molap = None
        cube._molap_manager = None
        cube._chunked = ChunkedReader(
            path, chunk_size=chunk_size, backend="duckdb" if backend != "pandas" else "pandas"
        )
        return cube

    # ── P1-3: partially-materialised MOLAP cube ───────────────────────────
    def use_molap(
        self,
        dimensions: list[str],
        measures: list[str] | None = None,
        aggs: dict[str, str] | None = None,
        *,
        max_arity: int = 2,
        extra_groups: list[list[str]] | None = None,
        manager: CubeManager | None = None,
    ) -> DataCube:
        """Attach a partially-materialised MOLAP cube for fast hot-dimension queries.

        Subsequent :meth:`drill` / :meth:`pivot` (and anything built on them:
        ``rank``, ``trend``, ``compare``, ``slice``, ``dice``) first consult the
        cube; covered queries are answered by rolling up a pre-aggregated cuboid
        instead of scanning raw data.

        Args:
            dimensions: Dimension columns to slice the cube along.
            measures: Measure columns to pre-aggregate (defaults to auto-detected).
            max_arity: Materialise every grouping of arity <= ``max_arity``.
            extra_groups: Explicit hot combinations to always materialise.
            manager: Optional :class:`CubeManager` for hot-dimension learning.
        """
        if measures is None:
            if self._df is not None:
                measures = self._infer_measures(self._df)
            elif self._chunked is not None:
                measures = [c for c in self._chunked.columns() if c not in dimensions]
            else:
                measures = []
        if not measures:
            raise ValueError("use_molap requires at least one measure")
        source = self._chunked if self._chunked is not None else self._frame()
        self._molap = MolapCube(
            source,
            list(dimensions),
            list(measures),
            aggs=aggs,
            max_arity=max_arity,
            extra_groups=extra_groups,
        )
        self._molap_manager = manager
        return self

    def molap_summary(self) -> dict[str, object]:
        """Return the attached MOLAP cube's coverage / hit-rate, if any."""
        if self._molap is None:
            return {"enabled": False}
        return {"enabled": True, **self._molap.summary()}

    # ── fast-path helpers ───────────────────────────────────────────────────
    def _molap_dims(self, rows, cols=None, columns=None):
        dims = list(rows or [])
        if cols:
            dims += list(cols)
        if columns is not None:
            dims.append(columns)
        return dims

    def _observe(self, dims) -> None:
        if self._molap_manager is not None:
            self._molap_manager.observe(dims)

    def _record_hit(self, hit: bool) -> None:
        if self._molap_manager is not None:
            self._molap_manager.record(hit)

    def _drill_via_molap(self, measure, rows, cols, filters, agg) -> OLAPResult:
        dims = self._molap_dims(rows, cols=cols)
        if any(isinstance(v, list) for v in (filters or {}).values()):
            raise NotMaterialized("list-valued filters are not cube-covered")
        df = self._molap.query(dims, measure, agg, filters or {})
        self._record_hit(True)
        summary = {
            "measure": measure,
            "aggregation": agg,
            "total_rows": len(df),
            "dimensions": dims,
            "filters": filters,
            "engine": "molap",
        }
        return OLAPResult(
            data=df.copy(),
            operation="drill",
            measure=measure,
            dimensions=dims,
            rows=len(df),
            columns=len(df.columns),
            summary=summary,
        )

    def _drill_via_stream(self, measure, rows, cols, filters, agg) -> OLAPResult:
        dims = self._molap_dims(rows, cols=cols)
        df = self._chunked.aggregate(dims, measure, agg, filters)
        df.columns = [str(c) for c in df.columns]
        self._record_hit(False)
        summary = {
            "measure": measure,
            "aggregation": agg,
            "total_rows": len(df),
            "dimensions": dims,
            "filters": filters,
            "engine": "duckdb-stream",
        }
        return OLAPResult(
            data=df.copy(),
            operation="drill",
            measure=measure,
            dimensions=dims,
            rows=len(df),
            columns=len(df.columns),
            summary=summary,
        )

    def _pivot_via_molap(self, measure, rows, columns, filters, agg) -> OLAPResult:
        dims = self._molap_dims(rows, columns=columns)
        if any(isinstance(v, list) for v in (filters or {}).values()):
            raise NotMaterialized("list-valued filters are not cube-covered")
        long = self._molap.query(dims, measure, agg, filters or {})
        pt = long.pivot(index=list(rows), columns=columns, values=measure).fillna(0).reset_index()
        pt.columns = [str(c) for c in pt.columns]
        self._record_hit(True)
        summary = {
            "measure": measure,
            "aggregation": agg,
            "row_dimensions": list(rows),
            "column_dimension": columns,
            "engine": "molap",
            "matrix_shape": f"{len(pt)}x{len(pt.columns)}",
        }
        return OLAPResult(
            data=pt.copy(),
            operation="pivot",
            measure=measure,
            dimensions=dims,
            rows=len(pt),
            columns=len(pt.columns),
            summary=summary,
        )

    def _pivot_via_stream(self, measure, rows, columns, filters, agg) -> OLAPResult:
        pt = self._chunked.pivot(list(rows), columns, measure, agg, filters)
        pt.columns = [str(c) for c in pt.columns]
        self._record_hit(False)
        summary = {
            "measure": measure,
            "aggregation": agg,
            "row_dimensions": list(rows),
            "column_dimension": columns,
            "engine": "duckdb-stream",
            "matrix_shape": f"{len(pt)}x{len(pt.columns)}",
        }
        return OLAPResult(
            data=pt.copy(),
            operation="pivot",
            measure=measure,
            dimensions=self._molap_dims(rows, columns=columns),
            rows=len(pt),
            columns=len(pt.columns),
            summary=summary,
        )

    # ── Dimension & Measure helpers ──────────────────────────────────────────

    KNOWN_DIMENSIONS = {
        "base",
        "month",
        "year",
        "quarter",
        "week",
        "date",
        "product_line",
        "material_type",
        "material_category",
        "customer",
        "region",
        "city",
        "department",
        "supplier",
        "transport_mode",
    }

    KNOWN_MEASURES = {
        "shortage_rate",
        "shortage_qty",
        "freight_cost",
        "freight_amount",
        "production_volume",
        "output_qty",
        "sales_volume",
        "revenue",
        "cost",
        "profit",
        "device_utilization",
        "inventory_turnover",
        "quality_rate",
        "defect_rate",
        "return_rate",
        "headcount",
        "efficiency",
    }

    @staticmethod
    def _infer_dimensions(df: pd.DataFrame) -> list[str]:
        """Auto-detect dimension columns (string/categorical cols)."""
        dims = []
        for col in df.columns:
            if col.lower() in DataCube.KNOWN_DIMENSIONS or (
                df[col].dtype == "object" and df[col].nunique() < len(df) * 0.5
            ):
                dims.append(col)
        return dims

    @staticmethod
    def _infer_measures(df: pd.DataFrame) -> list[str]:
        """Auto-detect measure columns (numeric cols)."""
        measures = []
        for col in df.columns:
            if col.lower() in DataCube.KNOWN_MEASURES or pd.api.types.is_numeric_dtype(df[col]):
                measures.append(col)
        return measures

    # ── OLAP Operations ─────────────────────────────────────────────────────

    def drill(
        self,
        measure: str,
        rows: list[str],
        cols: list[str] | None = None,
        filters: dict[str, Any] | None = None,
        agg: str = "avg",
    ) -> OLAPResult:
        """Drill down into data along specified dimensions.

        Args:
            measure: The metric to aggregate (e.g. ``shortage_rate``).
            rows: Dimension columns for rows (e.g. ``["base", "month"]``).
            cols: Optional dimension columns to pivot into columns.
            filters: Optional dict of ``{column: value_or_list}``.
            agg: Aggregation function: ``avg``, ``sum``, ``min``,
                ``max``, ``count``, ``std``.

        Returns:
            An ``OLAPResult`` with the aggregated DataFrame.

        Note:
            Aggregation is compiled to a logical plan and executed on the
            substrate (DuckDB for large data, pandas otherwise), with a
            two-level plan/result cache. When a partially-materialised MOLAP cube
            is attached (see :meth:`use_molap`) or the cube is backed by a file
            (see :meth:`from_file`), covered queries are answered from the cube or
            via out-of-core streaming instead. On any planner error it falls back
            to the legacy pandas path, so the public API and result shape are
            unchanged.
        """
        self._observe(self._molap_dims(rows, cols=cols))
        if self._molap is not None:
            try:
                return self._drill_via_molap(measure, rows, cols, filters, agg)
            except NotMaterialized:
                # Cube doesn't cover this grouping — fall through to raw scan.
                if self._chunked is not None:
                    return self._drill_via_stream(measure, rows, cols, filters, agg)
        elif self._chunked is not None:
            return self._drill_via_stream(measure, rows, cols, filters, agg)
        try:
            return self._drill_via_planner(measure, rows, cols, filters, agg)
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.warning("drill planner path failed (%s); using legacy", exc)
            return self._drill_legacy(measure, rows, cols, filters, agg)

    def _drill_via_planner(
        self,
        measure: str,
        rows: list[str],
        cols: list[str] | None,
        filters: dict[str, Any] | None,
        agg: str,
    ) -> OLAPResult:
        frame = self._frame()
        plan = build_drill(measure, rows, cols, filters, agg)
        result_df = execute(plan, frame, self._plan_cache, self._result_cache)
        result_df.columns = [str(c) for c in result_df.columns]
        group_cols = [c for c in (list(rows) + (cols or [])) if c in frame.columns]
        summary = {
            "measure": measure,
            "aggregation": agg,
            "total_rows": len(result_df),
            "dimensions": group_cols,
            "filters": filters,
            "engine": self._backend
            or default_backend(nrows=len(frame.to_pandas()), source="pandas"),
            "min": float(result_df[measure].min()) if measure in result_df else 0.0,
            "max": float(result_df[measure].max()) if measure in result_df else 0.0,
            "mean": float(result_df[measure].mean()) if measure in result_df else 0.0,
        }
        return OLAPResult(
            data=result_df,
            operation="drill",
            measure=measure,
            dimensions=group_cols,
            rows=len(result_df),
            columns=len(result_df.columns),
            summary=summary,
        )

    def _drill_legacy(
        self,
        measure: str,
        rows: list[str],
        cols: list[str] | None,
        filters: dict[str, Any] | None,
        agg: str,
    ) -> OLAPResult:
        df = self._ensure_data()

        # Apply filters
        if filters:
            for col, val in filters.items():
                if col not in df.columns:
                    continue
                if isinstance(val, list):  # noqa: SIM108
                    df = df[df[col].isin(val)]
                else:
                    df = df[df[col] == val]

        # Build group-by columns
        group_cols = list(rows)
        if cols:
            group_cols.extend(cols)

        # Ensure all group cols exist
        group_cols = [c for c in group_cols if c in df.columns]

        if not group_cols:
            # No dimensions -- aggregate whole table
            agg_func = self._resolve_agg(agg)
            value = agg_func(df[measure]) if measure in df else 0
            result_df = pd.DataFrame({measure: [value]})
        else:
            result_df = (
                df.groupby(group_cols, as_index=False)[measure]
                .agg(
                    self._resolve_agg_pandas(agg),
                )
                .reset_index(drop=True)
            )

        result_df.columns = [str(c) for c in result_df.columns]

        # Build summary
        summary = {
            "measure": measure,
            "aggregation": agg,
            "total_rows": len(result_df),
            "dimensions": group_cols,
            "filters": filters,
            "min": float(result_df[measure].min()) if measure in result_df else 0,
            "max": float(result_df[measure].max()) if measure in result_df else 0,
            "mean": float(result_df[measure].mean()) if measure in result_df else 0,
        }

        return OLAPResult(
            data=result_df,
            operation="drill",
            measure=measure,
            dimensions=group_cols,
            rows=len(result_df),
            columns=len(result_df.columns),
            summary=summary,
        )

    def slice(
        self,
        measure: str,
        dimension: str,
        fixed_dimensions: dict[str, Any],
        agg: str = "avg",
    ) -> OLAPResult:
        """Slice -- fix all dimensions except one to see its variation.

        Equivalent to ``drill(measure, rows=[dimension], filters=fixed)``.

        Args:
            measure: The metric to aggregate.
            dimension: The dimension to vary (show all its values).
            fixed_dimensions: Dict of fixed dimension values.
            agg: Aggregation function.

        Returns:
            An ``OLAPResult`` with one row per value of *dimension*.
        """
        return self.drill(
            measure=measure,
            rows=[dimension],
            filters=fixed_dimensions,
            agg=agg,
        )

    def dice(
        self,
        measure: str,
        dimensions: list[str],
        filters: dict[str, Any],
        agg: str = "avg",
    ) -> OLAPResult:
        """Dice -- filter on multiple dimensions to get a focused subset.

        Equivalent to ``drill(measure, rows=dimensions, filters=filters)``.

        Args:
            measure: The metric to aggregate.
            dimensions: Dimension columns to include.
            filters: Filter conditions.
            agg: Aggregation function.

        Returns:
            An ``OLAPResult`` with the filtered subset.
        """
        return self.drill(
            measure=measure,
            rows=dimensions,
            filters=filters,
            agg=agg,
        )

    def pivot(
        self,
        measure: str,
        rows: list[str],
        columns: str,
        filters: dict[str, Any] | None = None,
        agg: str = "avg",
    ) -> OLAPResult:
        """Pivot -- create a crosstab matrix from rows x columns.

        Example::

            # 12 bases x 3 months matrix of shortage_rates
            cube.pivot("shortage_rate", rows=["base"], columns="month",
                       filters={"month": ["2026-01","2026-02","2026-03"]})

        Args:
            measure: The metric to fill the matrix.
            rows: Dimension(s) for rows.
            columns: Dimension for columns (single column name).
            filters: Optional filter dict.
            agg: Aggregation function.

        Returns:
            An ``OLAPResult`` with a pivoted matrix DataFrame.

        Note:
            Compiled to a logical plan and executed on the substrate. When a
            MOLAP cube is attached or the cube is file-backed, covered pivots are
            answered from the cube / out-of-core stream. Falls back to the legacy
            pandas pivot_table path on any planner error.
        """
        self._observe(self._molap_dims(rows, columns=columns))
        if self._molap is not None:
            try:
                return self._pivot_via_molap(measure, rows, columns, filters, agg)
            except NotMaterialized:
                if self._chunked is not None:
                    return self._pivot_via_stream(measure, rows, columns, filters, agg)
        elif self._chunked is not None:
            return self._pivot_via_stream(measure, rows, columns, filters, agg)
        try:
            return self._pivot_via_planner(measure, rows, columns, filters, agg)
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.warning("pivot planner path failed (%s); using legacy", exc)
            return self._pivot_legacy(measure, rows, columns, filters, agg)

    def _pivot_via_planner(
        self,
        measure: str,
        rows: list[str],
        columns: str,
        filters: dict[str, Any] | None,
        agg: str,
    ) -> OLAPResult:
        frame = self._frame()
        plan = build_pivot(measure, rows, columns, filters, agg)
        result_df = execute(plan, frame, self._plan_cache, self._result_cache)
        result_df.columns = [str(c) for c in result_df.columns]
        all_dims = [c for c in (list(rows) + [columns]) if c in frame.columns]
        summary = {
            "measure": measure,
            "aggregation": agg,
            "row_dimensions": rows,
            "column_dimension": columns,
            "engine": self._backend
            or default_backend(nrows=len(frame.to_pandas()), source="pandas"),
            "matrix_shape": f"{len(result_df)}x{len(result_df.columns)}",
        }
        return OLAPResult(
            data=result_df,
            operation="pivot",
            measure=measure,
            dimensions=all_dims,
            rows=len(result_df),
            columns=len(result_df.columns),
            summary=summary,
        )

    def _pivot_legacy(
        self,
        measure: str,
        rows: list[str],
        columns: str,
        filters: dict[str, Any] | None,
        agg: str,
    ) -> OLAPResult:
        df = self._ensure_data()

        # Apply filters
        if filters:
            for col, val in filters.items():
                if col not in df.columns:
                    continue
                if isinstance(val, list):  # noqa: SIM108
                    df = df[df[col].isin(val)]
                else:
                    df = df[df[col] == val]

        # Ensure columns exist
        all_dims = list(rows) + [columns]
        all_dims = [c for c in all_dims if c in df.columns]

        if len(all_dims) < 2:
            # Not enough dimensions for pivot
            logger.warning("Not enough dimensions for pivot (need >= 2)")
            result_df = pd.DataFrame({measure: df[measure] if measure in df else []})  # noqa: SIM401
        else:
            try:
                result_df = (
                    df.pivot_table(
                        index=rows,
                        columns=columns,
                        values=measure,
                        aggfunc=self._resolve_agg_pandas(agg),
                    )
                    .fillna(0)
                    .reset_index()
                )
            except Exception as _exc:
                logger.exception("Pivot failed, falling back to drill")
                return self.drill(measure, rows=[*rows, columns], filters=filters, agg=agg)

        # Ensure column names are strings
        result_df.columns = [str(c) for c in result_df.columns]

        return OLAPResult(
            data=result_df,
            operation="pivot",
            measure=measure,
            dimensions=all_dims,
            rows=len(result_df),
            columns=len(result_df.columns),
            summary={
                "measure": measure,
                "aggregation": agg,
                "row_dimensions": rows,
                "column_dimension": columns,
                "matrix_shape": f"{len(result_df)}x{len(result_df.columns)}",
            },
        )

    def rank(
        self,
        measure: str,
        group_by: str,
        top_n: int = 5,
        ascending: bool = False,
        agg: str = "avg",
    ) -> OLAPResult:
        """Rank entities by a measure -- top/bottom N.

        Args:
            measure: The metric to rank by.
            group_by: Dimension to group (e.g. ``base``).
            top_n: Number of results to return.
            ascending: ``False`` for top N, ``True`` for bottom N.
            agg: Aggregation function.

        Returns:
            An OLAPResult with ranked and limited data.
        """
        result = self.drill(measure, rows=[group_by], agg=agg)
        ranked = result.data.sort_values(measure, ascending=ascending).head(top_n)
        ranked["rank"] = range(1, len(ranked) + 1)

        return OLAPResult(
            data=ranked,
            operation="rank",
            measure=measure,
            dimensions=[group_by],
            rows=len(ranked),
            columns=len(ranked.columns),
            summary={
                "measure": measure,
                "group_by": group_by,
                "top_n": top_n,
                "ascending": ascending,
                "direction": "bottom" if ascending else "top",
            },
        )

    def trend(
        self,
        measure: str,
        time_col: str = "month",
        group_by: str | None = None,
        filters: dict[str, Any] | None = None,
        agg: str = "avg",
    ) -> OLAPResult:
        """Time-series trend -- track a measure over time.

        Args:
            measure: The metric to track.
            time_col: The time dimension column.
            group_by: Optional dimension to break down by.
            filters: Optional filter dict.
            agg: Aggregation function.

        Returns:
            An OLAPResult with time-series data.
        """
        rows = [time_col]
        if group_by:
            rows.insert(0, group_by)

        return self.drill(measure, rows=rows, filters=filters, agg=agg)

    def compare(
        self,
        measure: str,
        dimension: str,
        baseline: Any,
        target: Any,
        filters: dict[str, Any] | None = None,
        agg: str = "avg",
    ) -> OLAPResult:
        """Compare a measure between two values of a dimension.

        Args:
            measure: The metric to compare.
            dimension: The dimension to compare across.
            baseline: Baseline value (e.g. ``"2026-01"``).
            target: Target value (e.g. ``"2026-06"``).
            filters: Optional filter dict.
            agg: Aggregation function.

        Returns:
            An OLAPResult with comparison data including delta and pct_change.
        """
        combined_filters = dict(filters or {})
        combined_filters[dimension] = [baseline, target]

        result = self.drill(measure, rows=[dimension], filters=combined_filters, agg=agg)
        df = result.data

        if len(df) < 2:
            return result

        baseline_row = df[df[dimension] == baseline]
        target_row = df[df[dimension] == target]

        if baseline_row.empty or target_row.empty:
            return result

        b_val = baseline_row[measure].values[0]
        t_val = target_row[measure].values[0]

        delta = float(t_val - b_val)
        pct = (delta / float(b_val) * 100) if float(b_val) != 0 else 0

        # Add comparison metadata
        result.summary["comparison"] = {
            "baseline": str(baseline),
            "baseline_value": float(b_val),
            "target": str(target),
            "target_value": float(t_val),
            "delta": round(delta, 4),
            "pct_change": round(pct, 2),
            "direction": "up" if delta > 0 else "down",
        }

        return result

    # ── Stats helpers ────────────────────────────────────────────────────────

    def describe(self) -> dict[str, Any]:
        """Get a statistical description of the cube's data.

        Returns:
            Dict with dimensions, measures, row count, and per-column stats.
        """
        df = self._ensure_data()
        dims = self._infer_dimensions(df)
        measures = self._infer_measures(df)

        stats = {}
        for m in measures:
            stats[m] = {
                "min": float(df[m].min()),
                "max": float(df[m].max()),
                "mean": float(df[m].mean()),
                "median": float(df[m].median()),
                "std": float(df[m].std()),
            }

        return {
            "rows": len(df),
            "columns": len(df.columns),
            "dimensions": dims,
            "measures": measures,
            "stats": stats,
        }

    # ── Aggregation helpers ──────────────────────────────────────────────────

    @staticmethod
    def _resolve_agg(agg: str):
        """Return a numpy aggregation function by name."""
        import numpy as np

        mapping = {
            "avg": np.mean,
            "mean": np.mean,
            "sum": np.sum,
            "min": np.min,
            "max": np.max,
            "count": np.count_nonzero,
            "std": np.std,
            "median": np.median,
        }
        return mapping.get(agg, np.mean)

    @staticmethod
    def _resolve_agg_pandas(agg: str) -> str:
        """Return the pandas aggregation string."""
        mapping = {
            "avg": "mean",
            "mean": "mean",
            "sum": "sum",
            "min": "min",
            "max": "max",
            "count": "count",
            "std": "std",
            "median": "median",
        }
        return mapping.get(agg, "mean")
