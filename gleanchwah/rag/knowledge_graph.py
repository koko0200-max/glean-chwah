"""知识图谱可视化 — Knowledge Graph Generation & Visualization.

Builds a knowledge graph from cross-domain associations and exports to
Graphviz DOT format for rendering to PNG/SVG.

Nodes: business domains (quality, production, logistics, etc.)
Edges: cross-domain relationships with weights and evidence.
"""

from __future__ import annotations

import logging
import subprocess
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Data Structures ─────────────────────────────────────────────────────


@dataclass
class GraphNode:
    """A node in the knowledge graph representing a business domain or concept."""

    id: str
    label: str = ""
    node_type: str = "domain"  # domain, concept, entity
    size: float = 1.0
    color: str = "#4A90D9"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.label:
            self.label = self.id


@dataclass
class GraphEdge:
    """An edge representing a relationship between two domains."""

    source: str
    target: str
    label: str = ""
    weight: float = 1.0
    relation_type: str = "association"
    evidence_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


# ── Knowledge Graph Builder ─────────────────────────────────────────────


class KnowledgeGraph:
    """Build and export knowledge graphs from cross-domain relationships.

    Usage::

        kg = KnowledgeGraph()
        kg.add_node("quality", "品相质量", node_type="domain", size=2.0)
        kg.add_node("production", "产能管理", node_type="domain", size=1.5)
        kg.add_edge("quality", "production", "质量问题影响产能", weight=0.85)
        kg.export_dot("output/graph.dot")
    """

    def __init__(self, title: str = "Knowledge Graph") -> None:
        self.title = title
        self._nodes: dict[str, GraphNode] = {}
        self._edges: list[GraphEdge] = []

    def add_node(
        self,
        node_id: str,
        label: str = "",
        node_type: str = "domain",
        size: float = 1.0,
        color: str = "",
        **metadata: Any,
    ) -> None:
        """Add or update a node.

        Args:
            node_id: Unique node identifier.
            label: Display label (defaults to node_id if empty).
            node_type: 'domain', 'concept', or 'entity'.
            size: Node size for visualization (1.0 = default).
            color: Hex color for the node.
            **metadata: Additional key-value pairs stored in node metadata.
        """
        colors = {
            "domain": "#4A90D9",
            "concept": "#7B68EE",
            "entity": "#50C878",
        }
        default_color = colors.get(node_type, "#4A90D9")

        node = GraphNode(
            id=node_id,
            label=label or node_id,
            node_type=node_type,
            size=size,
            color=color or default_color,
            metadata=dict(metadata),
        )
        self._nodes[node_id] = node

    def add_edge(
        self,
        source: str,
        target: str,
        label: str = "",
        weight: float = 1.0,
        relation_type: str = "association",
        evidence_count: int = 0,
        **metadata: Any,
    ) -> None:
        """Add a directed edge between two nodes.

        Args:
            source: Source node ID.
            target: Target node ID.
            label: Edge label (relationship description).
            weight: Edge weight (0.0-1.0 or absolute count).
            relation_type: 'causal', 'correlation', 'association', 'hierarchy'.
            evidence_count: Number of supporting evidence items.
            **metadata: Additional key-value pairs.
        """
        edge = GraphEdge(
            source=source,
            target=target,
            label=label,
            weight=weight,
            relation_type=relation_type,
            evidence_count=evidence_count,
            metadata=dict(metadata),
        )
        self._edges.append(edge)

    @property
    def nodes(self) -> list[GraphNode]:
        return list(self._nodes.values())

    @property
    def edges(self) -> list[GraphEdge]:
        return list(self._edges)

    def get_adjacency(self) -> dict[str, list[tuple[str, float]]]:
        """Return adjacency list: node_id -> [(target_id, weight), ...]."""
        adj: dict[str, list[tuple[str, float]]] = defaultdict(list)
        for edge in self._edges:
            adj[edge.source].append((edge.target, edge.weight))
        return dict(adj)

    def to_dict(self) -> dict[str, Any]:
        """Export the graph as a JSON-serializable dict."""
        return {
            "title": self.title,
            "nodes": [
                {
                    "id": n.id,
                    "label": n.label,
                    "type": n.node_type,
                    "size": n.size,
                    "color": n.color,
                    "metadata": n.metadata,
                }
                for n in self._nodes.values()
            ],
            "edges": [
                {
                    "source": e.source,
                    "target": e.target,
                    "label": e.label,
                    "weight": e.weight,
                    "type": e.relation_type,
                    "evidence_count": e.evidence_count,
                }
                for e in self._edges
            ],
        }

    # ── DOT Export ────────────────────────────────────────────────────

    def export_dot(
        self,
        output_path: str | Path,
        directed: bool = True,
    ) -> str:
        """Export the knowledge graph to Graphviz DOT format.

        Args:
            output_path: Path for the .dot file.
            directed: True for digraph (directed edges), False for undirected.

        Returns:
            Absolute path to the generated .dot file.
        """
        path = Path(output_path)
        graph_type = "digraph" if directed else "graph"

        lines = [
            f'{graph_type} "{self.title}" {{',
            "    rankdir=LR;",
            "    bgcolor=white;",
            '    fontname="SimHei";',
            '    node [fontname="SimHei", shape=box, style=filled, fontsize=11];',
            '    edge [fontname="SimHei", fontsize=9];',
            "",
            "    // Nodes",
        ]

        # Nodes
        for node in self._nodes.values():
            width = max(0.5, node.size * 0.8)
            height = max(0.3, node.size * 0.4)
            lines.append(
                f'    "{node.id}" ['
                f'label="{node.label}", '
                f'fillcolor="{node.color}", '
                f"width={width:.1f}, "
                f"height={height:.1f}"
                f"];"
            )

        lines.append("")
        lines.append("    // Edges")

        # Edges
        edge_op = "->" if directed else "--"
        for edge in self._edges:
            penwidth = max(0.5, edge.weight * 3)
            color_intensity = max(30, int(255 - edge.weight * 180))
            edge_color = f"#{color_intensity:02x}{color_intensity:02x}{color_intensity:02x}"
            lines.append(
                f'    "{edge.source}" {edge_op} "{edge.target}" ['
                f'label="{edge.label}", '
                f"weight={edge.weight:.2f}, "
                f"penwidth={penwidth:.1f}, "
                f'color="{edge_color}", '
                f'fontcolor="#555555"'
                f"];"
            )

        lines.append("}")

        dot_content = "\n".join(lines) + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dot_content, encoding="utf-8")
        logger.info(
            "DOT exported: %s (%d nodes, %d edges)", path, len(self._nodes), len(self._edges)
        )
        return str(path)

    def render(
        self,
        output_path: str | Path,
        output_format: str = "png",
        directed: bool = True,
    ) -> str:
        """Export DOT and render to PNG/SVG using Graphviz.

        Args:
            output_path: Path for the output image (e.g., 'graph.png').
            output_format: 'png' or 'svg'.
            directed: True for directed graph.

        Returns:
            Absolute path to the rendered image.

        Raises:
            RuntimeError: If Graphviz (dot) is not installed.
        """
        # First, check if dot is available
        try:
            subprocess.run(
                ["dot", "-V"],
                capture_output=True,
                timeout=5,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            raise RuntimeError(
                "Graphviz (dot) is not installed. Install from: "
                "https://graphviz.org/download/ or via: "
                "winget install graphviz (Windows) / brew install graphviz (macOS)"
            ) from None

        path = Path(output_path)
        dot_path = path.with_suffix(".dot")
        self.export_dot(dot_path, directed=directed)

        fmt = output_format.lower()
        if fmt not in ("png", "svg"):
            raise ValueError(f"Unsupported format: {fmt}. Use 'png' or 'svg'.")

        try:
            result = subprocess.run(
                ["dot", f"-T{fmt}", str(dot_path), "-o", str(path)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode != 0:
                raise RuntimeError(f"Graphviz render failed: {result.stderr}")
        except subprocess.TimeoutExpired:
            raise RuntimeError("Graphviz render timed out (30s).") from None

        logger.info("Graph rendered: %s", path)
        return str(path)

    def clear(self) -> None:
        """Remove all nodes and edges."""
        self._nodes.clear()
        self._edges.clear()


# ── Enterprise Graph Factory ────────────────────────────────────────────


def create_pipe_manufacturing_graph() -> KnowledgeGraph:
    """Create a pre-built knowledge graph for the pipe manufacturing domain.

    Returns:
        KnowledgeGraph with nodes for each business domain and weighted edges
        for cross-domain relationships discovered during testing.
    """
    kg = KnowledgeGraph("中财管道 — 业务域关联知识图谱")

    # Nodes: business domains
    domains = {
        "quality": ("品相质量", "domain", 2.0, "#E74C3C"),
        "production": ("产能管理", "domain", 2.5, "#3498DB"),
        "logistics": ("物流运输", "domain", 1.5, "#2ECC71"),
        "sales": ("销售运营", "domain", 2.2, "#F39C12"),
        "finance": ("财务成本", "domain", 1.8, "#9B59B6"),
        "equipment": ("设备模具", "domain", 1.5, "#1ABC9C"),
        "material": ("物料管理", "domain", 1.3, "#E67E22"),
        "policy": ("制度规范", "domain", 1.0, "#95A5A6"),
        "market": ("市场区域", "domain", 1.5, "#16A085"),
        "hr": ("组织人力", "domain", 1.0, "#7F8C8D"),
    }

    for dom_id, (label, ntype, size, color) in domains.items():
        kg.add_node(dom_id, label, node_type=ntype, size=size, color=color)

    # Edges with weights from real enterprise data testing
    edges = [
        ("quality", "production", "品相问题 → 产能利用率", 0.85, "causal", 3),
        ("quality", "sales", "品相问题 → 客户满意度", 0.70, "causal", 2),
        ("production", "logistics", "产能缺口 → 发货延迟", 0.90, "causal", 4),
        ("production", "sales", "产能不足 → 可销量受限", 0.88, "causal", 3),
        ("logistics", "sales", "运费政策 → 提货意愿", 0.75, "causal", 2),
        ("logistics", "finance", "运费成本 → 利润", 0.92, "causal", 5),
        ("sales", "finance", "销量变化 → 营收", 0.95, "causal", 5),
        ("equipment", "production", "设备状态 → 产能上限", 0.93, "causal", 4),
        ("material", "production", "物料供应 → 开工率", 0.82, "causal", 3),
        ("policy", "logistics", "制度规范 → 运输流程", 0.88, "causal", 3),
        ("market", "sales", "区域覆盖 → 销量分布", 0.85, "correlation", 4),
        ("hr", "production", "人力配置 → 产线效率", 0.65, "association", 2),
    ]

    for src, tgt, label, weight, rtype, ev_count in edges:
        kg.add_edge(src, tgt, label, weight=weight, relation_type=rtype, evidence_count=ev_count)

    return kg


__all__ = [
    "GraphEdge",
    "GraphNode",
    "KnowledgeGraph",
    "create_pipe_manufacturing_graph",
]
