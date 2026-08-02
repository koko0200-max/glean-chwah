"""Insight contract: a Pydantic-validated schema for analytical conclusions (P3.2).

Every finding that leaves the engine is wrapped in an :class:`Insight` so that
downstream consumers (skills, UI, memory) share one validated shape.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class Evidence(BaseModel):
    """A single piece of supporting evidence."""

    source: str  # operator / validator / data name
    description: str
    value: float | None = None
    detail: dict[str, Any] = Field(default_factory=dict)


class Claim(BaseModel):
    """The core assertion, with a confidence and a severity tag."""

    text: str
    confidence: float = Field(ge=0.0, le=1.0)
    severity: str = "info"  # info | low | medium | high | critical

    @field_validator("severity")
    @classmethod
    def _sev(cls, v: str) -> str:
        allowed = {"info", "low", "medium", "high", "critical"}
        return v if v in allowed else "info"


class Recommendation(BaseModel):
    """A concrete next action."""

    action: str
    rationale: str = ""
    priority: int = 3  # 1 (highest) .. 5


class Insight(BaseModel):
    """A fully-formed analytical conclusion."""

    id: str
    title: str
    method: str = ""  # e.g. "anomaly.diagnose"
    claim: Claim
    evidence: list[Evidence] = Field(default_factory=list)
    recommendations: list[Recommendation] = Field(default_factory=list)
    related: list[str] = Field(default_factory=list)  # related insight ids
    meta: dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()

    def to_narrative(self) -> str:
        """Render a concise, human-readable narrative."""
        lines = [f"## {self.title}", "", f"**结论**: {self.claim.text}"]
        sev = self.claim.severity
        lines.append(f"**置信度**: {self.claim.confidence:.0%}  **等级**: {sev}")
        if self.evidence:
            lines.append("")
            lines.append("**证据**:")
            for ev in self.evidence:
                v = f" ({ev.value})" if ev.value is not None else ""
                lines.append(f"- [{ev.source}] {ev.description}{v}")
        if self.recommendations:
            lines.append("")
            lines.append("**建议**:")
            for r in sorted(self.recommendations, key=lambda x: x.priority):
                lines.append(f"{r.priority}. {r.action} — {r.rationale}")
        return "\n".join(lines)
