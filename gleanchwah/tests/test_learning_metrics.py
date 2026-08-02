"""Regression tests for learning-loop quality instrumentation (§5.3)."""

from datetime import datetime, timedelta

from gleanchwah.learning.evaluator import Evaluator
from gleanchwah.learning.metrics import (
    DriftDetector,
    LabelledTrace,
    OfflineEvaluator,
    SkillLifecycleAuditor,
    SkillUsageRecord,
    attribute_metrics,
)
from gleanchwah.types import (
    ExecutionTrace,
    LearningSignalKind,
    Skill,
    SkillSource,
    SkillState,
    ToolCall,
)


def _trace(n_tools: int, success: bool = True, with_error: bool = False) -> ExecutionTrace:
    tcs = [ToolCall(id=str(i), name=f"tool{i}", arguments={}) for i in range(n_tools)]
    if with_error:
        tcs[0] = ToolCall(id="0", name="tool0", arguments={}, error="boom")
    return ExecutionTrace(
        query="q",
        plan=[],
        tool_calls=tcs,
        success=success,
        error=("e" if with_error else None),
    )


def test_drift_detector_fires_on_shift():
    d = DriftDetector([0.9, 0.92, 0.88, 0.91, 0.90], threshold=2.0)
    assert d.check([0.5, 0.55, 0.52]) is True
    assert d.check([0.9, 0.91, 0.89]) is False
    assert d.severity([0.5, 0.55, 0.52]) > 2.0


def test_drift_detector_no_baseline_is_safe():
    d = DriftDetector([])
    assert d.check([0.1, 0.2]) is False


def test_attribute_metrics_per_skill():
    recs = [
        SkillUsageRecord(skills=["a", "b"], success=True, cost=1.0, tokens=10),
        SkillUsageRecord(skills=["a"], success=False, cost=2.0, tokens=20),
    ]
    out = attribute_metrics(recs)
    assert out["a"].count == 2
    assert out["a"].success_rate == 0.5
    assert out["a"].total_cost == 3.0
    assert out["b"].count == 1
    assert out["b"].success_rate == 1.0
    assert out["b"].total_tokens == 10


def test_offline_evaluator_accuracy():
    ev = OfflineEvaluator(Evaluator())
    labelled = [
        LabelledTrace(_trace(2, success=True), LearningSignalKind.new_skill),
        LabelledTrace(_trace(1, success=True), LearningSignalKind.ignore),
    ]
    report = ev.run(labelled)
    assert report.num == 2
    assert report.correct == 2
    assert report.accuracy == 1.0


def test_offline_evaluator_empty():
    report = OfflineEvaluator(Evaluator()).run([])
    assert report.num == 0
    assert report.accuracy == 0.0


def test_lifecycle_auditor_transitions():
    now = datetime(2026, 1, 1)
    skills = [
        Skill(
            name="fresh",
            description="d",
            source=SkillSource.builtin,
            last_used_at=now - timedelta(days=5),
        ),
        Skill(
            name="stale",
            description="d",
            source=SkillSource.builtin,
            last_used_at=now - timedelta(days=40),
        ),
        Skill(
            name="old",
            description="d",
            source=SkillSource.builtin,
            last_used_at=now - timedelta(days=120),
        ),
        Skill(
            name="pinned",
            description="d",
            source=SkillSource.builtin,
            last_used_at=now - timedelta(days=200),
            pinned=True,
        ),
    ]
    res = SkillLifecycleAuditor(stale_days=30, archive_days=90).audit(skills, now=now)
    assert res["fresh"] == SkillState.active
    assert res["stale"] == SkillState.stale
    assert res["old"] == SkillState.archived
    assert res["pinned"] == SkillState.active  # pinned skills are protected
