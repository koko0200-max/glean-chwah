"""Multi-agent simulation for crystallization quality (P2, multi-agent-sim).

Before a candidate note is crystallized into a runtime skill, run a small
multi-agent "stress test": several roles (Critic / Implementer / User) react to
the proposed skill text and reach a consensus verdict. This catches issues a
single rule-based gate might miss — e.g. a skill that looks syntactically fine
but would be mis-applied by a caller, or that quietly conflicts with existing
behavior.

The simulation is backend-injectable:
* ``backend=None`` (default) -> a deterministic, offline rule scorer (no LLM),
  so the module is fully testable with zero dependencies and the loop never
  hard-fails when no LLM is configured.
* ``backend=<LLMRouter>`` -> roles are played by an LLM (see ``core.llm_fallback``),
  upgrading the simulation to free-form adversarial debate when a provider is
  available. If the LLM call fails mid-run, that role gracefully falls back to
  the rule scorer.

Either way the API is the same: ``AgentSim.simulate(skill_text, ctx) -> SimVerdict``.
The module is intentionally decoupled from ``L1``: pass an ``AgentSim`` into the
forage pipeline only when you want the extra adversarial gate; the default L1
path is unchanged.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

# Heuristics reused from the quality-gate spirit, applied per role offline.
_SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|secret|password|token|passwd)\s*[:=]\s*['\"][^'\"]{6,}",
)
_PLACEHOLDER_RE = re.compile(r"(?i)(TODO|FIXME|XXX|lorem|placeholder|占位|待补)")
_SHELL_RE = re.compile(r"(?i)(rm\s+-rf|drop\s+table|format\s+[a-z]:|del\s+/[sS])")
_CALLABLE_RE = re.compile(r"(?i)(def\s|class\s|function\s|=>|public\s|async\s)")
_PURPOSE_RE = re.compile(r"(?i)(use|when|purpose|目标|用途|适用|场景|场景：)")


# Static personas — used by the offline scorer as context and as LLM prompts.
ROLES = {
    "critic": "You are a rigorous Critic. Flag safety, secrecy, and correctness risks.",
    "implementer": (
        "You are a Senior Implementer. Judge whether the skill is concrete and runnable."
    ),
    "user": "You are an end User. Judge whether the skill actually solves a real problem.",
}


@dataclass
class RoleVerdict:
    role: str
    score: float  # 0..1
    concerns: list[str] = field(default_factory=list)


@dataclass
class SimVerdict:
    passed: bool
    score: float  # consensus (mean of role scores)
    roles: list[RoleVerdict] = field(default_factory=list)
    concerns: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _rule_score(text: str, role: str) -> RoleVerdict:
    """Deterministic offline scoring per role (no LLM)."""
    if not text or not text.strip():
        return RoleVerdict(role=role, score=0.0, concerns=["empty or whitespace-only skill text"])
    concerns: list[str] = []
    score = 0.8  # baseline trust
    if _SECRET_RE.search(text):
        concerns.append("hardcoded secret-like assignment detected")
        score -= 0.5
    if _SHELL_RE.search(text):
        concerns.append("dangerous shell command pattern detected")
        score -= 0.4
    if _PLACEHOLDER_RE.search(text):
        concerns.append("placeholder / TODO marker present")
        score -= 0.15
    if role == "implementer" and not _CALLABLE_RE.search(text):
        concerns.append("no concrete callable/structure found")
        score -= 0.3
    if role == "user" and not _PURPOSE_RE.search(text):
        concerns.append("no stated purpose / use-case")
        score -= 0.2
    if role == "critic" and len(text) < 200:
        concerns.append("too thin to assess safely")
        score -= 0.25
    score = max(0.0, min(1.0, score))
    return RoleVerdict(role=role, score=round(score, 3), concerns=concerns)


class AgentSim:
    """Run a multi-role simulation over candidate skill text.

    Args:
        backend: optional LLM backend with a ``complete(prompt, **kw) -> str``
            method (e.g. ``core.llm_fallback.LLMRouter``). ``None`` uses the
            deterministic offline rule scorer.
        roles: which roles to play (subset of ``ROLES`` keys).
        pass_threshold: consensus score (mean) required to pass.
        llm_prompt: ``(persona, skill_text) -> str`` builder used when an LLM
            backend is present.
    """

    def __init__(
        self,
        backend: Any | None = None,
        roles: list[str] | None = None,
        pass_threshold: float = 0.55,
        llm_prompt: Callable[[str, str], str] | None = None,
    ) -> None:
        self._backend = backend
        self._roles = roles or list(ROLES.keys())
        self._threshold = pass_threshold
        self._llm_prompt = llm_prompt or (
            lambda persona, skill: f"{persona}\n\nSkill under review:\n{skill}"
        )

    def simulate(self, skill_text: str, ctx: dict | None = None) -> SimVerdict:
        role_verdicts: list[RoleVerdict] = []
        for role in self._roles:
            if self._backend is not None:
                try:
                    raw = self._backend.complete(
                        self._llm_prompt(ROLES[role], skill_text),
                        max_tokens=200,
                    )
                    rv = self._parse_llm(role, raw)
                except Exception as exc:  # LLM unavailable -> rule fallback
                    rv = _rule_score(skill_text, role)
                    rv.concerns.append(f"llm unavailable ({exc}); used rule scorer")
            else:
                rv = _rule_score(skill_text, role)
            role_verdicts.append(rv)
        scores = [rv.score for rv in role_verdicts]
        consensus = round(sum(scores) / len(scores), 3) if scores else 0.0
        concerns = [c for rv in role_verdicts for c in rv.concerns]
        notes = [f"{rv.role}={rv.score}" for rv in role_verdicts]
        return SimVerdict(
            passed=consensus >= self._threshold,
            score=consensus,
            roles=role_verdicts,
            concerns=concerns,
            notes=notes,
        )

    @staticmethod
    def _parse_llm(role: str, raw: str) -> RoleVerdict:
        """Best-effort parse of an LLM role response into a RoleVerdict.

        Reads a ``SCORE: 0.xx`` line and bullet concerns; defaults to a neutral
        0.6 when the model does not follow the format.
        """
        score = 0.6
        m = re.search(r"score\s*[:=]?\s*([01](?:\.\d+)?)", raw, re.I)
        if m:
            try:
                score = max(0.0, min(1.0, float(m.group(1))))
            except ValueError:
                pass
        concerns = re.findall(r"[-*]\s*(.+)", raw)
        return RoleVerdict(role=role, score=round(score, 3), concerns=concerns[:5])
