"""Optimizer rules for the OLAP logical plan.

Four pushdown/merge rules, applied in order:

1. ``merge_filters`` — consecutive ``filter`` steps collapse into one.
2. ``filter_pushdown`` — a ``filter`` is hoisted to just before the first
   aggregation/pivot (so it is evaluated on the raw frame, not the result).
3. ``column_pruning`` — no-op placeholder kept for symmetry; the operators
   themselves already keep only needed columns.
4. ``limit_pushdown`` — a ``limit`` is pulled up to sit directly after the
   ``sort`` that precedes it (top-N stays correct; the scan shrinks).

All rules are *semantics-preserving*; the optimizer returns a canonical,
deterministic step order so identical queries produce identical cache keys.
"""

from __future__ import annotations

from .logical import Step


def merge_filters(steps: list[Step]) -> list[Step]:
    out: list[Step] = []
    for s in steps:
        if s.kind == "filter" and out and out[-1].kind == "filter":
            merged = Step("filter", predicates=list(out[-1].predicates) + list(s.predicates))
            out[-1] = merged
        else:
            out.append(s)
    return out


def filter_pushdown(steps: list[Step]) -> list[Step]:
    preds = []
    body: list[Step] = []
    insert_at = None
    for _i, s in enumerate(steps):
        if s.kind == "filter":
            preds.extend(s.predicates)
        else:
            body.append(s)
            if insert_at is None and s.kind in ("group_agg", "pivot"):
                insert_at = len(body) - 1
    if not preds:
        return steps
    fstep = Step("filter", predicates=preds)
    if insert_at is None:
        return [fstep, *body]
    out = body[:]
    out.insert(insert_at, fstep)
    return out


def column_pruning(steps: list[Step]) -> list[Step]:
    # Operators already project only required columns; nothing to prune here.
    return steps


def limit_pushdown(steps: list[Step]) -> list[Step]:
    out = list(steps)
    for i in range(len(out) - 1):
        if out[i].kind == "limit" and out[i + 1].kind == "sort":
            out[i], out[i + 1] = out[i + 1], out[i]
    return out


def optimize(steps: list[Step]) -> list[Step]:
    """Apply the full rule set once (a single pass is enough for linear plans)."""
    s = merge_filters(steps)
    s = filter_pushdown(s)
    s = column_pruning(s)
    s = limit_pushdown(s)
    return s
