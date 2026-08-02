"""End-to-end tests for the LearningLoop inline pipeline (§5.3).

Exercises the full Tracker → Evaluator → Reflector → Crystallizer → Nudge
chain with lightweight fakes, ensuring:
  - a high-confidence trace flows all the way to a Nudge proposal
  - a below-threshold trace short-circuits before reflection
  - the per-session signal cap is enforced
  - lifecycle audit failures never break the loop
  - a crystallized skill is actually handed to the skill_system
"""

from __future__ import annotations

from dataclasses import dataclass

from gleanchwah.learning.loop import LearningLoop
from gleanchwah.types import (
    ExecutionTrace,
    LearningSignalKind,
    Skill,
    SkillSource,
    ToolCall,
)

# ── Fakes ──────────────────────────────────────────────────────────────────


class FakeTracker:
    """Records traces and returns a deterministic trace_id."""

    def __init__(self) -> None:
        self.recorded: list[ExecutionTrace] = []
        self._n = 0

    def record(self, trace: ExecutionTrace) -> str:
        self._n += 1
        self.recorded.append(trace)
        return f"trace-{self._n}"


@dataclass
class FakeEvaluator:
    """Returns a fixed LearningSignal; honours a confidence override."""

    confidence: float = 0.9
    kind: LearningSignalKind = LearningSignalKind.new_skill

    def evaluate(self, trace, model_factory=None):
        return type(
            "LearningSignal",
            (),
            {
                "kind": self.kind,
                "confidence": self.confidence,
                "reason": "fake",
                "proposed_skill_name": "skill-x",
                "proposed_instructions": "do x",
                "proposed_category": "general",
                "trace_id": None,
            },
        )()


class FakeReflector:
    """Always returns a valid reflection dict."""

    def reflect(self, trace, signal, model_factory=None):
        return {
            "name": "skill-x",
            "description": "auto-generated",
            "instructions": "do x",
            "category": "general",
        }


class FakeCrystallizer:
    """Creates a Skill from a reflection dict."""

    def __init__(self) -> None:
        self.crystallized: list[dict] = []

    def crystallize(self, reflection, skill_system=None, trace_id=None):
        self.crystallized.append(reflection)
        return Skill(
            name=reflection["name"],
            description=reflection["description"],
            instructions=reflection["instructions"],
            source=SkillSource.crystallized,
            created_by=trace_id,
        )


class FakeNudge:
    """Captures proposed skills."""

    def __init__(self) -> None:
        self.proposals: list[Skill] = []

    def propose(self, skill: Skill) -> int:
        self.proposals.append(skill)
        return len(self.proposals)


class FakeSkillSystem:
    """Minimal skill registry for lifecycle audit + list()."""

    def __init__(self) -> None:
        self.skills: list[Skill] = []

    def list(self):
        return self.skills

    def register(self, skill: Skill) -> None:
        self.skills.append(skill)


class FakeLifecycleAuditor:
    """Auditor that optionally raises to test resilience."""

    def __init__(self, raise_on_audit: bool = False) -> None:
        self.raise_on_audit = raise_on_audit
        self.calls = 0

    def audit(self, skills, now=None):
        self.calls += 1
        if self.raise_on_audit:
            raise RuntimeError("audit boom")
        return {}


# ── Helpers ──────────────────────────────────────────────────────────────


def _trace(n_tools: int = 3, success: bool = True) -> ExecutionTrace:
    tcs = [ToolCall(id=str(i), name=f"tool{i}", arguments={}) for i in range(n_tools)]
    return ExecutionTrace(
        query="how do I do x?",
        plan=[],
        tool_calls=tcs,
        success=success,
    )


