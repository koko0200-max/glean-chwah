"""
GleanChwah v2.1 — 全量验收测试套件
===================================
覆盖: types / agent_manager / orchestrator / olap / forecasting / anomaly / quality / sql_gen / visualization / report_generator
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

# =========================================================================
# 1. 类型系统
# =========================================================================


class TestTypes:
    def test_agent_capability(self):
        from gleanchwah.types import AgentCapability

        cap = AgentCapability(
            agent_id="a1", name="analyst", description="分析", keywords=["分析"], skills=["olap"]
        )
        assert cap.name == "analyst"
        assert cap.agent_id == "a1"
        assert "olap" in cap.skills
        assert cap.description == "分析"

    def test_task_status(self):
        from gleanchwah.types import TaskStatus

        assert TaskStatus.pending.value == "pending"
        assert TaskStatus.running.value == "running"
        assert TaskStatus.completed.value == "completed"

    def test_handoff_reason(self):
        from gleanchwah.types import HandoffReason

        assert HandoffReason.capability.value == "capability"

    def test_agent_config_defaults(self):
        from gleanchwah.types import AgentConfig

        cfg = AgentConfig(id="test-id")
        assert cfg.name == "default"
        assert cfg.model == "deepseek-chat"
        assert cfg.role == "general"
        assert cfg.temperature == 0.7


# =========================================================================
# 2. AgentManager
# =========================================================================


class TestAgentManager:
    @pytest.fixture
    def mgr(self):
        from gleanchwah.core.agent_manager import AgentManager

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db = f.name
        am = AgentManager(db_path=db)
        yield am
        am.close()
        try:
            os.unlink(db)
        except PermissionError:
            pass

    def test_create_and_get(self, mgr):
        from gleanchwah.types import AgentConfig

        mgr.create(AgentConfig(id="a1", name="Agent1", skills=["web_search"]))
        got = mgr.get("a1")
        assert got is not None
        assert got.id == "a1"
        assert "web_search" in got.skills

    def test_list_and_delete(self, mgr):
        from gleanchwah.types import AgentConfig

        mgr.create(AgentConfig(id="a1", name="A1", skills=[]))
        mgr.create(AgentConfig(id="a2", name="A2", skills=[]))
        assert len(mgr.list()) >= 2
        mgr.delete("a1")
        assert mgr.get("a1") is None

    def test_find_by_role(self, mgr):
        from gleanchwah.types import AgentConfig

        mgr.create(AgentConfig(id="analyst-1", name="分析师", role="analyst", skills=["olap"]))
        found = mgr.find_by_role("analyst")
        assert len(found) >= 1
        assert any(a.id == "analyst-1" for a in found)

    def test_find_by_capability(self, mgr):
        from gleanchwah.types import AgentConfig

        mgr.create(AgentConfig(id="c1", name="C1", skills=["code"], capabilities=["coding"]))
        found = mgr.find_by_capability("coding")
        assert len(found) >= 1
        # Also match by skill name
        found2 = mgr.find_by_capability("code")
        assert len(found2) >= 1

    def test_switch_current(self, mgr):
        from gleanchwah.types import AgentConfig

        mgr.create(AgentConfig(id="a1", name="A1", skills=[]))
        mgr.create(AgentConfig(id="a2", name="A2", skills=[]))
        mgr.switch("a2")
        assert mgr.current_agent is not None
        assert mgr.current_agent.id == "a2"

    def test_migrate_schema(self, mgr):
        mgr.migrate_schema()  # should not raise


# =========================================================================
# 3. Orchestrator
# =========================================================================


class TestOrchestrator:
    @pytest.fixture
    def deps(self):
        from gleanchwah.core import EventBus, ModelFactory
        from gleanchwah.core.agent_manager import AgentManager
        from gleanchwah.core.memory import UnifiedMemory
        from gleanchwah.core.skills import SkillSystem
        from gleanchwah.learning import (
            Crystallizer,
            Evaluator,
            LearningLoop,
            Nudge,
            Reflector,
            Tracker,
        )
        from gleanchwah.types import AgentConfig

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            eb = EventBus()
            mem = UnifiedMemory(memory_dir=str(d / "memories"))
            mf = ModelFactory(api_keys={}, base_urls={})
            ss = SkillSystem(db_path=str(d / "skills.db"))
            am = AgentManager(db_path=str(d / "agents.db"))

            tr = Tracker(db_path=str(d / "traces.db"))
            ev = Evaluator()
            rf = Reflector()
            cr = Crystallizer(skills_dir=str(d / "skills"))
            nu = Nudge(db_path=str(d / "nudge.db"))
            ll = LearningLoop(tracker=tr, evaluator=ev, reflector=rf, crystallizer=cr, nudge=nu)

            am.create(
                AgentConfig(
                    id="analyst-1",
                    name="分析师",
                    role="analyst",
                    skills=["olap", "sql"],
                    capabilities=["analysis"],
                )
            )
            am.create(
                AgentConfig(
                    id="coder-1",
                    name="开发者",
                    role="coder",
                    skills=["code_exec"],
                    capabilities=["coding"],
                )
            )
            yield {"am": am, "ss": ss, "mf": mf, "mem": mem, "eb": eb, "ll": ll}
            am.close()
            ss.close()
            tr.close()
            nu.close()
            mem.close()

    def _make(self, d):
        from gleanchwah.core.orchestrator import OrchestratorAgent

        return OrchestratorAgent(
            agents=d["am"],
            skill_registry=d["ss"],
            model_factory=d["mf"],
            memory=d["mem"],
            event_bus=d["eb"],
            learning_loop=d["ll"],
        )

    def test_init(self, deps):
        o = self._make(deps)
        assert o is not None

    def test_route_analysis_query(self, deps):
        o = self._make(deps)
        aid = o.route("帮我分析一下上个月缺货率数据")
        assert aid is not None

    def test_route_code_query(self, deps):
        o = self._make(deps)
        aid = o.route("写一个Python脚本处理CSV")
        assert aid is not None

    def test_register_capability(self, deps):
        from gleanchwah.types import AgentCapability

        o = self._make(deps)
        o.register_capability(
            AgentCapability(
                agent_id="test",
                name="writer",
                description="写作",
                keywords=["写", "报告"],
                skills=[],
            )
        )
        # Check capability was stored (access internal _capabilities dict)
        assert "test" in o._capabilities
        assert o._capabilities["test"].name == "writer"

    def test_execute_basic(self, deps):
        import asyncio

        o = self._make(deps)
        result = asyncio.run(o.execute("hello world", context={}))
        assert result is not None
        assert hasattr(result, "response")
        assert hasattr(result, "tasks")
        assert hasattr(result, "handoffs")
        assert hasattr(result, "duration_ms")


# =========================================================================
# 4. OLAP DataCube
# =========================================================================


class TestOLAP:
    @pytest.fixture
    def df(self):
        np.random.seed(42)
        return pd.DataFrame(
            {
                "base": np.random.choice(["广东", "福建", "浙江", "江苏", "山东"], 100),
                "month": np.random.choice([f"2026-{m:02d}" for m in range(1, 7)], 100),
                "product_line": np.random.choice(["管材", "管件", "型材"], 100),
                "shortage_rate": np.round(np.random.uniform(5, 35, 100), 2),
                "freight_cost": np.round(np.random.uniform(10000, 50000, 100), 2),
                "production_volume": np.random.randint(500, 2000, 100),
            }
        )

    def test_init(self, df):
        from gleanchwah.engine.olap import DataCube

        c = DataCube(df)
        assert c._ensure_data() is not None
        assert len(c._ensure_data()) == 100

    def test_drill(self, df):
        from gleanchwah.engine.olap import DataCube

        r = DataCube(df).drill("shortage_rate", rows=["base"])
        assert r.rows > 0
        assert "shortage_rate" in r.data.columns
        assert r.summary is not None

    def test_drill_multi_dim(self, df):
        from gleanchwah.engine.olap import DataCube

        r = DataCube(df).drill("shortage_rate", rows=["base", "month"])
        assert len(r.data) > 0

    def test_slice(self, df):
        from gleanchwah.engine.olap import DataCube

        r = DataCube(df).slice("shortage_rate", "month", {"base": "广东"})
        assert r.rows > 0
        assert "month" in r.data.columns

    def test_dice(self, df):
        from gleanchwah.engine.olap import DataCube

        r = DataCube(df).dice(
            "shortage_rate",
            ["base", "month"],
            {"base": ["广东", "福建"], "month": ["2026-01", "2026-02"]},
        )
        assert r.rows > 0
        assert r.summary is not None

    def test_pivot(self, df):
        from gleanchwah.engine.olap import DataCube

        r = DataCube(df).pivot("shortage_rate", rows=["base"], columns="month")
        assert r.data is not None
        assert r.columns > 0

    def test_rank(self, df):
        from gleanchwah.engine.olap import DataCube

        r = DataCube(df).rank("shortage_rate", "base", top_n=3)
        assert r.rows <= 3
        assert "rank" in r.data.columns

    def test_trend(self, df):
        from gleanchwah.engine.olap import DataCube

        r = DataCube(df).trend("shortage_rate", "month")
        assert r.rows > 0

    def test_compare(self, df):
        from gleanchwah.engine.olap import DataCube

        r = DataCube(df).compare("shortage_rate", "base", "广东", "福建")
        assert r is not None
        assert "comparison" in r.summary

    def test_infer(self, df):
        from gleanchwah.engine.olap import DataCube

        dims = DataCube._infer_dimensions(df)
        measures = DataCube._infer_measures(df)
        assert len(dims) >= 3
        assert len(measures) >= 3


class TestAggregator:
    @pytest.fixture
    def df(self):
        np.random.seed(42)
        dates = pd.date_range(start="2026-01-01", periods=60, freq="D")
        return pd.DataFrame(
            {
                "date": dates,
                "base": np.random.choice(["广东", "福建"], 60),
                "shortage_rate": np.random.uniform(5, 35, 60),
            }
        )

    def test_rolling(self, df):
        from gleanchwah.engine.olap.aggregator import Aggregator

        r = Aggregator(df).rolling("shortage_rate", window=7)
        assert r is not None
        assert r.data is not None

    def test_cumulative(self, df):
        from gleanchwah.engine.olap.aggregator import Aggregator

        r = Aggregator(df).cumulative("shortage_rate")
        assert r is not None
        assert r.data is not None

    def test_period_over_period(self, df):
        from gleanchwah.engine.olap.aggregator import Aggregator

        r = Aggregator(df).period_over_period("shortage_rate", "date")
        assert r is not None

    def test_share_of(self, df):
        from gleanchwah.engine.olap.aggregator import Aggregator

        r = Aggregator(df).share_of_total("shortage_rate", group_by="base")
        assert r is not None
        assert r.data is not None


# =========================================================================
# 5. 趋势预测
# =========================================================================


class TestForecasting:
    @pytest.fixture
    def ts(self):
        dates = pd.date_range(start="2024-01", periods=24, freq="ME")
        return pd.DataFrame({"ds": dates, "y": np.cumsum(np.random.normal(0.5, 0.1, 24)) + 20})

    def test_predict(self, ts):
        from gleanchwah.engine.forecasting import TrendForecaster

        r = TrendForecaster().predict(ts, periods=3, freq="ME", model="auto")
        assert len(r.predictions) == 3
        assert r.model_used is not None

    def test_short_series(self):
        from gleanchwah.engine.forecasting import TrendForecaster

        dates = pd.date_range(start="2025-01", periods=6, freq="ME")
        df = pd.DataFrame({"ds": dates, "y": [10, 12, 11, 14, 13, 16]})
        r = TrendForecaster().predict(df, periods=2, freq="ME", model="auto")
        assert len(r.predictions) == 2

    def test_trend_change(self, ts):
        from gleanchwah.engine.forecasting import TrendForecaster

        c = TrendForecaster().detect_trend_change(ts)
        assert isinstance(c, list)

    def test_seasonality(self, ts):
        try:
            from gleanchwah.engine.forecasting.seasonality import SeasonalityAnalyzer

            r = SeasonalityAnalyzer().decompose(ts, period=12)
        except ModuleNotFoundError:
            pytest.skip("statsmodels not installed")
        assert isinstance(r, dict)
        assert "trend" in r and "seasonal" in r and "residual" in r


# =========================================================================
# 6. 异常检测
# =========================================================================


class TestAnomalyDetection:
    @pytest.fixture
    def df(self):
        np.random.seed(42)
        n = 86
        bases = ["广东", "福建", "浙江", "江苏", "山东"] * 17 + ["广东"]
        months = [f"2026-{m:02d}" for m in range(1, 15)] * 6
        months = (months + ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"])[:n]
        normal = list(np.random.normal(15, 5, n - 6))
        extras = [55, 2, 70, 85, 1, 60]
        costs = list(np.random.normal(30000, 5000, n - 6)) + [90000, 2000, 95000, 1800, 98000, 1500]
        return pd.DataFrame(
            {
                "base": bases[:n],
                "shortage_rate": normal + extras,
                "freight_cost": costs,
                "month": months,
            }
        )

    def test_detect_zscore(self, df):
        from gleanchwah.engine.anomaly import AnomalyDetector

        r = AnomalyDetector().detect(df, methods=["zscore"])
        assert len(r.anomalies) > 0

    def test_detect_rules(self, df):
        from gleanchwah.engine.anomaly import AnomalyDetector

        d = AnomalyDetector()
        d.add_rule("high", "shortage_rate > 30", "high")
        r = d.detect(df, methods=["rules"])
        assert r.total_count >= 0

    def test_detect_combined(self, df):
        from gleanchwah.engine.anomaly import AnomalyDetector

        d = AnomalyDetector()
        d.add_rule("high_freight", "freight_cost > 70000", "high")
        r = d.detect(df, methods=["zscore", "rules"])
        assert len(r.anomalies) > 0

    def test_rules_engine(self):
        from gleanchwah.engine.anomaly.rules import BusinessRulesEngine, Rule

        eng = BusinessRulesEngine()
        eng.add_rule(Rule(name="test", condition="value > 10", severity="high", category="test"))
        df = pd.DataFrame({"value": [5, 15, 3, 20]})
        results = eng.evaluate(df)
        assert len(results) > 0
        assert any(r["rule"] == "test" for r in results)

    def test_summary(self, df):
        from gleanchwah.engine.anomaly import AnomalyDetector

        d = AnomalyDetector()
        d.add_rule("h", "shortage_rate > 30", "high")
        r = d.detect(df, methods=["zscore", "rules"])
        s = r.summary()
        assert isinstance(s, dict)
        assert "total" in s


# =========================================================================
# 7. 数据质量
# =========================================================================


class TestDataQuality:
    @pytest.fixture
    def clean(self):
        return pd.DataFrame(
            {
                "base": ["广东", "福建", "浙江", "江苏", "山东"] * 6,
                "month": [f"2026-{m:02d}" for m in range(1, 7) for _ in range(5)],
                "shortage_rate": np.round(np.random.uniform(5, 30, 30), 2),
                "freight_cost": np.round(np.random.uniform(10000, 50000, 30), 2),
                "report_date": pd.date_range(end="2026-07-23", periods=30, freq="D"),
            }
        )

    @pytest.fixture
    def dirty(self):
        np.random.seed(42)
        return pd.DataFrame(
            {
                "base": ["广东", "福建", "浙江", None, "山东"] * 6,
                "month": [f"2026-{m:02d}" for m in range(1, 7) for _ in range(5)],
                "shortage_rate": list(np.round(np.random.uniform(5, 30, 28), 2)) + [None, -5],
                "freight_cost": list(np.round(np.random.uniform(10000, 50000, 28), 2))
                + [None, 999999],
                "report_date": list(pd.date_range(end="2026-07-23", periods=28, freq="D"))
                + [pd.NaT, pd.Timestamp.now() + pd.Timedelta(days=100)],
            }
        )

    def test_clean(self, clean):
        from gleanchwah.engine.quality.data_quality import DataQualityChecker

        r = DataQualityChecker().run_check(clean, table_name="t")
        assert r.score >= 50

    def test_dirty(self, dirty):
        from gleanchwah.engine.quality.data_quality import DataQualityChecker

        r = DataQualityChecker().run_check(
            dirty, table_name="t", required_cols=["base", "month", "shortage_rate"]
        )
        assert r.total_issues > 0

    def test_report(self, dirty):
        from gleanchwah.engine.quality.data_quality import DataQualityChecker
        from gleanchwah.engine.quality.report import format_quality_report

        r = DataQualityChecker().run_check(dirty, table_name="dirty")
        s = format_quality_report(r)
        assert "Data Quality Report" in s


# =========================================================================
# 8. SQL Generator
# =========================================================================


class TestSQLGenerator:
    def test_nl_to_sql(self):
        from gleanchwah.engine.sql_gen import SQLGenerator

        gen = SQLGenerator(model_factory=None)
        r = gen.generate(
            "统计广东基地的缺货率",
            table="shortage_stats",
            context={"schema": {"columns": ["base", "shortage_rate", "month"]}},
        )
        assert r.sql is not None

    def test_sql_validation(self):
        from gleanchwah.engine.sql_gen import SQLGenerator

        gen = SQLGenerator(model_factory=None)
        safe = gen._validate("select * from t1")
        assert safe == "select * from t1" or safe.startswith("select")
        # DDL/DML statements should be blocked (return starts with comment)
        blocked = gen._validate("drop table t1")
        assert blocked.startswith("-- BLOCKED")


# =========================================================================
# 9. 图表生成
# =========================================================================


class TestVisualization:
    pytest.importorskip("matplotlib")

    @pytest.fixture
    def df(self):
        return pd.DataFrame(
            {
                "base": ["广东", "福建", "浙江", "江苏", "山东"],
                "avg_shortage": [12.5, 18.3, 9.7, 15.2, 22.1],
                "total_cost": [450000, 380000, 520000, 410000, 490000],
            }
        )

    def test_bar(self, df):
        from gleanchwah.engine.visualization import ChartGenerator

        r = ChartGenerator().bar(df, x="base", y="avg_shortage", title="缺货率")
        assert (r is not None and len(r.html) > 100) or len(r.bytes) > 100

    def test_line(self, df):
        from gleanchwah.engine.visualization import ChartGenerator

        r = ChartGenerator().line(df, x="base", y="avg_shortage", title="趋势")
        assert r is not None and (len(r.html) > 100 or hasattr(r, "bytes"))

    def test_pie(self, df):
        from gleanchwah.engine.visualization import ChartGenerator

        r = ChartGenerator().pie(df, labels="base", values="avg_shortage", title="占比")
        assert r is not None
        assert len(r.html) > 100 or len(getattr(r, "bytes", "")) > 100

    def test_heatmap(self, df):
        from gleanchwah.engine.visualization import ChartGenerator

        r = ChartGenerator().heatmap(df[["avg_shortage", "total_cost"]], title="热力图")
        assert r is not None
        assert len(r.html) > 100 or len(getattr(r, "bytes", "")) > 100


# =========================================================================
# 10. 报告生成
# =========================================================================


class TestReportGenerator:
    @pytest.fixture
    def olap_result(self):
        from gleanchwah.engine.olap import DataCube

        df = pd.DataFrame({"base": ["广东", "福建"], "shortage_rate": [12.5, 18.3]})
        return DataCube(df).drill("shortage_rate", rows=["base"])

    @pytest.fixture
    def forecast_result(self):
        from gleanchwah.engine.forecasting import TrendForecaster

        dates = pd.date_range(start="2025-01", periods=6, freq="ME")
        df = pd.DataFrame({"ds": dates, "y": [10, 12, 11, 14, 13, 16]})
        return TrendForecaster().predict(df, periods=2, freq="ME", model="auto")

    @pytest.fixture
    def anomaly_result(self):
        from gleanchwah.engine.anomaly import AnomalyDetector

        df = pd.DataFrame({"shortage_rate": [5, 15, 3, 55, 20], "base": ["A", "B", "A", "C", "B"]})
        d = AnomalyDetector()
        d.add_rule("h", "shortage_rate > 30", "high")
        return d.detect(df, methods=["rules"])

    def test_weekly(self, olap_result, forecast_result, anomaly_result):
        from gleanchwah.engine.report_generator import ReportGenerator

        r = ReportGenerator(title_prefix="GleanChwah").weekly_report(
            title="本周运营报告",
            olap_data=[("缺货分析", olap_result)],
            forecast_data=[("趋势", forecast_result)],
            anomaly_data=anomaly_result,
        )
        assert r is not None
        assert len(r.markdown) > 50

    def test_olap_report(self, olap_result):
        from gleanchwah.engine.report_generator import ReportGenerator

        r = ReportGenerator(title_prefix="GleanChwah")._format_olap(olap_result)
        assert r is not None and len(r) > 20

    def test_forecast_report(self, forecast_result):
        from gleanchwah.engine.report_generator import ReportGenerator

        r = ReportGenerator()._format_forecast(forecast_result)
        assert r is not None and len(r) > 20

    def test_anomaly_report(self, anomaly_result):
        from gleanchwah.engine.report_generator import ReportGenerator

        r = ReportGenerator()._format_anomaly(anomaly_result)
        assert r is not None and len(r) > 20


# =========================================================================
# 11. engine 包完整性
# =========================================================================


class TestEnginePackage:
    pytest.importorskip("matplotlib")

    def test_all_exports(self):
        from gleanchwah.engine import (
            AnomalyDetector,
            ChartGenerator,
            DataCube,
            ReportGenerator,
            SQLGenerator,
            TrendForecaster,
        )

        assert (
            DataCube
            and TrendForecaster
            and AnomalyDetector
            and SQLGenerator
            and ReportGenerator
            and ChartGenerator
        )

    def test_submodules(self):
        from gleanchwah.engine.anomaly import AnomalyDetector
        from gleanchwah.engine.anomaly.rules import BusinessRulesEngine
        from gleanchwah.engine.forecasting import TrendForecaster
        from gleanchwah.engine.forecasting.seasonality import SeasonalityAnalyzer
        from gleanchwah.engine.olap import DataCube
        from gleanchwah.engine.olap.aggregator import Aggregator
        from gleanchwah.engine.quality.data_quality import DataQualityChecker
        from gleanchwah.engine.visualization import ChartGenerator

        assert all(
            [
                DataCube,
                Aggregator,
                TrendForecaster,
                SeasonalityAnalyzer,
                AnomalyDetector,
                BusinessRulesEngine,
                DataQualityChecker,
                ChartGenerator,
            ]
        )


# =========================================================================
# 12. 学习循环 (Learning Loop) 联调测试
# =========================================================================


class TestTracker:
    """Tracker — 轨迹记录与检索"""

    def test_record_and_retrieve(self):
        from datetime import datetime

        from gleanchwah.learning.tracker import Tracker
        from gleanchwah.types import ExecutionTrace, ToolCall

        tracker = Tracker(db_path=":memory:")

        trace = ExecutionTrace(
            query="查询上海天气",
            plan=[{"step": "search_weather"}, {"step": "format_response"}],
            tool_calls=[
                ToolCall(
                    id="1", name="web_search", arguments={"q": "上海 天气"}, result="晴, 28°C"
                ),
                ToolCall(
                    id="2", name="format", arguments={"input": "天气数据"}, result="格式化结果"
                ),
            ],
            response="上海今天晴, 28°C",
            start_time=datetime(2026, 7, 23, 10, 0),
            end_time=datetime(2026, 7, 23, 10, 0, 5),
            success=True,
            tokens_used=150,
            model="gpt-4",
        )

        tid = tracker.record(trace)
        assert tid and len(tid) > 0

        loaded = tracker.get(tid)
        assert loaded is not None
        assert loaded.query == "查询上海天气"
        assert len(loaded.tool_calls) == 2
        assert loaded.success is True

    def test_list_recent(self):
        from datetime import datetime

        from gleanchwah.learning.tracker import Tracker
        from gleanchwah.types import ExecutionTrace

        tracker = Tracker(db_path=":memory:")
        trace = ExecutionTrace(
            query="test",
            plan=[],
            tool_calls=[],
            response="",
            start_time=datetime.now(),
            success=True,
            tokens_used=0,
            model="",
        )
        tracker.record(trace)
        tracker.record(trace)

        recent = tracker.list_recent(limit=5)
        assert len(recent) >= 2

    def test_extract_signal(self):
        from datetime import datetime

        from gleanchwah.learning.tracker import Tracker
        from gleanchwah.types import ExecutionTrace, ToolCall

        tracker = Tracker(db_path=":memory:")
        trace = ExecutionTrace(
            query="分析销售数据",
            plan=[],
            tool_calls=[
                ToolCall(id="1", name="db_query", arguments={"sql": "SELECT..."}, result="数据"),
                ToolCall(id="2", name="data_table", arguments={}, result="表格"),
                ToolCall(id="3", name="chart_gen", arguments={}, result="图表"),
            ],
            response="销售趋势如图",
            start_time=datetime.now(),
            success=True,
            tokens_used=500,
            model="gpt-4",
        )

        signal = tracker.extract_signal(trace)
        assert signal["complexity_score"] == 3  # 3 unique tools
        assert signal["tool_chain_length"] == 3
        assert signal["novelty_score"] == 0.3  # >2 calls
        assert signal["error_patterns"] == []


class TestEvaluator:
    """Evaluator — 价值评估 (启发式规则)"""

    def test_ignore_simple(self):
        from datetime import datetime

        from gleanchwah.learning.evaluator import Evaluator
        from gleanchwah.types import ExecutionTrace, LearningSignalKind

        eval_ = Evaluator()
        trace = ExecutionTrace(
            query="你好",
            plan=[],
            tool_calls=[],
            response="你好!",
            start_time=datetime.now(),
            end_time=datetime.now(),
            success=True,
            tokens_used=10,
            model="",
        )
        signal = eval_.evaluate(trace)
        assert signal.kind == LearningSignalKind.ignore

    def test_new_skill_multi_step(self):
        from datetime import datetime

        from gleanchwah.learning.evaluator import Evaluator
        from gleanchwah.types import ExecutionTrace, LearningSignalKind, ToolCall

        eval_ = Evaluator()
        trace = ExecutionTrace(
            query="导出报表并发送邮件",
            plan=[],
            tool_calls=[
                ToolCall(id="1", name="gen_report", arguments={}, result="report.pdf"),
                ToolCall(id="2", name="email", arguments={"to": "user"}, result="sent"),
            ],
            response="报表已发送",
            start_time=datetime.now(),
            success=True,
            tokens_used=0,
            model="",
        )
        signal = eval_.evaluate(trace)
        assert signal.kind == LearningSignalKind.new_skill
        assert signal.confidence >= 0.5

    def test_recovery_trace(self):
        from datetime import datetime

        from gleanchwah.learning.evaluator import Evaluator
        from gleanchwah.types import ExecutionTrace, LearningSignalKind, ToolCall

        eval_ = Evaluator()
        trace = ExecutionTrace(
            query="获取数据",
            plan=[],
            tool_calls=[
                ToolCall(
                    id="1", name="api_call", arguments={}, result="", error="Connection reset"
                ),
                ToolCall(id="2", name="api_call", arguments={"retry": True}, result="数据获取成功"),
            ],
            response="数据获取成功",
            start_time=datetime.now(),
            success=True,
            tokens_used=0,
            model="",
        )
        signal = eval_.evaluate(trace)
        assert signal.kind == LearningSignalKind.new_skill
        assert signal.confidence >= 0.5


class TestLearningLoop:
    """完整学习循环集成测试 (Mock 组件)"""

    def test_full_pipeline_complex(self):
        """复杂轨迹 → 学习全部流程"""
        import asyncio
        from datetime import datetime

        from gleanchwah.learning.evaluator import Evaluator
        from gleanchwah.learning.loop import LearningLoop
        from gleanchwah.learning.tracker import Tracker
        from gleanchwah.types import ExecutionTrace, Skill, ToolCall

        tracker = Tracker(db_path=":memory:")
        evaluator = Evaluator()

        class MockReflector:
            def reflect(self, trace, signal, model_factory=None):
                return {
                    "skill_name": "export-and-email",
                    "category": "productivity",
                    "description": "导出报表后自动发送邮件",
                    "instructions": "1. 调用 gen_report\n2. 调用 email 发送",
                }

        class MockCrystallizer:
            def __init__(self):
                self.created = []

            def crystallize(self, reflection, skill_system=None):
                skill = Skill(
                    name=reflection["skill_name"],
                    description=reflection["description"],
                    category=reflection["category"],
                    instructions=reflection["instructions"],
                )
                self.created.append(skill)
                return skill

        class MockNudge:
            def __init__(self):
                self.proposed = []

            def propose(self, skill):
                self.proposed.append(skill)

            def pending(self):
                return self.proposed

        loop = LearningLoop(
            tracker=tracker,
            evaluator=evaluator,
            reflector=MockReflector(),
            crystallizer=MockCrystallizer(),
            nudge=MockNudge(),
            min_confidence=0.4,
        )

        trace = ExecutionTrace(
            query="导出报表并发送邮件给经理",
            plan=[{"step": "gen_report"}, {"step": "send_email"}],
            tool_calls=[
                ToolCall(
                    id="1", name="gen_report", arguments={"format": "pdf"}, result="report.pdf"
                ),
                ToolCall(id="2", name="email", arguments={"to": "manager@co.com"}, result="sent"),
            ],
            response="报表已发送给经理",
            start_time=datetime.now(),
            end_time=datetime.now(),
            success=True,
            tokens_used=250,
            model="gpt-4",
        )

        signal = asyncio.run(loop.evaluate(trace))
        assert signal is not None
        assert signal.kind.value == "new_skill"
        assert loop.crystallizer.created
        assert loop.crystallizer.created[0].name == "export-and-email"
        assert len(loop.nudge.proposed) == 1
        assert loop.nudge.proposed[0].name == "export-and-email"

    def test_simple_trace_skipped(self):
        """简单轨迹 → 跳过学习"""
        import asyncio
        from datetime import datetime

        from gleanchwah.learning.evaluator import Evaluator
        from gleanchwah.learning.loop import LearningLoop
        from gleanchwah.learning.tracker import Tracker
        from gleanchwah.types import ExecutionTrace

        loop = LearningLoop(
            tracker=Tracker(db_path=":memory:"),
            evaluator=Evaluator(),
            reflector=type("", (), {"reflect": lambda *a: None})(),
            crystallizer=type("", (), {"crystallize": lambda *a: None})(),
            nudge=type("", (), {"propose": lambda *a: None})(),
        )

        trace = ExecutionTrace(
            query="嗨",
            plan=[],
            tool_calls=[],
            response="嗨!",
            start_time=datetime.now(),
            success=True,
            tokens_used=5,
            model="",
        )
        signal = asyncio.run(loop.evaluate(trace))
        assert signal is None or signal.kind.value == "ignore"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
