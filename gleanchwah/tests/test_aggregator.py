"""Regression tests for OLAP Aggregator numeric safety (§5.2).

Guards against inf/NaN leaking into percentage / share columns when the
previous period is zero or missing — a real defect in the original
``period_over_period`` implementation.
"""

import pandas as pd
import pytest

from gleanchwah.engine.olap.aggregator import Aggregator, _safe_pct


def test_period_over_period_zero_prev_is_null_not_inf():
    df = pd.DataFrame({"month": ["2024-01", "2024-02"], "sales": [0.0, 50.0]})
    res = Aggregator(df).period_over_period("sales", date_col="month")
    pct = res.data["sales_pct"].tolist()
    assert pd.isna(pct[0])  # no previous period
    assert pd.isna(pct[1])  # previous == 0 -> safe null, NOT inf
    assert not res.data["sales_pct"].isin([float("inf"), float("-inf")]).any()


def test_period_over_period_missing_prev_is_null():
    df = pd.DataFrame({"month": ["2024-01", "2024-02", "2024-03"], "sales": [100.0, 200.0, pd.NA]})
    res = Aggregator(df).period_over_period("sales", date_col="month")
    pct = res.data["sales_pct"].tolist()
    assert pd.isna(pct[0])
    assert pct[1] == pytest.approx(100.0)
    assert pd.isna(pct[2])  # prev is NaN -> null


def test_period_over_period_normal():
    df = pd.DataFrame(
        {"month": ["2024-01", "2024-02", "2024-03"], "sales": [100.0, 200.0, 150.0]},
    )
    res = Aggregator(df).period_over_period("sales", date_col="month")
    pct = res.data["sales_pct"].tolist()
    assert pd.isna(pct[0])
    assert pct[1] == pytest.approx(100.0)
    assert pct[2] == pytest.approx(-25.0)


def test_share_of_total_zero_total_no_inf():
    df = pd.DataFrame({"region": ["A", "B"], "sales": [0.0, 0.0]})
    res = Aggregator(df).share_of_total("sales", group_by="region")
    out = res.data
    assert (out["share"] == 0.0).all()
    assert (out["pct"] == 0.0).all()
    assert not out["share"].isin([float("inf"), float("-inf")]).any()


def test_safe_pct_helper():
    delta = pd.Series([10.0, -5.0, 3.0])
    prev = pd.Series([2.0, 0.0, pd.NA])
    out = _safe_pct(delta, prev)
    assert out[0] == pytest.approx(500.0)
    assert pd.isna(out[1])  # prev zero -> null
    assert pd.isna(out[2])  # prev NaN -> null
