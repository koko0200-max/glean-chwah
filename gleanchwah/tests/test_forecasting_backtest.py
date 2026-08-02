"""Tests for forecasting confidence intervals + rolling-origin backtest (§5.2)."""

from __future__ import annotations

import math

import pandas as pd
import pytest

from gleanchwah.engine.forecasting import (
    BacktestReport,
    TrendForecaster,
    _residual_ci,
    _z_score,
)


def _series(n: int = 20, start: int = 0) -> pd.DataFrame:
    dates = pd.date_range("2023-01-01", periods=n, freq="ME")
    return pd.DataFrame({"ds": dates, "y": list(range(start, start + n))})


# ── z-score / CI helpers ────────────────────────────────────────────────────


def test_z_score_known_levels():
    assert _z_score(0.95) == pytest.approx(1.96, abs=1e-3)
    assert _z_score(0.80) == pytest.approx(1.2816, abs=1e-3)
    assert _z_score(0.99) == pytest.approx(2.5758, abs=1e-3)


def test_z_score_unknown_falls_back():
    assert _z_score(0.1234) == pytest.approx(1.96, abs=1e-9)


def test_residual_ci_centered():
    lo, hi = _residual_ci(100.0, 10.0, 1.96).values()
    assert lo == pytest.approx(80.4, abs=1e-6)
    assert hi == pytest.approx(119.6, abs=1e-6)
    assert lo < 100.0 < hi


def test_residual_ci_zero_dispersion_uses_relative_fallback():
    # No residual dispersion → 10% relative proxy std, still z-scaled so
    # bounds stay finite (100 - 1.96*10 = 80.4, 100 + 1.96*10 = 119.6).
    ci = _residual_ci(100.0, 0.0, 1.96)
    assert ci["yhat_lower"] == pytest.approx(80.4, abs=1e-9)
    assert ci["yhat_upper"] == pytest.approx(119.6, abs=1e-9)


def test_residual_ci_zero_value_no_nan():
    ci = _residual_ci(0.0, 0.0, 1.96)
    assert math.isfinite(ci["yhat_lower"])
    assert math.isfinite(ci["yhat_upper"])


# ── Naive forecast CI ordering ─────────────────────────────────────────────


def test_naive_predict_ci_ordered_and_finite():
    res = TrendForecaster().predict(_series(), periods=2, model="naive", confidence=0.95)
    assert res.model_used == "naive"
    for p in res.predictions:
        assert math.isfinite(p["yhat_lower"])
        assert math.isfinite(p["yhat_upper"])
        assert p["yhat_lower"] <= p["yhat"] <= p["yhat_upper"]


# ── Backtest ────────────────────────────────────────────────────────────────


def test_backtest_naive_reports_metrics():
    df = _series(n=20)
    report = TrendForecaster().backtest(df, periods=3, n_splits=3, model="naive")
    assert isinstance(report, BacktestReport)
    assert report.n == 9  # 3 splits × 3 periods
    assert report.mae >= 0
    assert math.isfinite(report.mae)
    assert math.isfinite(report.rmse)
    assert math.isfinite(report.mape)  # all values non-zero


def test_backtest_deterministic():
    df = _series(n=20)
    f = TrendForecaster()
    r1 = f.backtest(df, periods=3, n_splits=3, model="naive")
    r2 = f.backtest(df, periods=3, n_splits=3, model="naive")
    assert r1.mae == r2.mae
    assert r1.rmse == r2.rmse


def test_backtest_insufficient_data_returns_empty():
    df = _series(n=5)  # below min_len = periods*(n_splits+1)+1 = 13
    report = TrendForecaster().backtest(df, periods=3, n_splits=3, model="naive")
    assert report.n == 0
    assert math.isnan(report.mae)
    assert math.isnan(report.rmse)


# ── ARIMA CI uses residual dispersion when statsmodels is available ─────────


def test_arima_ci_uses_residuals():
    _statsmodels = pytest.importorskip("statsmodels")
    df = _series(n=24)
    res = TrendForecaster().predict(df, periods=3, model="arima", confidence=0.95)
    assert res.model_used == "arima"
    for p in res.predictions:
        assert math.isfinite(p["yhat_lower"])
        assert math.isfinite(p["yhat_upper"])
        assert p["yhat_lower"] <= p["yhat"] <= p["yhat_upper"]
