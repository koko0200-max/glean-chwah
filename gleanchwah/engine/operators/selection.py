"""Selection / aggregation operators: model selection, ensemble voting, rules."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .base import OperatorKind, OperatorResult, register_operator


@register_operator(
    "backtest_selector",
    OperatorKind.SELECTION,
    "Pick the best model from backtest results by a metric.",
    inputs=["results", "metric", "higher_is_better"],
)
def backtest_selector(
    results: dict[str, dict[str, float]],
    metric: str = "mape",
    higher_is_better: bool = False,
) -> OperatorResult:
    """``results`` maps model_name -> {metric: value, ...}.

    Returns models ranked by the chosen metric.
    """
    ranked = []
    for name, vals in results.items():
        if metric not in vals:
            continue
        ranked.append((name, float(vals[metric])))
    ranked.sort(key=lambda t: t[1], reverse=higher_is_better)
    findings = [
        {"model": n, "metric": metric, "value": v, "rank": i + 1} for i, (n, v) in enumerate(ranked)
    ]
    best = ranked[0][0] if ranked else None
    return OperatorResult(
        operator="backtest_selector",
        kind=OperatorKind.SELECTION.value,
        findings=findings,
        metrics={"best": best, "n_models": len(ranked)},
        meta={"metric": metric, "higher_is_better": higher_is_better},
    )


@register_operator(
    "ensemble_vote",
    OperatorKind.SELECTION,
    "Combine anomaly boolean/scores via majority or weighted vote.",
    inputs=["votes", "threshold", "weights"],
)
def ensemble_vote(
    votes: list[Any],
    threshold: float = 0.5,
    weights: list[float] | None = None,
) -> OperatorResult:
    """``votes`` is a list of equal-length boolean arrays or score arrays.

    For booleans: weighted fraction flagged; flagged if >= ``threshold``.
    For scores: averaged, flagged if mean >= ``threshold``.
    """
    arrays = [np.asarray(v, dtype=float).ravel() for v in votes]
    n = min(len(a) for a in arrays)
    arrays = [a[:n] for a in arrays]
    if weights is None:
        weights = [1.0] * len(arrays)
    w = np.array(weights, dtype=float)
    w = w / w.sum()
    if all(set(np.unique(a).tolist()) <= {0.0, 1.0} for a in arrays):
        combined = sum(wi * a for wi, a in zip(w, arrays, strict=False))
        consensus = combined > threshold
    else:
        combined = sum(wi * a for wi, a in zip(w, arrays, strict=False))
        consensus = combined > threshold
    findings = [
        {"index": int(i), "score": float(combined[i]), "flag": bool(consensus[i])}
        for i in np.where(consensus)[0]
    ]
    return OperatorResult(
        operator="ensemble_vote",
        kind=OperatorKind.SELECTION.value,
        findings=findings,
        metrics={"n_flagged": int(consensus.sum()), "total": n},
        meta={"threshold": threshold},
    )


@register_operator(
    "threshold_rule",
    OperatorKind.SELECTION,
    "Rule-based flagging against a static or rolling threshold.",
    inputs=["values", "threshold", "mode"],
)
def threshold_rule(
    values: Any,
    threshold: float | None = None,
    mode: str = "above",
    window: int = 0,
    k: float = 3.0,
) -> OperatorResult:
    """Flag points above/below a threshold.

    If ``threshold`` is None, use rolling mean + ``k``*std over ``window``
    (window=0 -> global mean/std).
    """
    y = np.asarray(values, dtype=float).ravel()
    if threshold is None:
        if window and window > 1:
            roll = pd.Series(y).rolling(window, min_periods=1)
            mu = roll.mean().to_numpy()
            sd = roll.std(ddof=0).to_numpy()
        else:
            mu = np.full(len(y), y.mean())
            sd = np.full(len(y), y.std(ddof=0))
        thr = mu + k * sd if mode == "above" else mu - k * sd
    else:
        thr = np.full(len(y), float(threshold))
    flags = y > thr if mode == "above" else y < thr
    findings = [
        {"index": int(i), "value": float(y[i]), "threshold": float(thr[i])}
        for i in np.where(flags)[0]
    ]
    return OperatorResult(
        operator="threshold_rule",
        kind=OperatorKind.SELECTION.value,
        findings=findings,
        metrics={"n_flagged": int(flags.sum()), "total": len(y)},
        meta={"mode": mode},
    )
