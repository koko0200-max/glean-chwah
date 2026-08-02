"""Validation layer base types (P2.2).

Every validator returns a :class:`ValidationReport` carrying a
:class:`ValidationVerdict`, a 0..1 confidence ``score``, and machine-readable
``detail``.  The navigator and the agent skills consume these reports to decide
whether a finding is trustworthy enough to escalate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ValidationVerdict(StrEnum):
    PASS = "pass"  # finding is trustworthy
    REVIEW = "review"  # plausible but needs a human / second pass
    REJECT = "reject"  # not reproducible / contradicted


@dataclass
class ValidationReport:
    name: str
    verdict: ValidationVerdict
    score: float  # 0..1 confidence in the finding
    detail: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "verdict": self.verdict.value,
            "score": round(self.score, 4),
            "detail": self.detail,
            "notes": self.notes,
        }

    @property
    def ok(self) -> bool:
        return self.verdict != ValidationVerdict.REJECT


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))
