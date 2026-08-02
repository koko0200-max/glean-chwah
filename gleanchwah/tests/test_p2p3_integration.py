"""Integration tests: operator matrix + validator wired into engine + skills (P2/P3)."""

from __future__ import annotations

import asyncio
import importlib.util
import os

import numpy as np
import pandas as pd

import gleanchwah.engine as E


def _load_skill(name: str):
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.path.join(repo, "skills", "builtin", f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_diagnose_detects_spike():
    rng = np.random.RandomState(3)
    y = np.sin(np.arange(120) * 2 * np.pi / 12) + np.linspace(0, 4, 120) + rng.randn(120) * 0.3
    y[60] += 8
    y[90:] += 4
    diag = E.AnomalyDetector().diagnose(y.tolist(), period=12)
    consensus = [f["index"] for f in diag["consensus"]]
    assert 60 in consensus
    assert 90 in consensus
    assert diag["validation"]["verdict"] in ("pass", "review")


def test_diagnose_clean_series():
    rng = np.random.RandomState(4)
    y = np.sin(np.arange(120) * 2 * np.pi / 12) + np.linspace(0, 4, 120) + rng.randn(120) * 0.3
    diag = E.AnomalyDetector().diagnose(y.tolist(), period=12)
    assert diag["validation"]["detail"]["total_flagged"] is not None


def test_forecaster_select_best():
    res = E.TrendForecaster().select_best(
        {"naive": {"mape": 0.2}, "arima": {"mape": 0.12}}, metric="mape"
    )
    assert res["metrics"]["best"] == "arima"


def test_forecaster_decompose_and_validate():
    df = pd.DataFrame(
        {
            "ds": pd.date_range("2020-01-01", periods=60, freq="ME"),
            "y": np.linspace(10, 50, 60) + np.sin(np.arange(60) * 2 * np.pi / 12) * 3,
        }
    )
    dec = E.TrendForecaster().decompose(df, period=12)
    assert "strength_trend" in dec["meta"]
    val = E.TrendForecaster().validate_forecast(0.12, 0.2, higher_is_better=False)
    assert val["verdict"] == "pass"


def test_narrator_roundtrip_from_diagnosis():
    rng = np.random.RandomState(5)
    y = np.sin(np.arange(120) * 2 * np.pi / 12) + rng.randn(120) * 0.3
    y[60] += 8
    diag = E.AnomalyDetector().diagnose(y.tolist(), period=12)
    ins = E.assemble_from_diagnosis(diag)
    assert ins.claim.confidence >= 0.0
    assert "结论" in ins.to_narrative()


def test_memory_promotes_diagnosis():
    rng = np.random.RandomState(6)
    y = np.sin(np.arange(120) * 2 * np.pi / 12) + rng.randn(120) * 0.3
    y[60] += 8
    diag = E.AnomalyDetector().diagnose(y.tolist(), period=12)
    ins = E.assemble_from_diagnosis(diag)
    store = E.MemoryStore()
    th = store.create_thread("诊断会话")
    ok = E.promote_insight(store, ins, key="diag:demo", thread_id=th.id)
    assert isinstance(ok, bool)


def test_skill_diagnose_runs():
    skill = _load_skill("analytics_diagnose")
    rng = np.random.RandomState(7)
    y = np.sin(np.arange(100) * 2 * np.pi / 12) + rng.randn(100) * 0.3
    y[50] += 7
    out = asyncio.run(skill.execute({"values": y.tolist()}))
    assert isinstance(out, str) and len(out) > 0


def test_skill_orchestrator_runs():
    skill = _load_skill("analytics_orchestrator")
    rng = np.random.RandomState(8)
    y = np.sin(np.arange(100) * 2 * np.pi / 12) + rng.randn(100) * 0.3
    y[50] += 7
    out = asyncio.run(skill.execute({"question": "检测异常", "values": y.tolist()}))
    assert "剧本" in out


def test_skill_forecast_runs():
    skill = _load_skill("analytics_forecast")
    df_rows = [
        {"ds": pd.Timestamp("2020-01-01") + pd.Timedelta(days=30 * i), "y": float(i + np.sin(i))}
        for i in range(48)
    ]
    out = asyncio.run(skill.execute({"dataframe": df_rows}))
    assert isinstance(out, str) and len(out) > 0
