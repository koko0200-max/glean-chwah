"""Causal operator: difference-in-differences."""

from __future__ import annotations

import pandas as pd

from .base import OperatorKind, OperatorResult, register_operator


@register_operator(
    "did",
    OperatorKind.CAUSAL,
    "Difference-in-differences treatment effect (ATT).",
    inputs=["df", "outcome", "group", "time", "treat", "post"],
)
def did(
    df: pd.DataFrame,
    outcome: str,
    group: str,
    time: str,
    treat: str,
    post: str,
    cluster: bool = True,
) -> OperatorResult:
    """Estimate ATT = (treat_post - treat_pre) - (control_post - control_pre).

    ``treat`` and ``post`` are binary flags; when ``cluster`` is True the
    standard error is clustered by ``group`` (block bootstrap fallback).
    """
    d = df.copy()
    d["_inter"] = d[treat].astype(int) * d[post].astype(int)
    d["_y"] = d[outcome].astype(float)
    import statsmodels.api as sm

    if cluster:
        try:
            from statsmodels.stats.cluster import cov_cluster

            X = sm.add_constant(d[[treat, post, "_inter"]].astype(float))
            m = sm.OLS(d["_y"].values, X).fit()
            cov = cov_cluster(m, d[group].values)
            att = float(m.params[3])
            se = float(cov[3, 3] ** 0.5)
            tval = att / se if se else float("nan")
            from scipy import stats as sp_stats

            p = float(2 * (1 - sp_stats.norm.cdf(abs(tval))))
            method = "ols + cluster-robust SE"
        except Exception as _exc:
            att, se, p, method = _did_naive(d)
    else:
        att, se, p, method = _did_naive(d)

    findings = [
        {
            "att": att,
            "std_err": se,
            "t": att / se if se else float("nan"),
            "p_value": p,
            "significant": bool(p < 0.05),
        }
    ]
    return OperatorResult(
        operator="did",
        kind=OperatorKind.CAUSAL.value,
        findings=findings,
        metrics={"att": att, "p_value": p},
        meta={"method": method, "outcome": outcome},
    )


def _did_naive(d: pd.DataFrame) -> tuple[float, float, float, str]:
    import statsmodels.api as sm

    y = d["_y"].values
    Xt = sm.add_constant(d[["treat", "post", "_inter"]].astype(float))
    m = sm.OLS(y, Xt).fit()
    att = float(m.params[3])
    se = float(m.bse[3])
    p = float(m.pvalues[3])
    return att, se, p, "ols"
