"""HypergraphStore — hypergraph-augmented retrieval (Hyper Extract inspired).

传统切片向量 RAG 把文档拆成独立片段，丢失跨片段的 N 元关系。本模块以
超图（hypergraph）补这一层：每篇文档（foraged 笔记 / 代码块 / 知识片段）
作为一个*超边*绑定多个实体（标识符、关键词、candidate_patterns），查询先
命中实体，再沿超图多跳扩展，从而保留跨文档关联。对应 Hyper Extract 的
Hyper-RAG 思路（Apache-2.0 可商用），此处为纯 Python 零依赖实现。

设计为对 ``Retriever`` 的可选增强，不改变其默认行为——通过
``retrieve_augmented`` 在向量/BM25 召回之后做超图提权融合。
"""

from __future__ import annotations

import copy
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# --- entity extraction -------------------------------------------------------
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")
_KEBAB_RE = re.compile(r"[a-z][a-z0-9]+(?:-[a-z0-9]+)+")
_CN_TERM_RE = re.compile(r"[\u4e00-\u9fff]{2,4}")

# 停用词（中英文极小集，避免噪声实体）
_STOPWORDS = {
    "的",
    "了",
    "和",
    "与",
    "及",
    "在",
    "是",
    "我",
    "你",
    "他",
    "它",
    "这",
    "那",
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "into",
    "your",
    "are",
    "use",
    "using",
    "based",
    "via",
    "when",
    "then",
}


@dataclass
class Hyperedge:
    """A hyperedge binds multiple entity nodes to one document."""

    id: str
    nodes: frozenset
    doc_id: str
    weight: float = 1.0
    metadata: dict = field(default_factory=dict)


