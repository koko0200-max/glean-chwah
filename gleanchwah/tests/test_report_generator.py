"""测试 gleanchwah.engine.report_generator — 报告生成器。"""

from __future__ import annotations

from unittest.mock import MagicMock

import pandas as pd
import pytest

from gleanchwah.engine.report_generator import (
    GeneratedReport,
    ReportGenerator,
    ReportSection,
)


@pytest.fixture
def generator():
    """创建 ReportGenerator 实例。"""
    return ReportGenerator(company_name="测试公司")


@pytest.fixture
def sample_olap_result():
    """创建示例 OLAP 结果。"""
    mock = MagicMock()
    mock.measure = "销量"
    mock.dimensions = ["地区", "月份"]
    mock.summary = {
        "aggregation": "sum",
        "comparison": {
            "baseline": "100",
            "target": "120",
            "direction": "up",
            "delta": 20,
            "pct_change": 20.0,
        },
    }
    mock.rows = 50
    mock.columns = 4
    mock.data = pd.DataFrame(
        {
            "地区": ["华东", "华南", "华北"],
            "销量": [1000, 800, 600],
            "环比": [0.1, -0.05, 0.2],
            "占比": ["35%", "28%", "21%"],
        }
    )
    return mock


@pytest.fixture
def sample_forecast_result():
    """创建示例预测结果。"""
    mock = MagicMock()
    mock.model_used = "Prophet"
    mock.periods = 12
    mock.confidence = 0.95
    mock.predictions = [
        {"ds": "2024-01-01", "yhat": 100, "yhat_lower": 90, "yhat_upper": 110},
        {"ds": "2024-02-01", "yhat": 105, "yhat_lower": 95, "yhat_upper": 115},
    ]
    return mock


@pytest.fixture
def sample_anomaly_report():
    """创建示例异常报告。"""
    mock = MagicMock()
    mock.anomalies = [
        MagicMock(
            severity="high",
            metric="销量",
            value=100.0,
            expected=50.0,
            deviation=50.0,
            dimension="华东/1月",
        ),
        MagicMock(
            severity="critical",
            metric="退货率",
            value=25.0,
            expected=5.0,
            deviation=20.0,
            dimension="华南/1月",
        ),
    ]
    mock.critical_count = 1
    return mock


# ── 初始化 ────────────────────────────────────────────────────────────────


def test_create_generator():
    """测试创建 ReportGenerator。"""
    gen = ReportGenerator(company_name="Acme")
    assert gen._company == "Acme"


def test_create_generator_defaults():
    """测试默认参数。"""
    gen = ReportGenerator()
    assert gen._company == ""


# ── OLAP 报告 ──────────────────────────────────────────────────────────────


def test_from_olap(generator, sample_olap_result):
    """测试从 OLAP 结果生成报告。"""
    report = generator.from_olap("OLAP 分析", [("销售分析", sample_olap_result)])
    assert isinstance(report, GeneratedReport)
    assert report.title == "OLAP 分析"
    assert len(report.sections) == 1
    assert "销量" in report.markdown


def test_from_olap_multiple_sections(generator, sample_olap_result):
    """测试多组 OLAP 结果生成报告。"""
    mock2 = MagicMock()
    mock2.measure = "利润"
    mock2.dimensions = ["渠道"]
    mock2.summary = {"aggregation": "avg"}
    mock2.rows = 10
    mock2.columns = 2
    mock2.data = pd.DataFrame({"渠道": ["线上"], "利润": [500]})

    report = generator.from_olap(
        "综合分析",
        [("销售", sample_olap_result), ("利润", mock2)],
    )
    assert len(report.sections) == 2


# ── 预测报告 ──────────────────────────────────────────────────────────────


def test_from_forecast(generator, sample_forecast_result):
    """测试从预测结果生成报告。"""
    report = generator.from_forecast("预测报告", [("需求预测", sample_forecast_result)])
    assert isinstance(report, GeneratedReport)
    assert "Prophet" in report.markdown
    assert "95%" in report.markdown


# ── 异常报告 ───────────────────────────────────────────────────────────────


def test_from_anomaly(generator, sample_anomaly_report):
    """测试从异常检测生成报告。"""
    report = generator.from_anomaly("异常检测", sample_anomaly_report)
    assert isinstance(report, GeneratedReport)
    # 有 critical 异常时应添加告警段落
    has_warning = any("严重告警" in s.title for s in report.sections)
    assert has_warning


def test_from_anomaly_no_critical(generator):
    """测试无 critical 异常时不添加告警段落。"""
    mock = MagicMock()
    mock.anomalies = [
        MagicMock(
            severity="low",
            metric="测试",
            value=10,
            expected=9,
            deviation=1,
            dimension="all",
        ),
    ]
    mock.critical_count = 0

    report = generator.from_anomaly("检测", mock)
    # 无严重告警段落
    has_warning = any("严重告警" in s.title for s in report.sections)
    assert not has_warning


def test_from_anomaly_empty(generator):
    """测试无异常时显示正常消息。"""
    mock = MagicMock()
    mock.anomalies = []
    mock.critical_count = 0

    report = generator.from_anomaly("检测", mock)
    assert "未发现异常" in report.markdown


# ── 周报 ──────────────────────────────────────────────────────────────────


def test_weekly_report(
    generator, sample_olap_result, sample_forecast_result, sample_anomaly_report
):
    """测试生成完整周报。"""
    report = generator.weekly_report(
        "产销周报",
        olap_data=[("销售", sample_olap_result)],
        forecast_data=[("预测", sample_forecast_result)],
        anomaly_data=sample_anomaly_report,
    )
    assert isinstance(report, GeneratedReport)
    assert "概览" in report.markdown
    assert "趋势预测" in report.markdown
    assert "异常检测" in report.markdown


def test_weekly_report_minimal(generator):
    """测试最小参数的周报。"""
    report = generator.weekly_report("最小报告")
    assert "概览" in report.markdown
    assert len(report.sections) == 1


# ── ReportSection ──────────────────────────────────────────────────────────


def test_report_section():
    """测试 ReportSection 数据类。"""
    section = ReportSection(title="测试", content="内容", level=3)
    assert section.title == "测试"
    assert section.content == "内容"
    assert section.level == 3
    assert section.chart_html == ""


# ── GeneratedReport ────────────────────────────────────────────────────────


def test_generated_report():
    """测试 GeneratedReport 数据类。"""
    section = ReportSection(title="S1", content="C1")
    report = GeneratedReport(
        title="测试报告",
        sections=[section],
        markdown="# 测试报告\n\n## S1\n\nC1",
        created_at="2024-01-01T00:00:00",
    )
    assert report.title == "测试报告"
    assert len(report.sections) == 1
    assert "C1" in report.markdown
    assert report.created_at == "2024-01-01T00:00:00"
