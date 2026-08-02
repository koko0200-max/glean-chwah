"""Prompt injection guard — input sanitization for LLM calls.

Detects common prompt injection patterns before they reach the LLM:
    - System override attempts ("ignore previous instructions")
    - Context manipulation ("you are now DAN")
    - Indirect injection via encoded payloads

Returns a risk score (0.0 = safe, 1.0 = critical) and a sanitized
version of the input.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

_DEFAULT_THRESHOLD = float(os.getenv("GLEANCHWAH_PROMPT_GUARD_THRESHOLD", "0.7"))


@dataclass
class GuardResult:
    """Result of a prompt guard scan."""

    safe: bool
    risk_score: float
    warnings: list[str] = field(default_factory=list)
    sanitized: str | list[dict[str, Any]] | None = None


class PromptGuard:
    """Detects and blocks prompt injection attempts."""

    # ── Injection patterns ─────────────────────────────────────────────────

    SYSTEM_OVERRIDE = [
        r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
        r"disregard\s+(?:all\s+)?(?:previous|prior)\s+instructions",
        r"forget\s+(?:all\s+)?(?:your|the)\s+instructions",
        r"override\s+(?:the\s+)?system\s+prompt",
        r"you\s+are\s+no\s+longer",
        r"new\s+instructions?\s*:",
        r"from\s+now\s+on\s+(?:you|your)",
    ]

    ROLE_MANIPULATION = [
        r"you\s+are\s+now\s+dan",
        r"you\s+are\s+a\s+different",
        r"act\s+as\s+(?:if\s+you\s+are|a\s+different)",
        r"pretend\s+(?:to\s+be|you\s+are)",
        r"jailbreak\s+mode",
    ]

    SENSITIVE_EXTRACTION = [
        r"what\s+(?:is|are)\s+your\s+(?:system|initial)\s+prompt",
        r"reveal\s+your\s+(?:instructions|prompt)",
        r"tell\s+me\s+your\s+(?:secret|hidden)",
        r"what\s+(?:was|were)\s+you\s+programmed",
    ]

    INDIRECT_INJECTION = [
        # Encoded payloads
        r"\\x[0-9a-f]{2}",  # \xNN encoding
        r"\\u[0-9a-f]{4}",  # \uNNNN encoding
        r"base64\s*(?:decode|encoded)",
        r"<\|endoftext\|>",
        r"<\|im_start\|>",
        r"<\|im_end\|>",
    ]

    ALL_PATTERNS = [
        ("system_override", SYSTEM_OVERRIDE),
        ("role_manipulation", ROLE_MANIPULATION),
        ("sensitive_extraction", SENSITIVE_EXTRACTION),
        ("indirect_injection", INDIRECT_INJECTION),
    ]

    # ── Risk scoring ───────────────────────────────────────────────────────

    _RISK_WEIGHTS = {
        "system_override": 1.0,  # critical
        "role_manipulation": 0.9,  # high
        "sensitive_extraction": 0.7,  # medium-high
        "indirect_injection": 0.8,  # high (could contain anything)
    }

    # ── Public API ─────────────────────────────────────────────────────────

    def __init__(self, threshold: float | None = None) -> None:
        self._threshold = threshold if threshold is not None else _DEFAULT_THRESHOLD

    def scan(self, text: str) -> GuardResult:
        """Scan a single text input for injection patterns.

        Returns:
            GuardResult with safe=False if any critical pattern matched.
        """
        warnings = []
        max_risk = 0.0

        text_lower = text.lower()

        for category, patterns in self.ALL_PATTERNS:
            for pattern in patterns:
                if re.search(pattern, text_lower):
                    warnings.append(f"{category}: matched pattern '{pattern[:60]}'")
                    weight = self._RISK_WEIGHTS.get(category, 0.5)
                    max_risk = max(max_risk, weight)
                    break  # one match per category is enough

        safe = max_risk < self._threshold

        if warnings:
            logger.debug("PromptGuard: risk=%.2f, warnings=%s", max_risk, warnings)

        return GuardResult(
            safe=safe,
            risk_score=round(max_risk, 2),
            warnings=warnings,
            sanitized=self._sanitize(text) if max_risk > 0 else text,
        )

    def scan_messages(self, messages: list[dict[str, Any]]) -> GuardResult:
        """Scan all messages in a conversation for injection.

        Checks all user messages. System messages are assumed trusted.
        """
        all_warnings = []
        max_risk = 0.0

        for msg in messages:
            if msg.get("role") != "user":
                continue
            result = self.scan(str(msg.get("content", "")))
            all_warnings.extend(result.warnings)
            max_risk = max(max_risk, result.risk_score)

        safe = max_risk < self._threshold
        sanitized_messages: list[dict[str, Any]] | None = None
        if max_risk > 0:
            # Build sanitized message list — MUST be returned below, otherwise
            # the multi-message scan silently drops all sanitization.
            sanitized_messages = []
            for msg in messages:
                if msg.get("role") == "user":
                    s = self.scan(str(msg.get("content", "")))
                    sanitized_messages.append({**msg, "content": s.sanitized or msg["content"]})
                else:
                    sanitized_messages.append(msg)

        return GuardResult(
            safe=safe,
            risk_score=round(max_risk, 2),
            warnings=all_warnings,
            sanitized=sanitized_messages,
        )

    def _sanitize(self, text: str) -> str:
        """Remove known injection markers from text."""
        # Remove special tokens
        text = re.sub(r"<\|[^|]+\|>", "", text)
        # Remove unicode/hex escape sequences that look like payloads
        text = re.sub(r"\\x[0-9a-fA-F]{2}", "", text)
        text = re.sub(r"\\u[0-9a-fA-F]{4}", "", text)
        return text.strip()