class HypergraphStore:
    """In-memory hypergraph with optional JSON persistence. Zero-dependency."""

    def __init__(self, persist_path: str | None = None) -> None:
        self._nodes: dict[str, set] = {}  # entity -> set of edge ids
        self._edges: dict[str, Hyperedge] = {}
        self._doc_edges: dict[str, set] = {}  # doc_id -> set of edge ids
        self.persist_path = Path(persist_path) if persist_path else None
        if self.persist_path and self.persist_path.exists():
            self.load()

    # -- entity extraction ----------------------------------------------------
    @staticmethod
    def extract_entities(text: str) -> list[str]:
        """Lightweight entity extraction: kebab patterns, identifiers, CN terms."""
        if not text:
            return []
        entities: list[str] = []
        seen: set[str] = set()
        for m in _KEBAB_RE.findall(text):
            if m not in seen:
                seen.add(m)
                entities.append(m)
        for m in _IDENT_RE.findall(text):
            ml = m.lower()
            if ml in _STOPWORDS or len(ml) < 2:
                continue
            if ml not in seen:
                seen.add(ml)
                entities.append(ml)
        for m in _CN_TERM_RE.findall(text):
            if m in _STOPWORDS:
                continue
            if m not in seen:
                seen.add(m)
                entities.append(m)
        return entities

    # -- mutation -------------------------------------------------------------
    def add_document(
        self,
        doc_id: str,
        text: str | None = None,
        entities: list[str] | None = None,
        metadata: dict | None = None,
        weight: float = 1.0,
    ) -> str:
        """Index a document as a hyperedge over its entities."""
        ents = [e.lower() for e in (entities or self.extract_entities(text or ""))]
        ents = list(dict.fromkeys(ents))  # dedupe, preserve order
        edge_id = f"e:{doc_id}"
        self._edges[edge_id] = Hyperedge(
            id=edge_id,
            nodes=frozenset(ents),
            doc_id=doc_id,
            weight=weight,
            metadata=metadata or {},
        )
        for e in ents:
            self._nodes.setdefault(e, set()).add(edge_id)
        self._doc_edges.setdefault(doc_id, set()).add(edge_id)
        if self.persist_path:
            self.save()
        return edge_id

    def remove_document(self, doc_id: str) -> None:
        edge_ids = self._doc_edges.pop(doc_id, set())
        for eid in edge_ids:
            edge = self._edges.pop(eid, None)
            if edge is None:
                continue
            for node in edge.nodes:
                self._nodes.get(node, set()).discard(eid)
                if not self._nodes.get(node):
                    self._nodes.pop(node, None)
        if self.persist_path:
            self.save()

    # -- query ----------------------------------------------------------------
    def query(
        self,
        query: str,
        top_k: int = 5,
        hops: int = 1,
    ) -> list[tuple[str, float]]:
        """Return ``(doc_id, score)`` ranked by hypergraph relevance.

        Score = direct entity hits (1.0 each) + multi-hop neighbour edge hits
        (decaying 0.3 per hop). Preserves cross-document N-ary relations that
        flat chunk-vector retrieval loses.
        """
        q_entities = set(self.extract_entities(query))
        if not q_entities:
            return []

        edge_scores: dict[str, float] = {}
        for ent in q_entities:
            for eid in self._nodes.get(ent, ()):
                edge_scores[eid] = edge_scores.get(eid, 0.0) + 1.0

        # multi-hop expansion through shared entities
        seen_nodes = set(q_entities)
        frontier = set(q_entities)
        decay = 0.3
        for _ in range(max(0, hops)):
            next_frontier: set[str] = set()
            for ent in frontier:
                for eid in self._nodes.get(ent, ()):
                    edge = self._edges.get(eid)
                    if edge is None:
                        continue
                    for n in edge.nodes:
                        if n not in seen_nodes:
                            seen_nodes.add(n)
                            next_frontier.add(n)
            for ent in next_frontier:
                for eid in self._nodes.get(ent, ()):
                    edge_scores[eid] = edge_scores.get(eid, 0.0) + decay
            frontier = next_frontier
            decay *= 0.5

        doc_scores: dict[str, float] = {}
        for eid, s in edge_scores.items():
            edge = self._edges.get(eid)
            if edge is None:
                continue
            doc_scores[edge.doc_id] = doc_scores.get(edge.doc_id, 0.0) + s * edge.weight
        ranked = sorted(doc_scores.items(), key=lambda x: x[1], reverse=True)
        return ranked[:top_k]

    def expand(self, doc_id: str, hops: int = 1) -> list[str]:
        """Return other doc_ids connected to ``doc_id`` through the hypergraph."""
        connected: set[str] = set()
        frontier_docs = {doc_id}
        for _ in range(max(0, hops)):
            next_docs: set[str] = set()
            for d in frontier_docs:
                for eid in self._doc_edges.get(d, ()):
                    edge = self._edges.get(eid)
                    if edge is None:
                        continue
                    for node in edge.nodes:
                        for neid in self._nodes.get(node, ()):
                            nb = self._edges.get(neid)
                            if nb is not None and nb.doc_id != doc_id:
                                next_docs.add(nb.doc_id)
            for nd in next_docs:
                if nd not in connected:
                    connected.add(nd)
            frontier_docs = next_docs
        connected.discard(doc_id)
        return sorted(connected)

    # -- persistence ----------------------------------------------------------
    def save(self) -> None:
        if not self.persist_path:
            return
        data = {
            "edges": [
                {
                    "id": e.id,
                    "nodes": sorted(e.nodes),
                    "doc_id": e.doc_id,
                    "weight": e.weight,
                    "metadata": e.metadata,
                }
                for e in self._edges.values()
            ],
        }
        self.persist_path.parent.mkdir(parents=True, exist_ok=True)
        self.persist_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            "utf-8",
        )

    def load(self) -> None:
        if not self.persist_path or not self.persist_path.exists():
            return
        data = json.loads(self.persist_path.read_text("utf-8"))
        self._edges.clear()
        self._nodes.clear()
        self._doc_edges.clear()
        for ed in data.get("edges", []):
            nodes = frozenset(ed["nodes"])
            edge = Hyperedge(
                id=ed["id"],
                nodes=nodes,
                doc_id=ed["doc_id"],
                weight=ed.get("weight", 1.0),
                metadata=ed.get("metadata", {}),
            )
            self._edges[edge.id] = edge
            for n in nodes:
                self._nodes.setdefault(n, set()).add(edge.id)
            self._doc_edges.setdefault(edge.doc_id, set()).add(edge.id)


def retrieve_augmented(
    base_chunks: list,
    hypergraph: HypergraphStore,
    query: str,
    top_k: int | None = None,
    boost: float = 0.15,
) -> list:
    """Re-rank base retrieval chunks by hypergraph doc hits.

    ``base_chunks`` are objects whose ``.metadata`` carries ``doc_id`` (or whose
    ``.id`` matches a hypergraph doc_id). Chunks whose doc is hypergraph-relevant
    get ``boost`` added to their ``.score``. Returns a new list (shallow copies,
    does not mutate inputs).
    """
    hits = {doc_id for doc_id, _ in hypergraph.query(query, top_k=top_k or 50)}
    if not hits:
        return list(base_chunks)
    reranked: list = []
    for chk in base_chunks:
        meta = getattr(chk, "metadata", None) or {}
        doc_id = meta.get("doc_id") or getattr(chk, "id", None)
        base_score = getattr(chk, "score", 0.0) or 0.0
        new = copy.copy(chk)
        new.score = base_score + (boost if doc_id in hits else 0.0)
        reranked.append(new)
    reranked.sort(key=lambda c: getattr(c, "score", 0.0), reverse=True)
    return reranked