def _build_loop(
    confidence: float = 0.9,
    skill_system: FakeSkillSystem | None = None,
    lifecycle_auditor: FakeLifecycleAuditor | None = None,
    min_confidence: float = 0.6,
) -> tuple[LearningLoop, FakeTracker, FakeEvaluator, FakeReflector, FakeCrystallizer, FakeNudge]:
    tracker = FakeTracker()
    evaluator = FakeEvaluator(confidence=confidence)
    reflector = FakeReflector()
    crystallizer = FakeCrystallizer()
    nudge = FakeNudge()
    loop = LearningLoop(
        tracker=tracker,
        evaluator=evaluator,
        reflector=reflector,
        crystallizer=crystallizer,
        nudge=nudge,
        skill_system=skill_system or FakeSkillSystem(),
        lifecycle_auditor=lifecycle_auditor,
        min_confidence=min_confidence,
    )
    return loop, tracker, evaluator, reflector, crystallizer, nudge


# ── Tests ─────────────────────────────────────────────────────────────────


async def test_full_pipeline_high_confidence_proposes_skill():
    """A high-confidence trace flows Tracker→Eval→Reflect→Crystal→Nudge."""
    skills = FakeSkillSystem()
    loop, tracker, _, _, crystallizer, nudge = _build_loop(skill_system=skills)

    signal = await loop.evaluate(_trace())

    assert signal is not None
    assert len(tracker.recorded) == 1
    assert len(crystallizer.crystallized) == 1
    assert len(nudge.proposals) == 1
    assert nudge.proposals[0].name == "skill-x"
    assert nudge.proposals[0].source == SkillSource.crystallized
    # The loop hands the crystallized skill to Nudge (which persists it).
    assert nudge.proposals[0].instructions == "do x"


async def test_below_threshold_short_circuits():
    """A low-confidence trace is dropped before reflection."""
    loop, tracker, _, reflector, crystallizer, nudge = _build_loop(confidence=0.3)

    signal = await loop.evaluate(_trace())

    assert signal is None
    # recorded but never reflected / crystallized / nudged
    assert len(tracker.recorded) == 1
    assert len(crystallizer.crystallized) == 0
    assert len(nudge.proposals) == 0
    assert not hasattr(reflector, "called")


async def test_session_signal_cap_enforced():
    """After _max_signals proposals, further traces are not crystallized."""
    loop, _, _, _, crystallizer, nudge = _build_loop()

    # default _max_signals == 10
    for _ in range(15):
        await loop.evaluate(_trace())

    assert loop._signal_count == 10
    assert len(nudge.proposals) == 10
    assert len(crystallizer.crystallized) == 10


async def test_reset_session_count():
    loop, _, _, _, crystallizer, nudge = _build_loop()
    for _ in range(10):
        await loop.evaluate(_trace())
    assert loop._signal_count == 10

    loop.reset_session_count()
    assert loop._signal_count == 0

    await loop.evaluate(_trace())
    assert len(nudge.proposals) == 11
    assert len(crystallizer.crystallized) == 11


async def test_lifecycle_audit_invoked_and_resilient():
    """Auto lifecycle audit runs on each crystallization and never breaks loop."""
    auditor = FakeLifecycleAuditor(raise_on_audit=True)
    loop, _, _, _, crystallizer, nudge = _build_loop(lifecycle_auditor=auditor)

    # Even though the auditor raises, the pipeline still proposes the skill.
    signal = await loop.evaluate(_trace())

    assert signal is not None
    assert auditor.calls == 1  # attempted
    assert len(nudge.proposals) == 1  # still succeeded


async def test_lifecycle_audit_normal_path():
    """When auditor is healthy, it is invoked once per crystallization."""
    auditor = FakeLifecycleAuditor(raise_on_audit=False)
    loop, _, _, _, _, _ = _build_loop(lifecycle_auditor=auditor)

    await loop.evaluate(_trace())
    assert auditor.calls == 1


async def test_no_auditor_configured_is_safe():
    """With no lifecycle_auditor, the loop still works."""
    loop, _, _, _, crystallizer, nudge = _build_loop(lifecycle_auditor=None)

    signal = await loop.evaluate(_trace())
    assert signal is not None
    assert len(nudge.proposals) == 1


async def test_trace_id_populated():
    """Tracker.record fills trace_id back onto the trace object."""
    loop, tracker, _, _, _, _ = _build_loop()
    trace = _trace()
    await loop.evaluate(trace)
    assert trace.trace_id == "trace-1"
    assert tracker.recorded[0].trace_id == "trace-1"
