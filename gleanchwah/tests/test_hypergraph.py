"""Offline tests for the hypergraph-augmented retrieval layer (Hyper Extract inspired).

Pure-Python, zero-dependency — does NOT import chroma / sentence_transformers /
rank_bm25, so it runs in sandboxes where those heavy deps are unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass

from gleanchwah.rag.hypergraph import HypergraphStore, retrieve_augmented


@dataclass
class FakeChunk:
    id: str
    text: str
    score: float
    metadata: dict


def test_extract_entities():
    ents = HypergraphStore.extract_entities(
        "Use hypergraph-rag with code-context-graph for retry patterns",
    )
    assert "hypergraph-rag" in ents
    assert "code-context-graph" in ents
    assert "retry" in ents
    # stopwords filtered
    assert "the" not in ents


def test_add_and_query_direct():
    hg = HypergraphStore()
    hg.add_document("d1", text="hypergraph rag replaces chunk vector retrieval")
    hg.add_document("d2", text="code context graph builds tree-sitter index")
    res = hg.query("hypergraph rag", top_k=3)
    assert res, "expected at least one hit"
    assert res[0][0] == "d1"


def test_multi_hop_expand():
    hg = HypergraphStore()
    # d1 and d2 share "retry"; d2 and d3 share "python" -> d1 ~ d3 via 2 hops
    hg.add_document("d1", text="retry pattern in python")
    hg.add_document("d2", text="retry pattern circuit breaker")
    hg.add_document("d3", text="python decorator for caching")
    expanded = hg.expand("d1", hops=2)
    assert "d3" in expanded, "d1 should reach d3 through shared retry->python"


def test_query_multihop():
    hg = HypergraphStore()
    hg.add_document("d1", text="retry pattern in python")
    hg.add_document("d2", text="retry pattern circuit breaker")
    hg.add_document("d3", text="python decorator caching")
    res = hg.query("retry", top_k=5, hops=2)
    ids = [d for d, _ in res]
    assert "d1" in ids and "d2" in ids and "d3" in ids


def test_persist_roundtrip(tmp_path):
    p = tmp_path / "hg.json"
    hg = HypergraphStore(persist_path=str(p))
    hg.add_document("d1", text="hypergraph rag cross document relation")
    hg.save()
    assert p.exists()
    hg2 = HypergraphStore(persist_path=str(p))
    assert "d1" in hg2._doc_edges
    res = hg2.query("hypergraph", top_k=3)
    assert res and res[0][0] == "d1"


def test_remove_document():
    hg = HypergraphStore()
    hg.add_document("d1", text="shared token alpha")
    hg.add_document("d2", text="shared token beta")
    hg.remove_document("d1")
    assert "d1" not in hg._doc_edges
    # node 'shared' should still be present (d2 keeps it)
    assert "shared" in hg._nodes
    res = hg.query("shared", top_k=5)
    assert all(d != "d1" for d, _ in res)


def test_retrieve_augmented_boost():
    hg = HypergraphStore()
    hg.add_document("docA", text="hypergraph rag retrieval")
    hg.add_document("docB", text="unrelated topic about cooking pasta")
    chunks = [
        FakeChunk("c1", "x", 0.85, {"doc_id": "docA"}),
        FakeChunk("c2", "y", 0.9, {"doc_id": "docB"}),
    ]
    out = retrieve_augmented(chunks, hg, "hypergraph rag", boost=0.15)
    # docA's chunk (boosted) overtakes docB: 0.85 + 0.15 = 1.0 > 0.9
    assert out[0].id == "c1"
    assert out[0].score == 1.0
    # inputs not mutated
    assert chunks[0].score == 0.85
    assert chunks[1].score == 0.9
