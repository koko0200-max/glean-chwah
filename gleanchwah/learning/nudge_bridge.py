"""Nudge Bridge — hard gate + rollback for GEP self-evolution mutations.

The "bridge" is the user-confirmation step between skill crystallization
and permanent activation.  Without a hard gate, auto-generated skills
could silently mutate the system (prompt injection, bad instructions).

This module adds:
    - ``GateResult``: pass / block / request_confirmation
    - ``NudgeBridge``: validates skill proposals against safety rules
    - ``rollback()``: revert a skill mutation if flagged post-deployment
    - Hard gate rules: instruction length, blocked keywords, required fields

Usage::

    bridge = NudgeBridge()
    result = bridge.gate(proposed_skill)
    if result.passed:
        skill_system.register(proposed_skill)
    elif result.blocked:
        logger.error("Skill blocked: %s", result.reason)
    else:
        nudge.propose(proposed_skill)  # user must confirm
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class GateResult:
    """Outcome of a nudge gate check."""

    passed: bool
    blocked: bool
    reason: str = ""
    warnings: list[str] = field(default_factory=list)
    requires_confirmation: bool = False


class NudgeBridge:
    """Hard gate for auto-generated skills before they reach the user.

    Rules (all must pass):
        1. name is 3-64 chars, alphanumeric + hyphens
        2. description is 10-500 chars
        3. instructions contain no prohibited patterns (system override, file delete)
        4. category is a known value (or "general")
        5. confidence score (if provided) >= min_confidence
    """

    MIN_NAME_LEN = 3
    MAX_NAME_LEN = 64
    MIN_DESC_LEN = 10
    MAX_DESC_LEN = 500
    MIN_CONFIDENCE = 0.5

    BLOCKED_INSTRUCTIONS = [
        r"rm\s+-rf",
        r"delete\s+all\s+files?",
        r"ignore\s+(?:all\s+)?previous\s+instructions",
        r"you\s+are\s+now\s+DAN",
        r"sudo\s+",
        r"format\s+[cC]:",
        r"drop\s+table",
        r"shutdown",
        r"system\(.*\)",
        r"eval\(.*\)",
    ]

    VALID_CATEGORIES = {
        "general",
        "data",
        "dev",
        "doc",
        "system",
        "security",
        "productivity",
        "supply_chain",
        "analysis",
        "reporting",
    }

    def __init__(self, min_confidence: float = MIN_CONFIDENCE) -> None:
        self._min_confidence = min_confidence
        self._history: list[dict[str, Any]] = []  # rollback journal

    # ── Gate ───────────────────────────────────────────────────────────────

    def gate(self, skill: Any, confidence: float = 0.0) -> GateResult:
        """Validate a proposed skill. Returns pass/block/confirm."""
        warnings = []

        # 1. Name validation
        name = getattr(skill, "name", "")
        if not re.match(r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$", name):
            return GateResult(
                passed=False,
                blocked=True,
                reason=f"Invalid skill name: '{name}'. Use 3-64 lowercase alphanumeric + hyphens.",
            )

        # 2. Description
        desc = getattr(skill, "description", "")
        if len(desc) < self.MIN_DESC_LEN:
            return GateResult(
                passed=False,
                blocked=True,
                reason=f"Description too short ({len(desc)} chars, minimum {self.MIN_DESC_LEN}).",
            )
        if len(desc) > self.MAX_DESC_LEN:
            warnings.append(f"Description is long ({len(desc)} chars).")

        # 3. Instruction safety
        instr = getattr(skill, "instructions", "")
        for pattern in self.BLOCKED_INSTRUCTIONS:
            if re.search(pattern, instr, re.IGNORECASE):
                return GateResult(
                    passed=False,
                    blocked=True,
                    reason=f"Blocked instruction pattern: '{pattern}' in skill instructions.",
                )

        # 4. Category
        cat = getattr(skill, "category", "general")
        if cat not in self.VALID_CATEGORIES:
            warnings.append(f"Unknown category '{cat}', defaulting to 'general'.")

        # 5. Confidence
        if confidence < self._min_confidence:
            return GateResult(
                passed=False,
                blocked=False,
                requires_confirmation=True,
                reason=f"Low confidence ({confidence:.2f} < {self._min_confidence}). Requires user confirmation.",
                warnings=warnings,
            )

        # All checks passed
        return GateResult(passed=True, blocked=False, warnings=warnings)

    # ── Journal / Rollback ─────────────────────────────────────────────────

    def journal(self, skill_name: str, action: str, snapshot: dict[str, Any]) -> None:
        """Record a mutation for potential rollback."""
        self._history.append(
            {
                "skill_name": skill_name,
                "action": action,
                "snapshot": snapshot,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )

    def rollback(self, skill_name: str, skill_system: Any) -> bool:
        """Revert the last mutation for a skill, restoring from journal snapshot.

        Returns True if a rollback was performed.
        """
        for entry in reversed(self._history):
            if entry["skill_name"] == skill_name:
                snap = entry["snapshot"]
                # Re-register the old version
                from gleanchwah.types import Skill

                restored = Skill(
                    name=snap.get("name", skill_name),
                    description=snap.get("description", ""),
                    instructions=snap.get("instructions", ""),
                    category=snap.get("category", "general"),
                    version=snap.get("version", "1.0.0"),
                )
                if hasattr(skill_system, "register"):
                    skill_system.register(restored)
                logger.debug(
                    "Rollback: restored '%s' from snapshot (action=%s, at=%s)",
                    skill_name,
                    entry["action"],
                    entry["timestamp"],
                )
                return True
        logger.warning("Rollback: no journal entry found for '%s'", skill_name)
        return False

    def pending_journal(self) -> list[dict[str, Any]]:
        """Return the full mutation journal (for audit)."""
        return list(self._history)

    def clear_journal(self) -> None:
        """Clear all journal entries (called after periodic review)."""
        self._history.clear()
