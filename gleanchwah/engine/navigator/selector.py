"""Playbook selector: choose the right analytical path for a signal (P3.1)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from .playbook import DEFAULT_PLAYBOOKS, Playbook


def select_playbook(
    signal: str,
    registry: Sequence[Playbook] | None = None,
) -> Playbook | None:
    """Return the playbook whose ``trigger`` regex matches ``signal`` best.

    Scores each playbook by number of trigger keyword matches; ties broken by
    registration order.  Returns ``None`` when nothing matches.
    """
    registry = list(registry) if registry is not None else list(DEFAULT_PLAYBOOKS)
    best: Playbook | None = None
    best_score = 0
    for pb in registry:
        score = 0
        for pat in pb.trigger.split("|"):
            pat = pat.strip()
            if not pat:
                continue
            try:
                if re.search(pat, signal, re.IGNORECASE):
                    score += 1
            except re.error:
                if pat.lower() in signal.lower():
                    score += 1
        if score > best_score:
            best_score, best = score, pb
    return best


def list_playbooks(registry: Sequence[Playbook] | None = None) -> list[str]:
    registry = registry if registry is not None else DEFAULT_PLAYBOOKS
    return [pb.id for pb in registry]


def get_playbook(pb_id: str, registry: Sequence[Playbook] | None = None) -> Playbook | None:
    registry = registry if registry is not None else DEFAULT_PLAYBOOKS
    for pb in registry:
        if pb.id == pb_id:
            return pb
    return None
