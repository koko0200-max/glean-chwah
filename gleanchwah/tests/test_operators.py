"""Tests for P2.1 operator matrix: registration + representative operators."""

from __future__ import annotations

import numpy as np
import pandas as pd

from gleanchwah.engine.operators import (
    OperatorKind,
    get_operator,
    list_operators,
    run_operator,
)


def test_registry_populated():
    names = list_operators()
    assert len(names) >= 12
    for required in [
        "contribution",
        "delta_decomposition",
        "lmdi",
        "adtributor",
        "changepoint",
        "stl",
        "sh_esd",
        "ols",
        "vif",
        "granger",
        "rf_importance",
        "kmeans",
        "did",
        "backtest_selector",
        "ensemble_vote",
        "threshold_rule",
    ]:
        assert required in names, f"missing operator {required}"


def test_operator_kinds():
    kinds = {get_operator(n)[0].kind for n in list_operators()}
    assert OperatorKind.DECOMPOSITION in kinds
    assert OperatorKind.TIME_SERIES in kinds
    assert OperatorKind.STATISTICAL in kinds
    assert OperatorKind.ML in kinds
    assert OperatorKind.CAUSAL in kinds
    assert OperatorKind.SELECTION in kinds


def test_contribution_sums_to_total():
    df = pd.DataFrame(
        {
            "seg": ["a", "b", "c"],
            "base": [100, 50, 30],
            "curr": [120, 40, 60],
        }
    )
    r = run_operator("contribution", df=df, dim_col="seg", base_col="base", current_col="curr")
    assert abs(r.metrics["total_delta"] - 40.0) < 1e-9
    contrib = sum(f["contribution"] for f in r.findings)
    assert abs(contrib - 1.0) < 1e-9


def test_changepoint_finds_mean_shift():
    y = np.r_[np.zeros(50), np.ones(50) * 5, np.zeros(50) * -2]
    r = run_operator("changepoint", values=y.tolist(), max_cps=3)
    idx = [f["index"] for f in r.findings]
    assert 50 in idx and 100 in idx


def test_ols_recovers_coefficients():
    rng = np.random.RandomState(0)
    X = rng.randn(300, 2)
    y = X[:, 0] * 2.0 - X[:, 1] * 1.0 + 0.01 * rng.randn(300)
    r = run_operator("ols", y=y, X=X)
    coefs = {f["term"]: f["coef"] for f in r.findings}
    assert abs(coefs.get("x0", 0) - 2.0) < 0.1
    assert abs(coefs.get("x1", 0) + 1.0) < 0.1
    assert r.metrics["r_squared"] > 0.95


def test_stl_decomposition():
    ts = (
        np.sin(np.arange(120) * 2 * np.pi / 12)
        + np.linspace(0, 3, 120)
        + np.random.RandomState(1).randn(120) * 0.2
    )
    r = run_operator("stl", values=ts.tolist(), period=12)
    assert "trend" in r.meta and "seasonal" in r.meta
    assert len(r.meta["trend"]) == 120


def test_threshold_rule_flags_spikes():
    y = np.r_[np.zeros(50), [20.0], np.zeros(49)]
    r = run_operator("threshold_rule", values=y.tolist(), mode="above", k=3.0)
    idx = [f["index"] for f in r.findings]
    assert 50 in idx


def test_ensemble_vote_merges():
    a = np.array([1, 0, 0, 1, 0])
    b = np.array([1, 1, 0, 0, 0])
    r = run_operator("ensemble_vote", votes=[a, b], threshold=0.5)
    flagged = {f["index"] for f in r.findings}
    assert 0 in flagged  # both agree
    assert 1 not in flagged  # only one


def test_backtest_selector_ranks():
    results = {"arima": {"mape": 0.2}, "naive": {"mape": 0.5}, "prophet": {"mape": 0.15}}
    r = run_operator("backtest_selector", results=results, metric="mape", higher_is_better=False)
    assert r.metrics["best"] == "prophet"
    assert r.findings[0]["model"] == "prophet"
