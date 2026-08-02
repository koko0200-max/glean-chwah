"""Attention selector for the GWT cognitive core.

Decides which pieces of competing content win entry into the global workspace
and which specialists should be activated as a result.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gleanchwah.gwt.specialist import Specialist

from gleanchwah.gwt.models import WorkspaceContent


class AttentionSelector:
    """Selects salient content and activates matching specialists."""

    def __init__(self, threshold: float = 0.25, max_winners: int = 5) -> None:
        self.threshold = threshold
        self.max_winners = max_winners

    def select(
        self,
        contents: list[WorkspaceContent],
        specialists: list[Specialist],
    ) -> tuple[list[WorkspaceContent], list[Specialist]]:
        """Return (selected_content, active_specialists)."""
        scored = [(c, c.salience) for c in contents]
        scored.sort(key=lambda x: x[1], reverse=True)
        winners = [c for c, score in scored if score >= self.threshold][: self.max_winners]

        active: list[Specialist] = []
        for spec in specialists:
            total_relevance = sum(spec.relevance(c) for c in winners)
            if total_relevance >= self.threshold:
                active.append(spec)

        # Always keep at least one specialist awake to avoid empty cycles.
        if not active and specialists:
            active.append(specialists[0])

        return winners, active

    def boost(
        self,
        contents: list[WorkspaceContent],
        query: str,
        boost: float = 0.15,
    ) -> list[WorkspaceContent]:
        """Raise salience of contents that mention terms from the query."""
        if not query:
            return contents
        terms = {t.lower() for t in query.split() if len(t) > 1}
        for content in contents:
            text = " ".join(str(v) for v in content.payload.values() if v is not None)
            text = text.lower()
            hits = sum(1 for term in terms if term in text)
            if hits:
                content.salience = min(1.0, content.salience + boost * hits)
        return contents
