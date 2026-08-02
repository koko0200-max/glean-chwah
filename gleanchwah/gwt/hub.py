"""Global broadcast hub: shares selected workspace content with all specialists."""

from __future__ import annotations

import time
from typing import Any

from gleanchwah.gwt.models import WorkspaceContent


class GlobalBroadcastHub:
    """Broadcasts selected content and aggregates resulting deltas.

    In a full implementation this also writes to memory L1 and emits events
    on the central event bus; here we keep a lightweight in-memory buffer plus
    an optional memory hook.
    """

    def __init__(self, memory: Any | None = None) -> None:
        self.memory = memory
        self.broadcast_history: list[dict[str, Any]] = []

    def broadcast(
        self,
        cycle_id: str,
        content: list[WorkspaceContent],
        active_specialist_ids: list[str],
    ) -> dict[str, Any]:
        """Broadcast content to all active specialists and return a summary."""
        summary = {
            "cycle_id": cycle_id,
            "timestamp": time.time(),
            "content_count": len(content),
            "active_specialists": active_specialist_ids,
            "content_types": [c.content_type.value for c in content],
            "sources": list({c.source for c in content}),
        }
        self.broadcast_history.append(summary)
        if self.memory is not None:
            try:
                self._write_to_memory(summary)
            except Exception as _exc:  # noqa: BLE001
                pass
        return summary

    def _write_to_memory(self, summary: dict[str, Any]) -> None:
        store = getattr(self.memory, "store", None)
        if callable(store):
            store(
                layer="l1",
                key=f"gwt_broadcast:{summary['cycle_id']}",
                value=summary,
            )

    def last(self, n: int = 1) -> list[dict[str, Any]]:
        """Return the last n broadcast summaries."""
        return self.broadcast_history[-n:] if n > 0 else []

    def clear(self) -> None:
        self.broadcast_history.clear()
