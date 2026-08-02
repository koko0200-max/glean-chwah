"""typed_graph_memory — 类型化多模态图记忆.

融合 ABot-AgentOS「Universal Multi-modal Graph Memory」核心能力：
将经验组织为带明确类型和关系的图结构，支持混合图检索与可溯源回答。

节点类型 (NodeType):
    - source_container: 来源容器（文件/会话/任务）
    - evidence_unit: 证据单元（图片/数据/引用）
    - entity: 实体（人/物/概念）
    - place: 地点
    - session: 会话/任务
    - semantic_event: 语义事件

边类型 (EdgeRelation):
    - TEMPORAL: 时序关系 (A 发生于 B 之前/之后)
    - CONTAINS: 包含关系 (A 包含 B)
    - OBSERVES: 观察关系 (A 观察到 B)
    - LOCATED_AT: 位置关系 (A 位于 B)
    - IDENTIFIES: 身份关系 (A 标识为 B)
    - INTERACTS_WITH: 交互关系 (A 与 B 交互)
    - SOURCE_OF: 来源关系 (A 是 B 的来源)

每个节点携带 schema_version / source_ref / time_ref / evidence_summary /
confidence / provenance，便于完整溯源。

Usage::

    mem = TypedGraphMemory()
    n1 = mem.add_node(NodeType.SESSION, "task-1", schema_version="1.0")
    n2 = mem.add_node(NodeType.ENTITY, "user-alice", evidence_summary="Alice 是项目所有者")
    mem.add_edge(n1.id, n2.id, EdgeRelation.IDENTIFIES, confidence=0.95)
    results = mem.query("项目所有者", top_k=5)
    subgraph = mem.get_subgraph(n1.id, depth=2)
"""

from __future__ import annotations

import json
import logging
import math
import re
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)


class NodeType(StrEnum):
    """节点类型."""

    SOURCE_CONTAINER = "source_container"  # 来源容器
    EVIDENCE_UNIT = "evidence_unit"  # 证据单元
    ENTITY = "entity"  # 实体
    PLACE = "place"  # 地点
    SESSION = "session"  # 会话
    SEMANTIC_EVENT = "semantic_event"  # 语义事件


class EdgeRelation(StrEnum):
    """边类型."""

    TEMPORAL = "temporal"  # 时序
    CONTAINS = "contains"  # 包含
    OBSERVES = "observes"  # 观察
    LOCATED_AT = "located_at"  # 位置
    IDENTIFIES = "identifies"  # 身份
    INTERACTS_WITH = "interacts_with"  # 交互
    SOURCE_OF = "source_of"  # 来源


@dataclass
class MemoryNode:
    """类型化记忆节点."""

    id: str
    type: NodeType
    name: str
    content: str = ""
    schema_version: str = "1.0"
    source_ref: str = ""
    time_ref: str = ""
    evidence_summary: str = ""
    confidence: float = 1.0
    provenance: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value,
            "name": self.name,
            "content": self.content,
            "schema_version": self.schema_version,
            "source_ref": self.source_ref,
            "time_ref": self.time_ref,
            "evidence_summary": self.evidence_summary,
            "confidence": self.confidence,
            "provenance": self.provenance,
            "metadata": self.metadata,
            "created_at": self.created_at,
        }


@dataclass
class MemoryEdge:
    """类型化记忆边."""

    id: str
    source_id: str
    target_id: str
    relation: EdgeRelation
    confidence: float = 1.0
    bidirectional: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation": self.relation.value,
            "confidence": self.confidence,
            "bidirectional": self.bidirectional,
            "metadata": self.metadata,
            "created_at": self.created_at,
        }


@dataclass
class RetrievalResult:
    """检索结果 - 含检索轨迹, 可溯源."""

    node: MemoryNode
    relevance_score: float
    matched_signals: dict[str, float] = field(default_factory=dict)


@dataclass
class SubGraph:
    """子图 (从种子节点扩展出的局部证据子图)."""

    seed_ids: list[str]
    nodes: list[MemoryNode]
    edges: list[MemoryEdge]
    depth: int
    retrieval_trace: list[str] = field(default_factory=list)


