"""LearningLoop — orchestrator for the inline learning pipeline."""

from __future__ import annotations

import logging
from typing import Any

from gleanchwah.types import ExecutionTrace, LearningSignal

logger = logging.getLogger(__name__)


class LearningLoop:
    """Orchestrates the inline learning pipeline: Tracker → Evaluator → Reflector → Crystallizer → Nudge.

    This is consumed by ``UnifiedAgent.run()`` — each interaction goes through
    evaluation; high-confidence signals are reflected, crystallized into skills,
    and proposed to the user via Nudge.
    """

    def __init__(
        self,
        tracker: Any,
        evaluator: Any,
        reflector: Any,
        crystallizer: Any,
        nudge: Any,
        skill_system: Any = None,
        lifecycle_auditor: Any = None,
        min_confidence: float = 0.6,
        model_factory: Any = None,
    ) -> None:
        self.tracker = tracker
        self.evaluator = evaluator
        self.reflector = reflector
        self.crystallizer = crystallizer
        self.nudge = nudge
        self.skill_system = skill_system
        self.lifecycle_auditor = lifecycle_auditor
        self.min_confidence = min_confidence
        self.model_factory = model_factory
        self._signal_count = 0
        self._max_signals = 10  # per session cap

    async def evaluate(self, trace: ExecutionTrace) -> LearningSignal | None:
        """Full pipeline: record → evaluate → reflect → crystallize → nudge.

        Returns the LearningSignal that was processed, or ``None`` if the
        trace didn't meet the confidence threshold.
        """
        # 1. Record
        trace_id = self.tracker.record(trace)
        trace.trace_id = trace_id

        # 2. Evaluate
        signal = self.evaluator.evaluate(trace, model_factory=self.model_factory)

        if not signal or signal.confidence < self.min_confidence:
            logger.debug(
                "Trace %s below threshold (%.2f < %.2f)",
                trace_id,
                signal.confidence if signal else 0,
                self.min_confidence,
            )
            return None

        if self._signal_count >= self._max_signals:
            logger.info("Max signals per session reached (%d)", self._max_signals)
            return signal

        # 3. Reflect (generate skill instructions)
        reflection = self.reflector.reflect(trace, signal, model_factory=self.model_factory)
        if not reflection:
            return signal

        # 4. Crystallize (create skill)
        skill = self.crystallizer.crystallize(reflection, skill_system=self.skill_system)
        if skill:
            # 5. Nudge (propose to user)
            self.nudge.propose(skill)
            self._signal_count += 1
            logger.info(
                "Learning: new skill '%s' proposed (confidence=%.2f)", skill.name, signal.confidence
            )

            # 5b. §5.3 — auto-trigger the lifecycle audit whenever a skill
            # changes, so stale/archived transitions are surfaced without a
            # separate manual call.
            if self.lifecycle_auditor is not None and self.skill_system is not None:
                try:
                    self.audit_skills(self.skill_system.list(), now=None)
                except Exception as e:  # must never break the learning pipeline
                    logger.warning("Auto lifecycle audit failed: %s", e)

        return signal

    def audit_skills(self, skills: Any, now: Any = None) -> Any:
        """Run the optional lifecycle auditor over the skill registry.

        Returns a ``name -> SkillState`` mapping of recommended transitions,
        or ``None`` when no auditor is configured. Auditing failures are
        logged and never propagated, so the learning loop stays resilient.
        """
        if self.lifecycle_auditor is None:
            logger.debug("No lifecycle auditor configured; skipping skill audit")
            return None
        try:
            report = self.lifecycle_auditor.audit(skills, now)
        except Exception as e:  # auditing must never break the loop
            logger.warning("Skill lifecycle audit failed: %s", e)
            return None
        for name, state in (report or {}).items():
            logger.info("Skill lifecycle: %s recommended -> %s", name, state)
        return report

    def reset_session_count(self) -> None:
        """Reset the per-session signal counter (call on new session)."""
        self._signal_count = 0
