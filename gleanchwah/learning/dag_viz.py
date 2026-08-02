"""Orchestrator visualization — DAG generation for agent handoff flows.

Produces a JSON DAG structure that the React frontend renders as an
interactive graph via Chart.js or a lightweight canvas renderer.

Supports:
    - ``from_orchestration_result()`` → DAG from live execution
    - ``to_mermaid()`` → Mermaid diagram (for docs/embedding)
    - ``to_cytoscape()`` → Cytoscape.js format (for Web UI)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DAGNode:
    id: str
    label: str
    agent_id: str
    status: str  # pending | running | completed | failed
    result_preview: str = ""
    duration_ms: float = 0


@dataclass
class DAGEdge:
    source: str
    target: str
    label: str = ""  # "handoff" | "depends_on"
    reason: str = ""


@dataclass
class OrchestrationDAG:
    """A directed acyclic graph of the orchestration flow."""

    nodes: list[DAGNode] = field(default_factory=list)
    edges: list[DAGEdge] = field(default_factory=list)
    root_id: str = ""
    total_duration_ms: float = 0
    parallel_count: int = 0

    def from_orchestration_result(self, result: Any) -> OrchestrationDAG:
        """Build DAG from an OrchestrationResult."""
        from gleanchwah.core.orchestrator import Task as OrchTask

        nodes = []
        edges = []
        seen = set()

        tasks: list[OrchTask] = getattr(result, "tasks", [])
        handoffs: list = getattr(result, "handoffs", [])

        for task in tasks:
            if task.id in seen:
                continue
            seen.add(task.id)

            # Determine status
            status = task.status.value if hasattr(task.status, "value") else str(task.status)

            nodes.append(
                DAGNode(
                    id=task.id,
                    label=task.query[:40] if task.query else "",
                    agent_id=task.agent_id,
                    status=status,
                    result_preview=(task.result or "")[:60],
                    duration_ms=0,
                )
            )

            # Parent edges
            if task.parent_task_id and task.parent_task_id in seen:
                edges.append(
                    DAGEdge(
                        source=task.parent_task_id,
                        target=task.id,
                        label="depends_on",
                    )
                )

        # Handoff edges
        for h in handoffs:
            edges.append(
                DAGEdge(
                    source=h.from_agent,
                    target=h.to_agent,
                    label="handoff",
                    reason=h.reason.value if hasattr(h.reason, "value") else str(h.reason),
                )
            )

        return OrchestrationDAG(
            nodes=nodes,
            edges=edges,
            root_id=result.task_graph.root_id
            if hasattr(result, "task_graph") and result.task_graph
            else "",
            total_duration_ms=getattr(result, "duration_ms", 0),
            parallel_count=getattr(result, "parallel_count", 0),
        )

    def to_mermaid(self) -> str:
        """Export as Mermaid diagram (markdown-compatible)."""
        lines = ["```mermaid", "graph TD"]
        _node_ids = {n.id for n in self.nodes}

        for edge in self.edges:
            src = edge.source
            tgt = edge.target
            style = " --> " if edge.label != "handoff" else " -.->|handoff| "
            lines.append(f"    {src}[{src[:8]}{style}{tgt}[{tgt[:8]}]]")

        lines.append("```")
        return "\n".join(lines)

    def to_cytoscape(self) -> dict[str, Any]:
        """Export as Cytoscape.js format (for Web UI interactive graph)."""
        elements = []

        # Color by agent
        agent_colors: dict[str, str] = {}
        palette = ["#4f46e5", "#0f766e", "#d97706", "#dc2626", "#2563eb", "#7c3aed"]

        for i, node in enumerate(self.nodes):  # noqa: B007
            if node.agent_id not in agent_colors:
                agent_colors[node.agent_id] = palette[len(agent_colors) % len(palette)]

            color = agent_colors[node.agent_id]
            status_icon = {"completed": "✅", "failed": "❌", "running": "⏳", "pending": "⬜"}.get(
                node.status, "⬜"
            )

            elements.append(
                {
                    "data": {
                        "id": node.id,
                        "label": f"{status_icon} {node.label or node.agent_id}",
                    },
                    "style": {
                        "background-color": color,
                        "color": "#fff",
                        "shape": "round-rectangle",
                        "font-size": "11px",
                    },
                }
            )

        for edge in self.edges:
            elements.append(
                {
                    "data": {
                        "id": f"{edge.source}→{edge.target}",
                        "source": edge.source,
                        "target": edge.target,
                        "label": edge.label,
                    },
                    "style": {
                        "line-color": "#94a3b8" if edge.label == "handoff" else "#cbd5e1",
                        "line-style": "dashed" if edge.label == "handoff" else "solid",
                    },
                }
            )

        return {
            "elements": elements,
            "meta": {
                "total_duration_ms": self.total_duration_ms,
                "parallel_count": self.parallel_count,
                "node_count": len(self.nodes),
                "edge_count": len(self.edges),
            },
        }