class TypedGraphMemory:
    """类型化图记忆管理器.

    节点+边构成图, 支持:
    1. 节点添加/查询 (按类型/内容/元数据)
    2. 边添加 (类型化)
    3. 混合检索 (语义相似度 + 词法匹配 + 元数据过滤)
    4. 子图扩展 (从种子沿类型化边扩展)
    5. 可溯源 (每个节点/边携带 provenance)
    """

    def __init__(self) -> None:
        self._nodes: dict[str, MemoryNode] = {}
        self._edges: dict[str, MemoryEdge] = {}
        # 邻接表 (用于子图扩展)
        self._outgoing: dict[str, list[str]] = {}  # node_id -> [edge_id]
        self._incoming: dict[str, list[str]] = {}
        # 节点索引
        self._by_type: dict[NodeType, set[str]] = {}
        self._name_index: dict[str, set[str]] = {}  # 分词 -> {node_ids}

    # ── 节点管理 ──────────────────────────────────────────────────────

    def add_node(
        self,
        node_type: NodeType | str,
        name: str,
        content: str = "",
        schema_version: str = "1.0",
        source_ref: str = "",
        time_ref: str = "",
        evidence_summary: str = "",
        confidence: float = 1.0,
        provenance: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> MemoryNode:
        if isinstance(node_type, str):
            node_type = NodeType(node_type)

        node = MemoryNode(
            id=f"n-{uuid.uuid4().hex[:8]}",
            type=node_type,
            name=name,
            content=content,
            schema_version=schema_version,
            source_ref=source_ref,
            time_ref=time_ref,
            evidence_summary=evidence_summary,
            confidence=max(0.0, min(1.0, confidence)),
            provenance=provenance,
            metadata=metadata or {},
            created_at=datetime.now().isoformat(),
        )
        self._nodes[node.id] = node
        self._by_type.setdefault(node.type, set()).add(node.id)
        # 索引名称分词
        for token in self._tokenize(name):
            self._name_index.setdefault(token, set()).add(node.id)
        return node

    def get_node(self, node_id: str) -> MemoryNode | None:
        return self._nodes.get(node_id)

    def get_nodes_by_type(self, node_type: NodeType | str) -> list[MemoryNode]:
        if isinstance(node_type, str):
            node_type = NodeType(node_type)
        return [self._nodes[nid] for nid in self._by_type.get(node_type, set())]

    # ── 边管理 ────────────────────────────────────────────────────────

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        relation: EdgeRelation | str,
        confidence: float = 1.0,
        bidirectional: bool = False,
        metadata: dict[str, Any] | None = None,
    ) -> MemoryEdge | None:
        if source_id not in self._nodes or target_id not in self._nodes:
            logger.warning("Cannot add edge: source/target node missing")
            return None
        if isinstance(relation, str):
            relation = EdgeRelation(relation)

        edge = MemoryEdge(
            id=f"e-{uuid.uuid4().hex[:8]}",
            source_id=source_id,
            target_id=target_id,
            relation=relation,
            confidence=max(0.0, min(1.0, confidence)),
            bidirectional=bidirectional,
            metadata=metadata or {},
            created_at=datetime.now().isoformat(),
        )
        self._edges[edge.id] = edge
        self._outgoing.setdefault(source_id, []).append(edge.id)
        self._incoming.setdefault(target_id, []).append(edge.id)
        if bidirectional:
            self._outgoing.setdefault(target_id, []).append(edge.id)
            self._incoming.setdefault(source_id, []).append(edge.id)
        return edge

    def get_edges_of(self, node_id: str) -> list[MemoryEdge]:
        outgoing = [self._edges[eid] for eid in self._outgoing.get(node_id, [])]
        incoming = [self._edges[eid] for eid in self._incoming.get(node_id, [])]
        return outgoing + incoming

    # ── 混合检索 (Hybrid Retrieval) ───────────────────────────────────

    def query(
        self,
        query_text: str,
        top_k: int = 5,
        node_types: list[NodeType] | None = None,
        min_confidence: float = 0.0,
        semantic_weight: float = 0.5,
        lexical_weight: float = 0.3,
        metadata_weight: float = 0.2,
    ) -> list[RetrievalResult]:
        """混合检索: 语义相似度 + 词法匹配 + 元数据.

        简化实现:
        - 语义相似度: 基于词袋的余弦相似度 (实际可替换为向量嵌入)
        - 词法匹配: 查询token与节点名称分词的交集率
        - 元数据: 节点元数据中的关键词匹配
        """
        if not self._nodes:
            return []

        query_tokens = set(self._tokenize(query_text))
        results: list[RetrievalResult] = []

        for node in self._nodes.values():
            if node.confidence < min_confidence:
                continue
            if node_types and node.type not in node_types:
                continue

            # 1. 词法匹配
            node_tokens = set(self._tokenize(node.name + " " + node.content))
            lexical = (
                len(query_tokens & node_tokens) / len(query_tokens | node_tokens)
                if query_tokens | node_tokens
                else 0.0
            )

            # 2. 语义相似度 (简化为词袋余弦)
            semantic = self._cosine_similarity(query_tokens, node_tokens)

            # 3. 元数据匹配
            meta_text = json.dumps(node.metadata, ensure_ascii=False)
            meta_tokens = set(self._tokenize(meta_text))
            metadata_score = (
                len(query_tokens & meta_tokens) / len(query_tokens | meta_tokens)
                if query_tokens | meta_tokens
                else 0.0
            )

            relevance = (
                semantic * semantic_weight
                + lexical * lexical_weight
                + metadata_score * metadata_weight
            ) * node.confidence

            results.append(
                RetrievalResult(
                    node=node,
                    relevance_score=relevance,
                    matched_signals={
                        "semantic": semantic,
                        "lexical": lexical,
                        "metadata": metadata_score,
                        "confidence": node.confidence,
                    },
                )
            )

        results.sort(key=lambda r: r.relevance_score, reverse=True)
        return results[:top_k]

    def _tokenize(self, text: str) -> list[str]:
        """分词: 简化的中文+英文混合分词."""
        # 英文按空格, 中文按字符
        text = text.lower()
        tokens: list[str] = []
        # 英文/数字词
        for m in re.findall(r"[a-z0-9]+", text):
            tokens.append(m)
        # 中文字符 (bigram, 提升匹配率)
        chinese_chars = re.findall(r"[\u4e00-\u9fff]", text)
        for i in range(len(chinese_chars) - 1):
            tokens.append("".join(chinese_chars[i : i + 2]))
        tokens.extend(chinese_chars)
        return [t for t in tokens if len(t) >= 1]

    def _cosine_similarity(
        self, a: set[str], b: set[str]
    ) -> float:
        if not a or not b:
            return 0.0
        intersection = len(a & b)
        norm_a = math.sqrt(len(a))
        norm_b = math.sqrt(len(b))
        return intersection / (norm_a * norm_b) if norm_a and norm_b else 0.0

    # ── 子图扩展 ──────────────────────────────────────────────────────

    def get_subgraph(
        self,
        seed_ids: str | list[str],
        depth: int = 2,
        relation_filter: list[EdgeRelation] | None = None,
        min_confidence: float = 0.0,
    ) -> SubGraph:
        """从种子节点沿类型化边扩展, 形成局部证据子图."""
        if isinstance(seed_ids, str):
            seed_ids = [seed_ids]
        seed_ids = [sid for sid in seed_ids if sid in self._nodes]
        if not seed_ids:
            return SubGraph(seed_ids=[], nodes=[], edges=[], depth=depth)

        visited_nodes: dict[str, MemoryNode] = {}
        visited_edges: dict[str, MemoryEdge] = {}
        frontier: set[str] = set(seed_ids)
        trace = [f"seeds: {seed_ids}"]

        for d in range(depth):
            next_frontier: set[str] = set()
            for nid in frontier:
                if nid in visited_nodes:
                    continue
                node = self._nodes.get(nid)
                if not node:
                    continue
                visited_nodes[nid] = node
                for edge in self.get_edges_of(nid):
                    if edge.id in visited_edges:
                        continue
                    if edge.confidence < min_confidence:
                        continue
                    if relation_filter and edge.relation not in relation_filter:
                        continue
                    visited_edges[edge.id] = edge
                    # 扩展到另一端
                    other_id = (
                        edge.target_id if edge.source_id == nid else edge.source_id
                    )
                    if other_id not in visited_nodes:
                        next_frontier.add(other_id)
            trace.append(f"depth {d + 1}: {len(next_frontier)} new nodes")
            frontier = next_frontier
            if not frontier:
                break

        return SubGraph(
            seed_ids=list(seed_ids),
            nodes=list(visited_nodes.values()),
            edges=list(visited_edges.values()),
            depth=depth,
            retrieval_trace=trace,
        )

    # ── 统计 ──────────────────────────────────────────────────────────

    def stats(self) -> dict[str, Any]:
        type_counts = {nt.value: len(ids) for nt, ids in self._by_type.items()}
        rel_counts: Counter = Counter()
        for edge in self._edges.values():
            rel_counts[edge.relation.value] += 1
        return {
            "total_nodes": len(self._nodes),
            "total_edges": len(self._edges),
            "by_type": type_counts,
            "by_relation": dict(rel_counts),
        }

    def to_json(self) -> str:
        return json.dumps(
            {
                "nodes": [n.to_dict() for n in self._nodes.values()],
                "edges": [e.to_dict() for e in self._edges.values()],
                "stats": self.stats(),
            },
            ensure_ascii=False,
            indent=2,
        )

    def clear(self) -> None:
        self._nodes.clear()
        self._edges.clear()
        self._outgoing.clear()
        self._incoming.clear()
        self._by_type.clear()
        self._name_index.clear()


