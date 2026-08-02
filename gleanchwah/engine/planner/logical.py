"""Logical plan + builder for the OLAP planner.

A plan is a *linear* pipeline of :class:`Step` operations. Linear is enough for
OLAP (scan → filter → aggregate/pivot → sort → limit); the optimizer still
treats it as an ordered list so pushdown rules can reorder/merge steps.

The builder functions turn the legacy ``DataCube`` call shapes (drill / pivot /
rank) into plans, keeping the *meaning* identical to the original pandas code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..substrate.base import Predicate


@dataclass
class Step:
    """A single operation in the pipeline."""

    kind: str  # "filter" | "group_agg" | "pivot" | "sort" | "limit"
    group_cols: list[str] = field(default_factory=list)
    measure: str = ""
    agg: str = "avg"
    rows: list[str] = field(default_factory=list)
    columns: str = ""
    predicates: list[Predicate] = field(default_factory=list)
    by: list[str] = field(default_factory=list)
    ascending: bool = True
    n: int = 0

    def __repr__(self) -> str:  # stable, used for cache keys
        return (
            f"Step({self.kind},"
            f"g={self.group_cols},m={self.measure!r},a={self.agg},"
            f"r={self.rows},c={self.columns!r},"
            f"p={[(p.column, p.op, p.value) for p in self.predicates]},"
            f"by={self.by},asc={self.ascending},n={self.n})"
        )


class LogicalPlan:
    """An ordered pipeline of :class:`Step`."""

    def __init__(self, steps: list[Step]) -> None:
        self.steps = steps

    def __str__(self) -> str:
        return "\n".join(repr(s) for s in self.steps)

    def add(self, step: Step) -> LogicalPlan:
        """Append a step and return ``self`` (fluent builder API)."""
        self.steps.append(step)
        return self

    def hash_key(self) -> str:
        return repr([repr(s) for s in self.steps])


def _filters_to_predicates(filters: dict[str, Any] | None) -> list[Predicate]:
    preds: list[Predicate] = []
    if not filters:
        return preds
    for col, val in filters.items():
        if isinstance(val, (list, tuple, set)):
            preds.append(Predicate(column=col, op="in", value=list(val)))
        else:
            preds.append(Predicate(column=col, op="==", value=val))
    return preds


def build_drill(
    measure: str,
    rows: list[str],
    cols: list[str] | None,
    filters: dict[str, Any] | None,
    agg: str,
) -> LogicalPlan:
    steps: list[Step] = []
    preds = _filters_to_predicates(filters)
    if preds:
        steps.append(Step("filter", predicates=preds))
    group_cols = list(rows)
    if cols:
        group_cols.extend(cols)
    steps.append(Step("group_agg", group_cols=group_cols, measure=measure, agg=agg))
    return LogicalPlan(steps)


def build_pivot(
    measure: str,
    rows: list[str],
    columns: str,
    filters: dict[str, Any] | None,
    agg: str,
) -> LogicalPlan:
    steps: list[Step] = []
    preds = _filters_to_predicates(filters)
    if preds:
        steps.append(Step("filter", predicates=preds))
    steps.append(Step("pivot", rows=list(rows), columns=columns, measure=measure, agg=agg))
    return LogicalPlan(steps)


def build_rank(
    measure: str,
    group_by: str,
    top_n: int,
    ascending: bool,
    agg: str,
) -> LogicalPlan:
    steps = [
        Step("group_agg", group_cols=[group_by], measure=measure, agg=agg),
        Step("sort", by=[measure], ascending=ascending),
        Step("limit", n=top_n),
    ]
    return LogicalPlan(steps)
