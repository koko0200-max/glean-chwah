"""Regression tests for RAG retrieval evaluation + lexical rerank (§5.4)."""

import pytest

from gleanchwah.rag.evaluation import (
    EvalQuery,
    RetrievalEvaluator,
    mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
from gleanchwah.rag.rerank import LexicalReranker
from gleanchwah.rag.types import Chunk


def test_recall_at_k():
    rel = {"a", "b", "c"}
    assert recall_at_k(rel, ["a", "x", "b"], 3) == pytest.approx(2 / 3)
    assert recall_at_k(rel, ["a"], 1) == pytest.approx(1 / 3)
    assert recall_at_k(set(), ["a"], 3) == 0.0


def test_precision_at_k():
    rel = {"a", "b"}
    assert precision_at_k(rel, ["a", "x", "b"], 3) == pytest.approx(2 / 3)
    assert precision_at_k(rel, [], 3) == 0.0


def test_mrr():
    rel = {"a"}
    assert mrr(rel, ["x", "a", "b"]) == pytest.approx(1 / 2)
    assert mrr(rel, ["x", "y"]) == 0.0


def test_ndcg_at_k_perfect():
    rel = {"a", "b"}
    assert ndcg_at_k(rel, ["a", "b", "c"], 3) == pytest.approx(1.0)
    assert ndcg_at_k(rel, ["c", "a", "b"], 3) < 1.0


def test_retrieval_evaluator_mean():
    eval_set = [
        EvalQuery(query="q1", relevant_ids={"a", "b"}),
        EvalQuery(query="q2", relevant_ids={"c"}),
    ]

    def retrieve_fn(q: str) -> list[str]:
        return {"q1": ["a", "b", "x"], "q2": ["x", "c"]}[q]

    report = RetrievalEvaluator(retrieve_fn).run(eval_set, ks=(1, 2))
    assert report.num_queries == 2
    # q1 recall@1 = 1/2, q2 recall@1 = 0 -> mean 0.25
    assert report.recall_at_k[1] == pytest.approx(0.25)
    # q1 recall@2 = 1, q2 recall@2 = 1 -> mean 1.0
    assert report.recall_at_k[2] == pytest.approx(1.0)
    # MRR: q1 rank1=1.0, q2 rank2=0.5 -> mean 0.75
    assert report.mrr == pytest.approx(0.75)


def test_lexical_rerank_prefers_overlap():
    chunks = [
        Chunk(id="1", text="the cat sat on the mat", score=0.1),
        Chunk(id="2", text="supply chain shortage in guangdong base", score=0.1),
    ]
    reranked = LexicalReranker().rerank("guangdong supply shortage", chunks)
    assert reranked[0].id == "2"


def test_lexical_rerank_empty():
    assert LexicalReranker().rerank("q", []) == []
