"""Pivot / Drill DSL — an ergonomic layer over the OLAP planner.

Build a plan declaratively and run it against a substrate :class:`Frame`::

    from gleanchwah.engine.planner import pivot, drill

    pv = pivot("sales").by("region").across("category").agg("sum").on(frame)
    dr = drill("sales").by("city").agg("sum").top(3).on(frame)

Both compile to the same :class:`LogicalPlan` that :func:`execute` understands,
so filter/limit pushdown, query caching and the two-level result cache all
apply unchanged. Any aggregation registered via
:func:`gleanchwah.engine.substrate.aggregator.default_registry` can be used as
``.agg(...)``.
"""

from __future__ import annotations

from ..substrate.base import Frame, Predicate
from .logical import LogicalPlan, Step
from .physical import execute


class PivotBuilder:
    """Fluent builder for a crosstab (pivot) query."""

    def __init__(self, measure: str) -> None:
        self.measure = measure
        self._rows: tuple[str, ...] = ()
        self._cols: str | None = None
        self._agg = "sum"
        self._filters: list[Predicate] = []

    def by(self, *rows: str) -> PivotBuilder:
        self._rows = tuple(rows)
        return self

    def across(self, column: str) -> PivotBuilder:
        self._cols = column
        return self

    def agg(self, name: str) -> PivotBuilder:
        self._agg = name
        return self

    def where(self, column: str, op: str, value) -> PivotBuilder:
        self._filters.append(Predicate(column=column, op=op, value=value))
        return self

    def to_plan(self) -> LogicalPlan:
        if not self._cols:
            raise ValueError("Pivot requires .across(<column>)")
        p = LogicalPlan([])
        for f in self._filters:
            p.add(Step(kind="filter", predicates=[f]))
        p.add(
            Step(
                kind="pivot",
                rows=list(self._rows),
                columns=self._cols,
                measure=self.measure,
                agg=self._agg,
            )
        )
        return p

    def on(self, frame: Frame, plan_cache=None, result_cache=None) -> object:
        return execute(self.to_plan(), frame, plan_cache, result_cache)


class DrillBuilder:
    """Fluent builder for a grouped aggregation (drill-down) query."""

    def __init__(self, measure: str) -> None:
        self.measure = measure
        self._dims: tuple[str, ...] = ()
        self._agg = "sum"
        self._filters: list[Predicate] = []
        self._limit: int | None = None

    def by(self, *dims: str) -> DrillBuilder:
        self._dims = tuple(dims)
        return self

    def agg(self, name: str) -> DrillBuilder:
        self._agg = name
        return self

    def where(self, column: str, op: str, value) -> DrillBuilder:
        self._filters.append(Predicate(column=column, op=op, value=value))
        return self

    def top(self, n: int) -> DrillBuilder:
        self._limit = n
        return self

    def to_plan(self) -> LogicalPlan:
        p = LogicalPlan([])
        for f in self._filters:
            p.add(Step(kind="filter", predicates=[f]))
        p.add(
            Step(
                kind="group_agg",
                group_cols=list(self._dims),
                measure=self.measure,
                agg=self._agg,
            )
        )
        if self._limit:
            p.add(Step(kind="sort", by=[self.measure], ascending=False))
            p.add(Step(kind="limit", n=self._limit))
        return p

    def on(self, frame: Frame, plan_cache=None, result_cache=None) -> object:
        return execute(self.to_plan(), frame, plan_cache, result_cache)


def pivot(measure: str) -> PivotBuilder:
    """Start a pivot query on ``measure``."""
    return PivotBuilder(measure)


def drill(measure: str) -> DrillBuilder:
    """Start a drill (grouped aggregation) query on ``measure``."""
    return DrillBuilder(measure)