# ── Skill Meta ────────────────────────────────────────────────────────────


skill_meta = {
    "name": "typed_graph_memory",
    "description": "类型化多模态图记忆：融合ABot-AgentOS核心能力。将经验组织为带类型和关系的图结构（6种节点类型+7种边关系），支持混合图检索（语义+词法+元数据），子图沿类型化边扩展，每个节点携带schema_version/source_ref/evidence_summary/confidence/provenance完整溯源。",
    "category": "memory",
    "version": "0.1.0",
}


async def execute(args: dict, context: dict) -> str:
    """运行类型化图记忆Skill.

    Args:
        args: {action: add_node|add_edge|query|get_subgraph|stats|to_json, ...}
        context: Skill context.
    """
    mem: TypedGraphMemory | None = context.get("typed_graph_memory")
    if mem is None:
        mem = TypedGraphMemory()
        context["typed_graph_memory"] = mem

    action = args.get("action", "query")

    if action == "add_node":
        node = mem.add_node(
            args["node_type"],
            args["name"],
            args.get("content", ""),
            args.get("schema_version", "1.0"),
            args.get("source_ref", ""),
            args.get("time_ref", ""),
            args.get("evidence_summary", ""),
            args.get("confidence", 1.0),
            args.get("provenance", ""),
            args.get("metadata"),
        )
        return json.dumps({"node_id": node.id, "type": node.type.value}, ensure_ascii=False)

    if action == "add_edge":
        edge = mem.add_edge(
            args["source_id"],
            args["target_id"],
            args["relation"],
            args.get("confidence", 1.0),
            args.get("bidirectional", False),
            args.get("metadata"),
        )
        if edge is None:
            return json.dumps({"error": "source/target node missing"})
        return json.dumps({"edge_id": edge.id, "relation": edge.relation.value}, ensure_ascii=False)

    if action == "query":
        node_types = None
        if "node_types" in args:
            node_types = [NodeType(t) for t in args["node_types"]]
        results = mem.query(
            args.get("query", ""),
            args.get("top_k", 5),
            node_types,
            args.get("min_confidence", 0.0),
        )
        return json.dumps(
            {
                "results": [
                    {
                        "node": r.node.to_dict(),
                        "score": r.relevance_score,
                        "signals": r.matched_signals,
                    }
                    for r in results
                ]
            },
            ensure_ascii=False,
        )

    if action == "get_subgraph":
        subgraph = mem.get_subgraph(
            args["seed_ids"],
            args.get("depth", 2),
            [EdgeRelation(r) for r in args.get("relation_filter", [])] or None,
            args.get("min_confidence", 0.0),
        )
        return json.dumps(
            {
                "seed_ids": subgraph.seed_ids,
                "nodes": [n.to_dict() for n in subgraph.nodes],
                "edges": [e.to_dict() for e in subgraph.edges],
                "depth": subgraph.depth,
                "retrieval_trace": subgraph.retrieval_trace,
            },
            ensure_ascii=False,
        )

    if action == "stats":
        return json.dumps(mem.stats(), ensure_ascii=False)

    if action == "to_json":
        return mem.to_json()

    return json.dumps({"error": f"Unknown action: {action}"})