"""Physical executor — walks an optimised plan against a concrete :class:`Frame`."""

from __future__ import annotations

import pandas as pd

from ..substrate.base import Frame
from ..substrate.pandas_frame import PandasFrame
from .cache import PlanCache, ResultCache
from .logical import LogicalPlan
from .rules import optimize


def execute(
    plan: LogicalPlan,
    frame: Frame,
    plan_cache: PlanCache | None = None,
    result_cache: ResultCache | None = None,
) -> pd.DataFrame:
    """Execute ``plan`` on ``frame`` and return a fresh result DataFrame.

    The result is always a *copy* when served from the result cache, so the
    caller may mutate it (e.g. add a ``rank`` column) safely.
    """
    plan_key = plan.hash_key()

    if plan_cache is not None:
        opt = plan_cache.get(plan_key)
        if opt is None:
            opt = optimize(plan.steps)
            plan_cache.put(plan_key, opt)
    else:
        opt = optimize(plan.steps)

    if result_cache is not None:
        rk = ResultCache.key(frame.id, plan_key)
        cached = result_cache.get(rk)
        if cached is not None:
            return cached.copy()  # type: ignore[union-attr]

    cur: Frame = frame
    df: pd.DataFrame | None = None
    for step in opt:
        if step.kind == "filter":
            cur = cur.filter(step.predicates)
        elif step.kind == "group_agg":
            df = cur.group_aggregate(step.group_cols, step.measure, step.agg, sort=True)
            cur = PandasFrame(df)
        elif step.kind == "pivot":
            df = cur.pivot(step.rows, step.columns, step.measure, step.agg)
            cur = PandasFrame(df)
        elif step.kind == "sort":
            base = df if df is not None else cur.to_pandas()
            df = base.sort_values(step.by, ascending=step.ascending).reset_index(drop=True)
            cur = PandasFrame(df)
        elif step.kind == "limit":
            base = df if df is not None else cur.to_pandas()
            df = base.head(step.n).reset_index(drop=True)
            cur = PandasFrame(df)

    if df is None:
        df = cur.to_pandas()
    result = df.copy()
    if result_cache is not None:
        result_cache.put(rk, result)  # type: ignore[name-defined]
    return result
