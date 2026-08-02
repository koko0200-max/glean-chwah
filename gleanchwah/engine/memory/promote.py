"""Promotion helpers: decide what is worth keeping in long-term memory (P3.3)."""

from __future__ import annotations

from typing import Any

from .store import MemoryStore


def should_promote(insight: Any, min_confidence: float = 0.6) -> bool:
    """Heuristic gate: promote only confident, non-info-severity insights."""
    conf = getattr(insight, "claim", None)
    if conf is None:
        conf = insight.get("claim", {}) if isinstance(insight, dict) else {}
    confidence = conf.confidence if hasattr(conf, "confidence") else conf.get("confidence", 0.0)
    severity = conf.severity if hasattr(conf, "severity") else conf.get("severity", "info")
    return float(confidence) >= min_confidence and severity != "info"


def promote_insight(
    store: MemoryStore,
    insight: Any,
    key: str | None = None,
    thread_id: str | None = None,
    min_confidence: float = 0.6,
) -> bool:
    """Promote ``insight`` to long-term memory if it passes the gate."""
    if not should_promote(insight, min_confidence):
        return False
    kid = key or (
        getattr(insight, "id", None) or insight.get("id") if isinstance(insight, dict) else None
    )
    if kid is None:
        return False
    store.promote(insight, kid, thread_id=thread_id)
    return True


def summarize_learnings(store: MemoryStore) -> list[dict[str, Any]]:
    """Return compact summaries of all promoted learnings."""
    out = []
    for lrn in store.get_learnings():
        claim = lrn.insight.get("claim", {}) if isinstance(lrn.insight, dict) else {}
        out.append(
            {"key": lrn.key, "title": lrn.insight.get("title", ""), "claim": claim.get("text", "")}
        )
    return out
