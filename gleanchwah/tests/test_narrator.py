"""Tests for P3.2 narrator: insight contract, assembler, parser."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from gleanchwah.engine.narrator import (
    Claim,
    Evidence,
    Insight,
    Recommendation,
    assemble_from_contribution,
    assemble_from_diagnosis,
    insights_to_report,
    parse_plan,
)
from gleanchwah.engine.validator import ValidationReport, ValidationVerdict


def test_insight_contract_validates():
    ins = Insight(
        id="x1",
        title="测试",
        claim=Claim(text="a", confidence=0.9, severity="high"),
        evidence=[Evidence(source="t", description="d", value=1.0)],
        recommendations=[Recommendation(action="do", priority=1)],
    )
    assert ins.claim.confidence == 0.9
    assert "测试" in ins.to_narrative()


def test_insight_rejects_bad_confidence():
    with pytest.raises(ValidationError):
        Claim(text="a", confidence=1.5)


def test_insight_normalizes_severity():
    ins = Insight(id="x", title="t", claim=Claim(text="a", confidence=0.5, severity="CRIT"))
    assert ins.claim.severity == "info"


def test_assemble_from_diagnosis():
    diag = {
        "findings": {"threshold_rule": [{"index": 10}], "sh_esd": [{"index": 10}]},
        "consensus": [{"index": 10, "score": 1.0}],
        "validation": {"verdict": "pass", "score": 0.9},
    }
    ins = assemble_from_diagnosis(diag, title="诊断")
    assert ins.claim.confidence == 0.9
    assert len(ins.evidence) >= 1


def test_assemble_from_contribution():
    op = {
        "findings": [
            {"dim": "North", "delta": 30, "contribution": 0.6},
            {"dim": "South", "delta": 20, "contribution": 0.4},
        ],
        "metrics": {"total_delta": 50},
    }
    ins = assemble_from_contribution(op)
    assert "North" in ins.evidence[0].description


def test_parse_plan():
    plan = {
        "intent": "分析留存",
        "plan": {"title": "留存分析", "steps": [{"name": "加载", "description": "读取数据"}]},
    }
    out = parse_plan(plan)
    assert out["title"] == "留存分析"
    assert out["sections"][0]["heading"] == "加载"


def test_insights_to_report():
    ins = Insight(id="a", title="T", claim=Claim(text="c", confidence=0.8))
    ValidationReport(name="r", verdict=ValidationVerdict.PASS, score=0.8)
    out = insights_to_report([ins])
    assert "T" in out
