"""Learning-loop quality instrumentation (§5.3).

Makes "is the agent learning well?" *measurable* instead of hand-waved:

- :class:`DriftDetector` — flags when a live metric (e.g. success rate)
  shifts materially from its baseline (z-score beyond a threshold).
- :func:`attribute_metrics` — aggregates quality/cost metrics per skill so
  skill *effect* is attributable, not a black box.
- :class:`OfflineEvaluator` — scores the :class:`Evaluator` against a
  labelled offline set → agreement / accuracy per kind.
- :class:`SkillLifecycleAuditor` — recommends stale/archived transitions for
  automatic skill recycling (P2).
"""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from gleanchwah.learning.evaluator import Evaluator
from gleanchwah.types import (
    ExecutionTrace,
    LearningSignalKind,
    Skill,
    SkillState,
)


class DriftDetector:
    """Detect distribution shift of a recent window vs a baseline window."""

    def __init__(self, baseline: Sequence[float], threshold: float = 3.0) -> None:
        self.threshold = threshold
        self.baseline = list(baseline)
        if baseline:
            self._mean = sum(baseline) / len(baseline)
            self._std = statistics.pstdev(baseline) or 0.0
        else:
            self._mean = 0.0
            self._std = 0.0

    def severity(self, recent: Sequence[float]) -> float:
        """Absolute z-score of the recent window mean vs baseline."""
        if not recent or self._std == 0:
            return 0.0
        recent_mean = sum(recent) / len(recent)
        return abs(recent_mean - self._mean) / self._std

    def check(self, recent: Sequence[float]) -> bool:
        """True when the recent window has drifted beyond the threshold."""
        return self.severity(recent) > self.threshold


@dataclass
class SkillUsageRecord:
    """One recorded interaction and the skills it used."""

    skills: list[str]
    success: bool
    cost: float = 0.0
    tokens: int = 0


@dataclass
class SkillAttribution:
    """Aggregated, attributable quality metrics for a single skill."""

    count: int = 0
    successes: int = 0
    success_rate: float = 0.0
    total_cost: float = 0.0
    total_tokens: int = 0
    avg_cost: float = 0.0
    avg_tokens: float = 0.0


def attribute_metrics(records: Iterable[SkillUsageRecord]) -> dict[str, SkillAttribution]:
    """Aggregate quality/cost metrics per skill across usage records."""
    acc: dict[str, list[SkillUsageRecord]] = {}
    for r in records:
        for s in r.skills:
            acc.setdefault(s, []).append(r)

    out: dict[str, SkillAttribution] = {}
    for s, recs in acc.items():
        n = len(recs)
        succ = sum(1 for r in recs if r.success)
        cost = sum(r.cost for r in recs)
        toks = sum(r.tokens for r in recs)
        out[s] = SkillAttribution(
            count=n,
            successes=succ,
            success_rate=succ / n if n else 0.0,
            total_cost=cost,
            total_tokens=toks,
            avg_cost=cost / n if n else 0.0,
            avg_tokens=toks / n if n else 0.0,
        )
    return out


@dataclass
class LabelledTrace:
    """A trace together with its ground-truth learning-signal kind."""

    trace: ExecutionTrace
    expected_kind: LearningSignalKind


@dataclass
class OfflineReport:
    """Aggregate score of the Evaluator against a labelled offline set."""

    num: int = 0
    correct: int = 0
    accuracy: float = 0.0
    per_kind: dict[str, dict] = field(default_factory=dict)


class OfflineEvaluator:
    """Score the :class:`Evaluator` against a labelled offline set."""

    def __init__(self, evaluator: Evaluator | None = None) -> None:
        self.evaluator = evaluator or Evaluator()

    def run(
        self,
        labelled: Sequence[LabelledTrace],
        model_factory=None,
    ) -> OfflineReport:
        report = OfflineReport(num=len(labelled))
        if not labelled:
            return report
        per_kind: dict[str, dict] = {}
        correct = 0
        for item in labelled:
            signal = self.evaluator.evaluate(item.trace, model_factory=model_factory)
            ok = signal.kind == item.expected_kind
            correct += 1 if ok else 0
            key = item.expected_kind.value
            d = per_kind.setdefault(key, {"total": 0, "correct": 0})
            d["total"] += 1
            d["correct"] += 1 if ok else 0
        report.correct = correct
        report.accuracy = correct / len(labelled)
        for d in per_kind.values():
            d["accuracy"] = d["correct"] / d["total"] if d["total"] else 0.0
        report.per_kind = per_kind
        return report


class SkillLifecycleAuditor:
    """Recommend stale/archived transitions for skill auto-recycling (P2)."""

    def __init__(self, stale_days: int = 30, archive_days: int = 90) -> None:
        self.stale_days = stale_days
        self.archive_days = archive_days

    def audit(
        self,
        skills: Iterable[Skill],
        now: datetime | None = None,
    ) -> dict[str, SkillState]:
        now = now or datetime.now()
        out: dict[str, SkillState] = {}
        for s in skills:
            if s.state == SkillState.archived:
                out[s.name] = SkillState.archived
                continue
            if s.pinned or s.last_used_at is None:
                out[s.name] = s.state
                continue
            age = (now - s.last_used_at).days
            if age >= self.archive_days:
                out[s.name] = SkillState.archived
            elif age >= self.stale_days:
                out[s.name] = SkillState.stale
            else:
                out[s.name] = s.state
        return out
