"""Data models for the GWT cognitive core."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ContentType(StrEnum):
    """Kinds of content that can enter the global workspace."""

    USER_QUERY = "user_query"
    OBSERVATION = "observation"
    HYPOTHESIS = "hypothesis"
    ACTION_PLAN = "action_plan"
    REFLECTION = "reflection"
    TOOL_RESULT = "tool_result"


@dataclass
class WorkspaceContent:
    """A single piece of information competing for the global workspace."""

    content_type: ContentType
    source: str
    payload: dict[str, Any]
    salience: float = 0.5
    timestamp: float = field(default_factory=time.time)
    content_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])

    def to_dict(self) -> dict[str, Any]:
        return {
            "content_id": self.content_id,
            "content_type": self.content_type.value,
            "source": self.source,
            "salience": self.salience,
            "timestamp": self.timestamp,
            "payload": self.payload,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkspaceContent:
        return cls(
            content_id=data.get("content_id", str(uuid.uuid4())[:8]),
            content_type=ContentType(data.get("content_type", "observation")),
            source=data["source"],
            payload=data.get("payload", {}),
            salience=data.get("salience", 0.5),
            timestamp=data.get("timestamp", time.time()),
        )


@dataclass
class SpecialistResult:
    """Output produced by one specialist in a cycle."""

    specialist_id: str
    specialist_name: str
    confidence: float
    output: dict[str, Any]
    latency_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "specialist_id": self.specialist_id,
            "specialist_name": self.specialist_name,
            "confidence": self.confidence,
            "latency_ms": self.latency_ms,
            "output": self.output,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpecialistResult:
        return cls(
            specialist_id=data["specialist_id"],
            specialist_name=data["specialist_name"],
            confidence=data["confidence"],
            latency_ms=data.get("latency_ms", 0.0),
            output=data.get("output", {}),
        )


@dataclass
class CognitiveCycle:
    """One 100–200 ms cognitive cycle."""

    cycle_id: str
    started_at: float
    duration_ms: float
    selected_content: list[WorkspaceContent]
    active_specialists: list[str]
    results: list[SpecialistResult]
    broadcast_summary: dict[str, Any]
    status: str = "completed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "cycle_id": self.cycle_id,
            "started_at": self.started_at,
            "duration_ms": self.duration_ms,
            "status": self.status,
            "selected_content": [c.to_dict() for c in self.selected_content],
            "active_specialists": self.active_specialists,
            "results": [r.to_dict() for r in self.results],
            "broadcast_summary": self.broadcast_summary,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CognitiveCycle:
        return cls(
            cycle_id=data["cycle_id"],
            started_at=data["started_at"],
            duration_ms=data["duration_ms"],
            status=data.get("status", "completed"),
            selected_content=[
                WorkspaceContent.from_dict(c) for c in data.get("selected_content", [])
            ],
            active_specialists=data.get("active_specialists", []),
            results=[SpecialistResult.from_dict(r) for r in data.get("results", [])],
            broadcast_summary=data.get("broadcast_summary", {}),
        )


@dataclass
class GlobalWorkspaceState:
    """Persisted snapshot of the global workspace."""

    workspace_id: str
    created_at: float
    updated_at: float
    contents: list[WorkspaceContent] = field(default_factory=list)
    cycles: list[CognitiveCycle] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspace_id": self.workspace_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "contents": [c.to_dict() for c in self.contents],
            "cycles": [c.to_dict() for c in self.cycles],
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GlobalWorkspaceState:
        return cls(
            workspace_id=data["workspace_id"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            contents=[WorkspaceContent.from_dict(c) for c in data.get("contents", [])],
            cycles=[CognitiveCycle.from_dict(c) for c in data.get("cycles", [])],
            metadata=data.get("metadata", {}),
        )
