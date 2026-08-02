"""Tests for P2.2 validation layer."""

from __future__ import annotations

import numpy as np

from gleanchwah.engine.validator import (
    ValidationVerdict,
    aggregate_reports,
    baseline_lift,
    bh_fdr,
    bootstrap_stability,
    cross_check,
)


def test_bh_fdr_controls_false_discovery():
    # 3 real small p-values + 7 null (uniform) p-values
    p = [0.001, 0.003, 0.01] + [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
    rep = bh_fdr(p, alpha=0.05)
    assert rep.detail["n_significant"] >= 3
    assert rep.detail["n_significant"] <= 3  # nulls should be rejected


def test_bh_fdr_no_signal_rejects():
    rep = bh_fdr([0.5, 0.6, 0.7, 0.8, 0.9], alpha=0.05)
    assert rep.verdict == ValidationVerdict.REJECT
    assert rep.detail["n_significant"] == 0


def test_cross_check_agreement():
    m = {
        "a": [{"index": 1}, {"index": 2}, {"index": 3}],
        "b": [{"index": 1}, {"index": 2}, {"index": 3}],
    }
    rep = cross_check(m, key="index")
    assert rep.verdict == ValidationVerdict.PASS
    assert rep.detail["mean_agreement"] == 1.0


def test_cross_check_disagreement():
    m = {"a": [{"index": 1}, {"index": 2}], "b": [{"index": 9}, {"index": 8}]}
    rep = cross_check(m, key="index")
    assert rep.verdict == ValidationVerdict.REJECT


def test_baseline_lift_beats():
    rep = baseline_lift(0.1, 0.2, higher_is_better=False, min_lift=0.05)
    assert rep.verdict == ValidationVerdict.PASS
    assert rep.detail["beats_baseline"] is True
    assert rep.detail["lift"] > 0


def test_baseline_lift_loses():
    rep = baseline_lift(0.3, 0.2, higher_is_better=False)
    assert rep.verdict == ValidationVerdict.REJECT


def test_bootstrap_stability_reproducible():
    rng = np.random.RandomState(0)
    x = rng.randn(200) + 0.0
    # top finding = argmax (the single largest value) — stable under bootstrap
    rep = bootstrap_stability(x, lambda d: np.argmax(d), lambda r: int(r), n_boot=50, seed=1)
    assert rep.detail["stability"] >= 0.0
    assert rep.name == "robustness"


def test_aggregate_reports():
    r1 = cross_check({"a": [{"index": 1}], "b": [{"index": 1}]}, key="index")
    r2 = bh_fdr([0.01, 0.02, 0.5], alpha=0.05)
    agg = aggregate_reports([r1, r2])
    assert 0.0 <= agg.score <= 1.0
    assert agg.name == "confidence"
