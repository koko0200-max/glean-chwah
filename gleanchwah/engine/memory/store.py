"""Memory store: working threads + long-term promoted learnings (P3.3)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC
from typing import Any

from .thread import AnalysisThread


@dataclass
class Learning:
    key: str
    insight: dict[str, Any]
    promoted_at: str
    thread_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "insight": self.insight,
            "promoted_at": self.promoted_at,
            "thread_id": self.thread_id,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Learning:
        return cls(
            key=d["key"],
            insight=d.get("insight", {}),
            promoted_at=d.get("promoted_at", ""),
            thread_id=d.get("thread_id"),
        )


class MemoryStore:
    """In-memory store of analysis threads and promoted learnings.

    Optional disk persistence via :meth:`save`/:meth:`load` (JSON).
    """

    def __init__(self, path: str | None = None) -> None:
        self.path = path
        self.threads: dict[str, AnalysisThread] = {}
        self.learnings: dict[str, Learning] = {}
        if path:
            try:
                self.load(path)
            except (FileNotFoundError, json.JSONDecodeError):
                pass

    def create_thread(self, title: str, parent_id: str | None = None) -> AnalysisThread:
        tid = str(uuid.uuid4())[:8]
        t = AnalysisThread(id=tid, title=title, parent_id=parent_id)
        self.threads[tid] = t
        return t

    def get_thread(self, thread_id: str) -> AnalysisThread | None:
        return self.threads.get(thread_id)

    def list_threads(self) -> list[str]:
        return list(self.threads)

    def record_insight(self, thread_id: str, insight: Any) -> None:
        """Attach an Insight (object or dict) to a thread."""
        t = self.threads.get(thread_id)
        if t is None:
            return
        iid = getattr(insight, "id", None)
        if iid is None and isinstance(insight, dict):
            iid = insight.get("id")
        if iid is None:
            iid = str(uuid.uuid4())[:8]
        t.add_insight(iid)
        t.append("insight", insight.to_dict() if hasattr(insight, "to_dict") else insight)

    def promote(self, insight: Any, key: str, thread_id: str | None = None) -> Learning:
        """Promote an insight into long-term memory under ``key``."""
        data = insight.to_dict() if hasattr(insight, "to_dict") else insight
        from datetime import datetime

        learn = Learning(
            key=key,
            insight=data,
            promoted_at=datetime.now(UTC).isoformat(),
            thread_id=thread_id,
        )
        self.learnings[key] = learn
        return learn

    def get_learnings(self) -> list[Learning]:
        return list(self.learnings.values())

    def save(self, path: str | None = None) -> None:
        path = path or self.path
        if not path:
            raise ValueError("no path provided for save")
        payload = {
            "threads": [t.to_dict() for t in self.threads.values()],
            "learnings": [lrn.to_dict() for lrn in self.learnings.values()],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)

    def load(self, path: str) -> None:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        self.threads = {t["id"]: AnalysisThread.from_dict(t) for t in data.get("threads", [])}
        self.learnings = {lrn["key"]: Learning.from_dict(lrn) for lrn in data.get("learnings", [])}
