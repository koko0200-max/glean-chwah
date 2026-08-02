"""Todo graph: turn a playbook into an executable, dependency-aware checklist."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .playbook import Playbook, PlaybookStep


@dataclass
class TodoNode:
    step: PlaybookStep
    status: str = "pending"  # pending | ready | running | done | blocked
    result: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.step.id,
            "action": self.step.action,
            "target": self.step.target,
            "status": self.status,
            "gate": self.step.gate,
            "result": self.result,
        }


class TodoGraph:
    """Track execution state of a playbook's steps under dependency constraints."""

    def __init__(self, playbook: Playbook) -> None:
        self.playbook = playbook
        self.nodes: dict[str, TodoNode] = {s.id: TodoNode(s) for s in playbook.steps}
        self._refresh()

    def _deps_done(self, node: TodoNode) -> bool:
        return all(self.nodes[d].status == "done" for d in node.step.depends_on)

    def _refresh(self) -> None:
        for node in self.nodes.values():
            if node.status in ("done", "running", "blocked"):
                continue
            if self._deps_done(node):
                node.status = "ready"
            else:
                node.status = "pending"

    def next_ready(self) -> list[TodoNode]:
        self._refresh()
        return [n for n in self.nodes.values() if n.status == "ready"]

    def complete(
        self, step_id: str, result: dict[str, Any] | None = None, *, blocked: bool = False
    ) -> None:
        node = self.nodes[step_id]
        node.result = result
        node.status = "blocked" if blocked else "done"
        self._refresh()

    def remaining(self) -> list[TodoNode]:
        return [n for n in self.nodes.values() if n.status != "done"]

    def is_complete(self) -> bool:
        return all(n.status == "done" for n in self.nodes.values())

    def to_dict(self) -> dict[str, Any]:
        return {
            "playbook": self.playbook.id,
            "complete": self.is_complete(),
            "todos": [n.to_dict() for n in self.nodes.values()],
        }
