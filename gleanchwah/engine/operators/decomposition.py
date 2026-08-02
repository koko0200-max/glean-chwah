"""Decomposition operators: how a change in a total is attributed to parts."""

from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from .base import OperatorKind, OperatorResult, register_operator


@register_operator(
    "contribution",
    OperatorKind.DECOMPOSITION,
    "Per-segment contribution to the total change of a metric.",
    inputs=["df", "dim_col", "base_col", "current_col"],
)
def contribution(
    df: pd.DataFrame,
    dim_col: str,
    base_col: str,
    current_col: str,
) -> OperatorResult:
    """Attribute the total delta of ``current - base`` to each dimension value."""
    base = df[[dim_col, base_col]].rename(columns={base_col: "v"})
    curr = df[[dim_col, current_col]].rename(columns={current_col: "v"})
    pivot = pd.concat([base.set_index(dim_col)["v"], curr.set_index(dim_col)["v"]], axis=1)
    pivot.columns = ["base", "current"]
    pivot["delta"] = pivot["current"] - pivot["base"]
    total_delta = float(pivot["delta"].sum())
    pivot = pivot.sort_values("delta", key=np.abs, ascending=False)
    findings = []
    for idx, row in pivot.iterrows():
        contr = (row["delta"] / total_delta) if total_delta != 0 else 0.0
        findings.append(
            {
                "dim": idx,
                "base": float(row["base"]),
                "current": float(row["current"]),
                "delta": float(row["delta"]),
                "contribution": float(contr),
            }
        )
    return OperatorResult(
        operator="contribution",
        kind=OperatorKind.DECOMPOSITION.value,
        findings=findings,
        metrics={"total_delta": total_delta},
        meta={"dim_col": dim_col},
    )


def _shapley_factors(values0, values1, func):
    """Shapley decomposition of func(values1)-func(values0) across factors."""
    k = len(values0)
    total = func(values1) - func(values0)
    contrib = np.zeros(k)
    # marginal over all orderings (exact for <= ~10 factors)
    for perm in itertools.permutations(range(k)):
        perm = list(perm)
        # cumulative coalition built in permutation order
        coal = list(values0)
        for _pos, fi in enumerate(perm):
            prev = list(coal)
            coal[fi] = values1[fi]
            v_prev = func(np.array(prev))
            v_now = func(np.array(coal))
            # weight by number of orderings with this marginal (1/k by symmetry)
            contrib[fi] += v_now - v_prev
    contrib = contrib / k
    return contrib, total


@register_operator(
    "delta_decomposition",
    OperatorKind.DECOMPOSITION,
    "Shapley additive decomposition of a target change into factor contributions.",
    inputs=["df", "factor_cols", "target_col"],
)
def delta_decomposition(
    df: pd.DataFrame,
    factor_cols: list[str],
    target_col: str | None = None,
) -> OperatorResult:
    """Decompose the change in ``target_col`` (or the product of factors)
    between the first and last row into fair Shapley contributions."""
    factors = df[factor_cols].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    if target_col is not None:
        targets = pd.to_numeric(df[target_col], errors="coerce").to_numpy(dtype=float)
    else:
        targets = factors.prod(axis=1)
    v0, v1 = float(targets[0]), float(targets[-1])
    contrib, total = _shapley_factors(
        factors[0], factors[-1], lambda a: float(np.prod(a)) if target_col is None else float(a[0])
    )
    if target_col is not None:
        # recompute with explicit target via row identity: target change = sum of
        # factor effects is only exact for multiplicative; for explicit target we
        # attribute via per-row product proxy then rescale to observed delta.
        obs = v1 - v0
        scale = obs / contrib.sum() if contrib.sum() != 0 else 0.0
        contrib = contrib * scale
        total = obs
    findings = [
        {
            "factor": c,
            "contribution": float(contrib[i]),
            "share": float(contrib[i] / total) if total else 0.0,
        }
        for i, c in enumerate(factor_cols)
    ]
    findings.sort(key=lambda r: abs(r["contribution"]), reverse=True)
    return OperatorResult(
        operator="delta_decomposition",
        kind=OperatorKind.DECOMPOSITION.value,
        findings=findings,
        metrics={"total_delta": total, "base": v0, "current": v1},
        meta={"factor_cols": factor_cols, "target_col": target_col},
    )


def _log_mean(a: float, b: float) -> float:
    if a <= 0 or b <= 0:
        return 0.0
    if a == b:
        return a
    return (a - b) / (np.log(a) - np.log(b))


