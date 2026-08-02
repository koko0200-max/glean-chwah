"""OLAP planner — compiles a declarative plan and runs it on a substrate Frame.

Public API used by :class:`~gleanchwah.engine.olap.cube.DataCube`:
``build_drill`` / ``build_pivot`` / ``build_rank`` produce a
:class:`LogicalPlan`; ``execute`` runs it against a backend-agnostic
:class:`~gleanchwah.engine.substrate.Frame` with two-level caching.
"""

from __future__ import annotations

from .cache import PlanCache, ResultCache
from .dsl import DrillBuilder, PivotBuilder, drill, pivot
from .logical import LogicalPlan, Step, build_drill, build_pivot, build_rank
from .physical import execute
from .rules import filter_pushdown, limit_pushdown, merge_filters, optimize

__all__ = [
    "LogicalPlan",
    "Step",
    "build_drill",
    "build_pivot",
    "build_rank",
    "execute",
    "optimize",
    "merge_filters",
    "filter_pushdown",
    "limit_pushdown",
    "PlanCache",
    "ResultCache",
    "PivotBuilder",
    "DrillBuilder",
    "pivot",
    "drill",
]
