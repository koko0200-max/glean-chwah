"""MemoryGraph — A4 类型化图记忆。

借鉴 ABot-AgentOS §4.2 的 typed graph memory：
记忆以类型化图存储，支持多跳推理，保留关联关系。

融合现有 HypergraphStore 超图能力。
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)


class NodeType(StrEnum):
    entity = "entity"
    event = "event"
    fact = "fact"
    skill = "skill"
    pattern = "pattern"


class EdgeType(StrEnum):
    causes = "causes"
    correlates = "correlates"
    preceded_by = "preceded_by"
    refines = "refines"
    contains = "contains"
    references = "references"


@dataclass
class GraphNode:
    """图节点。"""

    id: str
    type: NodeType
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    confidence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value,
            "content": self.content,
            "metadata": self.metadata,
            "confidence": self.confidence,
        }


@dataclass
class GraphEdge:
    """类型化边。"""

    source: str
    target: str
    type: EdgeType
    weight: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)


class MemoryGraph:
    """类型化图记忆，支持多跳查询。

    Usage::

        graph = MemoryGraph()
        graph.add_node("n1", NodeType.entity, "Python")
        graph.add_node("n2", NodeType.skill, "coding")
        graph.add_edge("n1", "n2", EdgeType.references)
        results = graph.query("n1", hops=2)
    """

    def __init__(self) -> None:
        self._nodes: dict[str, GraphNode] = {}
        self._edges: list[GraphEdge] = []
        self._adjacency: dict[str, list[GraphEdge]] = defaultdict(list)
        self._reverse_adjacency: dict[str, list[GraphEdge]] = defaultdict(list)

    def add_node(
        self,
        id: str,
        type: NodeType,
        content: str,
        metadata: dict[str, Any] | None = None,
        confidence: float = 1.0,
    ) -> GraphNode:
        """添加或更新节点。"""
        node = GraphNode(
            id=id,
            type=type,
            content=content,
            metadata=metadata or {},
            confidence=confidence,
        )
        self._nodes[id] = node
        return node

    def add_edge(
        self,
        source: str,
        target: str,
        type: EdgeType,
        weight: float = 1.0,
        metadata: dict[str, Any] | None = None,
    ) -> GraphEdge:
        """添加类型化边。"""
        edge = GraphEdge(
            source=source,
            target=target,
            type=type,
            weight=weight,
            metadata=metadata or {},
        )
        self._edges.append(edge)
        self._adjacency[source].append(edge)
        self._reverse_adjacency[target].append(edge)
        return edge

    def get_node(self, id: str) -> GraphNode | None:
        return self._nodes.get(id)

    def query(
        self,
        start: str,
        hops: int = 2,
        edge_types: list[EdgeType] | None = None,
        node_types: list[NodeType] | None = None,
    ) -> list[GraphNode]:
        """多跳查询：从 start 出发，沿类型化边扩展。

        Args:
            start: 起始节点 ID
            hops: 最大跳数
            edge_types: 限制边类型（None 表示所有）
            node_types: 限制节点类型（None 表示所有）

        Returns:
            可达的节点列表（不含起始节点）
        """
        if start not in self._nodes:
            return []

        visited: set[str] = {start}
        result: list[GraphNode] = []
        frontier: list[str] = [start]

        for _ in range(hops):
            next_frontier: list[str] = []
            for node_id in frontier:
                for edge in self._adjacency.get(node_id, []):
                    if edge_types and edge.type not in edge_types:
                        continue
                    target = edge.target
                    if target in visited:
                        continue
                    visited.add(target)
                    next_frontier.append(target)
                    node = self._nodes.get(target)
                    if node and (not node_types or node.type in node_types):
                        result.append(node)
            frontier = next_frontier
            if not frontier:
                break

        return result

    def search(
        self,
        keyword: str,
        node_types: list[NodeType] | None = None,
        limit: int = 10,
    ) -> list[GraphNode]:
        """关键词搜索节点。"""
        results: list[GraphNode] = []
        for node in self._nodes.values():
            if node_types and node.type not in node_types:
                continue
            if keyword.lower() in node.content.lower():
                results.append(node)
            if len(results) >= limit:
                break
        return results

    def get_neighbors(
        self,
        node_id: str,
        edge_types: list[EdgeType] | None = None,
        direction: str = "out",
    ) -> list[GraphNode]:
        """获取邻居节点。"""
        adj = self._adjacency if direction == "out" else self._reverse_adjacency
        neighbors: list[GraphNode] = []
        for edge in adj.get(node_id, []):
            if edge_types and edge.type not in edge_types:
                continue
            target_id = edge.target if direction == "out" else edge.source
            node = self._nodes.get(target_id)
            if node:
                neighbors.append(node)
        return neighbors

    def remove_node(self, id: str) -> None:
        """删除节点及其关联边。"""
        self._nodes.pop(id, None)
        self._edges = [e for e in self._edges if e.source != id and e.target != id]
        self._adjacency.pop(id, None)
        self._reverse_adjacency.pop(id, None)
        for adj in self._adjacency.values():
            adj[:] = [e for e in adj if e.target != id]
        for adj in self._reverse_adjacency.values():
            adj[:] = [e for e in adj if e.source != id]

    @property
    def node_count(self) -> int:
        return len(self._nodes)

    @property
    def edge_count(self) -> int:
        return len(self._edges)

    def stats(self) -> dict[str, Any]:
        """图统计信息。"""
        type_counts: dict[str, int] = defaultdict(int)
        for node in self._nodes.values():
            type_counts[node.type.value] += 1
        edge_type_counts: dict[str, int] = defaultdict(int)
        for edge in self._edges:
            edge_type_counts[edge.type.value] += 1
        return {
            "nodes": self.node_count,
            "edges": self.edge_count,
            "node_types": dict(type_counts),
            "edge_types": dict(edge_type_counts),
        }


__all__ = [
    "MemoryGraph",
    "GraphNode",
    "GraphEdge",
    "NodeType",
    "EdgeType",
]