@register_operator(
    "lmdi",
    OperatorKind.DECOMPOSITION,
    "LMDI-I additive factor decomposition of an aggregate identity.",
    inputs=["df", "factor_cols", "agg_col"],
)
def lmdi(
    df: pd.DataFrame,
    factor_cols: list[str],
    agg_col: str = "value",
) -> OperatorResult:
    """Decompose the change of V = Σ_i (Π_k x_{i,k}) using additive LMDI-I.

    ``df`` has one row per sub-sector ``i`` and two snapshots given by
    ``period_col`` in {t0, t1} (defaults to first/last sorted periods).
    """
    period_col = "period" if "period" in df.columns else df.columns[0]
    periods = sorted(df[period_col].unique())
    t0, t1 = periods[0], periods[-1]
    d0 = df[df[period_col] == t0].reset_index(drop=True)
    d1 = df[df[period_col] == t1].reset_index(drop=True)
    n = len(d0)
    x0 = d0[factor_cols].to_numpy(dtype=float)
    x1 = d1[factor_cols].to_numpy(dtype=float)
    v0 = d0[agg_col].to_numpy(dtype=float)
    v1 = d1[agg_col].to_numpy(dtype=float)
    contrib = np.zeros(len(factor_cols))
    for k in range(len(factor_cols)):
        s = 0.0
        for i in range(n):
            if x1[i, k] > 0 and x0[i, k] > 0:
                s += _log_mean(v1[i], v0[i]) * np.log(x1[i, k] / x0[i, k])
        contrib[k] = s
    total = float(v1.sum() - v0.sum())
    findings = [
        {
            "factor": factor_cols[k],
            "contribution": float(contrib[k]),
            "share": float(contrib[k] / total) if total else 0.0,
        }
        for k in range(len(factor_cols))
    ]
    findings.sort(key=lambda r: abs(r["contribution"]), reverse=True)
    return OperatorResult(
        operator="lmdi",
        kind=OperatorKind.DECOMPOSITION.value,
        findings=findings,
        metrics={"total_delta": total, "base": float(v0.sum()), "current": float(v1.sum())},
        meta={"factor_cols": factor_cols},
    )


@register_operator(
    "adtributor",
    OperatorKind.DECOMPOSITION,
    "Adtributor root-cause: rank dimension values by ERP x surprisal.",
    inputs=["df", "dim_col", "suspicious_col", "diagnostic_col"],
)
def adtributor(
    df: pd.DataFrame,
    dim_col: str,
    suspicious_col: str,
    diagnostic_col: str,
) -> OperatorResult:
    """Return ranked root causes for a shift in ``suspicious_col``.

    Explanation Power (ERP) measures how much of the total change each
    dimension value explains; Surprisal measures how anomalous its
    ``diagnostic_col`` shift is (KL vs a flat distribution).  Score = ERP *
    (1 + surprisal).
    """
    d0 = (
        df[df["period"] == df["period"].min()]
        if "period" in df.columns
        else df.iloc[: len(df) // 2]
    )
    d1 = (
        df[df["period"] == df["period"].max()]
        if "period" in df.columns
        else df.iloc[len(df) // 2 :]
    )
    try:
        s0 = d0.set_index(dim_col)[suspicious_col]
        s1 = d1.set_index(dim_col)[suspicious_col]
        g0 = d0.set_index(dim_col)[diagnostic_col]
        g1 = d1.set_index(dim_col)[diagnostic_col]
    except Exception as _exc:
        s0 = pd.Series(d0[suspicious_col].to_numpy(), index=d0[dim_col])
        s1 = pd.Series(d1[suspicious_col].to_numpy(), index=d1[dim_col])
        g0 = pd.Series(d0[diagnostic_col].to_numpy(), index=d0[dim_col])
        g1 = pd.Series(d1[diagnostic_col].to_numpy(), index=d1[dim_col])
    total_delta = float((s1 - s0).sum())
    findings = []
    for dim in s0.index:
        delta = float(s1.get(dim, 0) - s0.get(dim, 0))
        erp = abs(delta / total_delta) if total_delta else 0.0
        gd0, gd1 = float(g0.get(dim, 0)), float(g1.get(dim, 0))
        # surprisal: deviation of diagnostic ratio from 1, in nats
        if gd0 > 0 and gd1 > 0:
            r = gd1 / gd0
            surprisal = float(abs(np.log(r)))
        else:
            surprisal = 0.0
        findings.append(
            {
                "dim": dim,
                "suspicious_delta": delta,
                "erp": erp,
                "diagnostic_change": gd1 - gd0,
                "surprisal": surprisal,
                "score": erp * (1 + surprisal),
            }
        )
    findings.sort(key=lambda r: r["score"], reverse=True)
    return OperatorResult(
        operator="adtributor",
        kind=OperatorKind.DECOMPOSITION.value,
        findings=findings,
        metrics={"total_delta": total_delta},
        meta={"suspicious_col": suspicious_col, "diagnostic_col": diagnostic_col},
    )
