"""Statistical operators: regression, multicollinearity, causality, cointegration."""

from __future__ import annotations

from typing import Any

import numpy as np

from .base import OperatorKind, OperatorResult, register_operator


@register_operator(
    "ols",
    OperatorKind.STATISTICAL,
    "Ordinary least squares regression with t-stats and R-squared.",
    inputs=["y", "X"],
    optional_deps=["statsmodels"],
)
def ols(y: Any, X: Any, add_intercept: bool = True) -> OperatorResult:
    import statsmodels.api as sm

    yy = np.asarray(y, dtype=float).ravel()
    XX = np.asarray(X, dtype=float)
    if XX.ndim == 1:
        XX = XX.reshape(-1, 1)
    if add_intercept:
        XX = sm.add_constant(XX)
    model = sm.OLS(yy, XX).fit()
    names = list(getattr(X, "columns", [f"x{i}" for i in range(XX.shape[1])]))
    if add_intercept:
        names = ["const"] + names
    findings = [
        {
            "term": names[i] if i < len(names) else f"b{i}",
            "coef": float(model.params[i]),
            "std_err": float(model.bse[i]),
            "t": float(model.tvalues[i]),
            "p_value": float(model.pvalues[i]),
        }
        for i in range(len(model.params))
    ]
    return OperatorResult(
        operator="ols",
        kind=OperatorKind.STATISTICAL.value,
        findings=findings,
        metrics={
            "r_squared": float(model.rsquared),
            "adj_r2": float(model.rsquared_adj),
            "f_pvalue": float(model.f_pvalue),
            "n": int(model.nobs),
        },
        meta={"formula": "ols(y ~ X)"},
    )


@register_operator(
    "vif",
    OperatorKind.STATISTICAL,
    "Variance Inflation Factor for each regressor.",
    inputs=["X"],
    optional_deps=["statsmodels"],
)
def vif(X: Any) -> OperatorResult:
    import statsmodels.api as sm
    from statsmodels.stats.outliers_influence import variance_inflation_factor

    XX = np.asarray(X, dtype=float)
    if XX.ndim == 1:
        XX = XX.reshape(-1, 1)
    names = list(getattr(X, "columns", [f"x{i}" for i in range(XX.shape[1])]))
    if len(names) < XX.shape[1]:
        names = [f"x{i}" for i in range(XX.shape[1])]
    XXc = sm.add_constant(XX)
    findings = []
    for i in range(1, XXc.shape[1]):
        vi = variance_inflation_factor(XXc, i)
        findings.append(
            {"term": names[i - 1], "vif": float(vi), "flag": bool(vi > 5.0 or vi == np.inf)}
        )
    return OperatorResult(
        operator="vif",
        kind=OperatorKind.STATISTICAL.value,
        findings=findings,
        metrics={"n_multicollinear": int(sum(f["flag"] for f in findings))},
        meta={},
    )


@register_operator(
    "granger",
    OperatorKind.STATISTICAL,
    "Granger causality test between two series.",
    inputs=["x", "y", "maxlag"],
    optional_deps=["statsmodels"],
)
def granger(x: Any, y: Any, maxlag: int = 5) -> OperatorResult:
    from statsmodels.tsa.stattools import grangercausalitytests

    xx = np.asarray(x, dtype=float).ravel()
    yy = np.asarray(y, dtype=float).ravel()
    n = min(len(xx), len(yy))
    data = np.column_stack([yy[:n], xx[:n]])
    res = grangercausalitytests(data, maxlag=maxlag, verbose=False)
    findings = []
    best_lag, best_p = None, 1.0
    for lag, tab in res.items():
        p = float(tab[0]["ssr_ftest"][1])
        findings.append({"lag": int(lag), "p_value": p, "causes": bool(p < 0.05)})
        if p < best_p:
            best_p, best_lag = p, int(lag)
    return OperatorResult(
        operator="granger",
        kind=OperatorKind.STATISTICAL.value,
        findings=findings,
        metrics={"best_lag": best_lag, "best_p": best_p},
        meta={"direction": "x -> y (granger-causes)"},
    )


@register_operator(
    "cointegration",
    OperatorKind.STATISTICAL,
    "Engle-Granger two-step cointegration test.",
    inputs=["x", "y"],
    optional_deps=["statsmodels"],
)
def cointegration(x: Any, y: Any) -> OperatorResult:
    from statsmodels.tsa.stattools import adfuller

    xx = np.asarray(x, dtype=float).ravel()
    yy = np.asarray(y, dtype=float).ravel()
    n = min(len(xx), len(yy))
    model = np.polyfit(xx[:n], yy[:n], 1)
    resid = yy[:n] - np.polyval(model, xx[:n])
    adf = adfuller(resid, autolag="AIC")
    t_stat, p = float(adf[0]), float(adf[1])
    return OperatorResult(
        operator="cointegration",
        kind=OperatorKind.STATISTICAL.value,
        findings=[{"residual_adf_t": t_stat, "p_value": p, "cointegrated": bool(p < 0.05)}],
        metrics={"cointegrated": bool(p < 0.05), "p_value": p},
        meta={"slope": float(model[0]), "intercept": float(model[1])},
    )
