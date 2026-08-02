"""Tests for wiring SkillLifecycleAuditor into the learning loop (§5.3)."""

from __future__ import annotations

from gleanchwah.learning.loop import LearningLoop


class FakeAuditor:
    """Minimal stand-in for SkillLifecycleAuditor.audit(skills, now)."""

    def __init__(self, ret: dict | None = None, raise_err: bool = False) -> None:
        self.calls: list[tuple] = []
        self.ret = ret if ret is not None else {}
        self.raise_err = raise_err

    def audit(self, skills, now=None):
        self.calls.append((skills, now))
        if self.raise_err:
            raise RuntimeError("auditor boom")
        return self.ret


def _loop(auditor=None) -> LearningLoop:
    # Constructor only stores collaborators; we never call the pipeline here.
    return LearningLoop(
        tracker=object(),
        evaluator=object(),
        reflector=object(),
        crystallizer=object(),
        nudge=object(),
        lifecycle_auditor=auditor,
    )


def test_loop_runs_configured_auditor_and_returns_report():
    auditor = FakeAuditor(ret={"sk1": "stale"})
    loop = _loop(auditor)
    out = loop.audit_skills(["sk1"], now=None)
    assert out == {"sk1": "stale"}
    assert auditor.calls == [(["sk1"], None)]


def test_loop_without_auditor_returns_none():
    loop = _loop()
    assert loop.audit_skills(["sk1"]) is None


def test_loop_isolates_auditor_failure():
    auditor = FakeAuditor(raise_err=True)
    loop = _loop(auditor)
    # Must not raise — auditing failures are logged, never propagated.
    assert loop.audit_skills(["sk1"]) is None
    assert auditor.calls == [(["sk1"], None)]


class _FakeSignal:
    confidence = 0.9

    def __init__(self, name: str = "skill-x") -> None:
        self.name = name


class _FakeSkill:
    def __init__(self, name: str) -> None:
        self.name = name


class _StubTracker:
    def record(self, trace):
        return "trace-1"


class _StubEvaluator:
    def evaluate(self, trace, model_factory=None):
        return _FakeSignal()


class _StubReflector:
    def reflect(self, trace, signal, model_factory=None):
        return {"instruction": "do the thing"}


class _StubCrystallizer:
    def crystallize(self, reflection, skill_system=None):
        return _FakeSkill("skill-x")


class _StubNudge:
    def __init__(self):
        self.proposals = []

    def propose(self, skill) -> None:
        self.proposals.append(skill)


class _StubSkillSystem:
    def list(self, category=None, source=None):
        return [_FakeSkill("skill-x")]


def test_evaluate_auto_triggers_lifecycle_audit():
    """§5.3 — a successful crystallize must auto-run the lifecycle auditor.

    The loop's ``evaluate`` is a coroutine; this env has no pytest-asyncio
    plugin, so we drive it with ``asyncio.run`` rather than marking the test
    async (keeps the suite runnable everywhere).
    """
    import asyncio

    from gleanchwah.types import ExecutionTrace

    auditor = FakeAuditor(ret={"skill-x": "active"})
    loop = LearningLoop(
        tracker=_StubTracker(),
        evaluator=_StubEvaluator(),
        reflector=_StubReflector(),
        crystallizer=_StubCrystallizer(),
        nudge=_StubNudge(),
        skill_system=_StubSkillSystem(),
        lifecycle_auditor=auditor,
    )

    result = asyncio.run(loop.evaluate(ExecutionTrace(query="demo", plan=[])))
    assert result is not None
    # The auto-trigger calls the configured auditor with the live skill list.
    assert len(auditor.calls) == 1
    skills_arg, now_arg = auditor.calls[0]
    assert any(getattr(s, "name", None) == "skill-x" for s in skills_arg)
    assert now_arg is None
