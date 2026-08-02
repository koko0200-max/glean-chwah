"""Analysis thread: an ordered, persistent trace of an analytical session (P3.3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass
class ThreadEntry:
    kind: str  # "step" | "result" | "insight" | "note"
    payload: dict[str, Any]
    ts: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "payload": self.payload, "ts": self.ts}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ThreadEntry:
        return cls(kind=d["kind"], payload=d.get("payload", {}), ts=d.get("ts", ""))


@dataclass
class AnalysisThread:
    id: str
    title: str
    parent_id: str | None = None
    entries: list[ThreadEntry] = field(default_factory=list)
    insight_ids: list[str] = field(default_factory=list)
    status: str = "open"  # open | resolved
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def append(self, kind: str, payload: dict[str, Any]) -> ThreadEntry:
        e = ThreadEntry(kind=kind, payload=payload)
        self.entries.append(e)
        return e

    def add_insight(self, insight_id: str) -> None:
        if insight_id not in self.insight_ids:
            self.insight_ids.append(insight_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "parent_id": self.parent_id,
            "entries": [e.to_dict() for e in self.entries],
            "insight_ids": self.insight_ids,
            "status": self.status,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> AnalysisThread:
        return cls(
            id=d["id"],
            title=d["title"],
            parent_id=d.get("parent_id"),
            entries=[ThreadEntry.from_dict(e) for e in d.get("entries", [])],
            insight_ids=d.get("insight_ids", []),
            status=d.get("status", "open"),
            created_at=d.get("created_at", ""),
        )
