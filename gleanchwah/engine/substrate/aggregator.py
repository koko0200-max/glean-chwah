"""Universal aggregation registry.

The engine previously hard-coded a small set of aggregate names inside each
backend (``_AGG_PANDAS`` / ``_AGG_SQL``). This module replaces those ad-hoc
maps with one extensible registry so *any* aggregation can be registered once
and used uniformly across the pandas and DuckDB backends.

Register a custom aggregation::

    from gleanchwah.engine.substrate.aggregator import default_registry

    default_registry().register(
        "range",
        pandas_agg=lambda s: s.max() - s.min(),
        sql=lambda c: f'MAX("{c}") - MIN("{c}")',
    )

    # reference it by name in a plan / the Pivot DSL
    Pivot("sales").by("region").across("category").agg("range")
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .base import SubstrateError


class UnknownAggError(SubstrateError):
    """Raised when an unregistered aggregation name is requested."""

    def __init__(self, name: str) -> None:
        super().__init__(f"unknown aggregation '{name}'; register it via AggRegistry.register()")


@dataclass(frozen=True)
class AggSpec:
    """Portable specification of one aggregation.

    * ``pandas_agg`` — value handed to ``DataFrameGroupBy.agg`` /
      ``pivot_table``; either a pandas agg string (``"sum"``) or a Python
      callable applied to the measure ``Series``.
    * ``sql`` — a ``column -> expression`` callable producing the DuckDB
      aggregate, e.g. ``lambda c: f'SUM("{c}")'``. Implementations must quote
      the column themselves.
    """

    name: str
    pandas_agg: str | Callable
    sql: Callable[[str], str]


class AggRegistry:
    """Name -> :class:`AggSpec` registry with cross-backend resolution."""

    def __init__(self, specs: dict[str, AggSpec] | None = None) -> None:
        self._specs: dict[str, AggSpec] = dict(specs or {})

    def register(
        self,
        name: str,
        pandas_agg: str | Callable,
        sql: str | Callable[[str], str],
    ) -> AggSpec:
        """Register ``name``.

        ``sql`` may be a full ``column -> expr`` callable, or a bare SQL
        function name such as ``"SUM"`` (the expression then becomes
        ``SUM("col")``). Returns the created :class:`AggSpec`.
        """
        if isinstance(sql, str):
            func = sql.upper()

            def sql_fn(c: str) -> str:
                return f'{func}("{c}")'
        else:
            sql_fn = sql
        spec = AggSpec(name=name, pandas_agg=pandas_agg, sql=sql_fn)
        self._specs[name] = spec
        return spec

    def resolve(self, name: str) -> AggSpec:
        try:
            return self._specs[name]
        except KeyError:
            raise UnknownAggError(name) from None

    def names(self) -> list[str]:
        return sorted(self._specs)


def _builtins() -> dict[str, AggSpec]:
    r = AggRegistry()
    r.register("sum", "sum", "SUM")
    r.register("avg", "mean", "AVG")
    r.register("mean", "mean", "AVG")
    r.register("min", "min", "MIN")
    r.register("max", "max", "MAX")
    r.register("count", "count", "COUNT")
    r.register("std", "std", "STDDEV")
    r.register("median", "median", "MEDIAN")
    r.register("var", "var", "VAR")
    # arbitrary registered aggs (distinct count of a column)
    r.register("nunique", "nunique", lambda c: f'COUNT(DISTINCT "{c}")')
    r.register("distinct_count", "nunique", lambda c: f'COUNT(DISTINCT "{c}")')
    return r._specs


_DEFAULT: AggRegistry | None = None


def default_registry() -> AggRegistry:
    """Process-wide registry seeded with the built-in aggregations."""
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = AggRegistry(_builtins())
    return _DEFAULT
