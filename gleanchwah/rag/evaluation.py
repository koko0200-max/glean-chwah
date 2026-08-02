"""Retrieval quality evaluation (§5.4).

Pure, dependency-free metrics so retrieval quality is *measurable* rather
than hand-waved.  Supports Recall@k, Precision@k, MRR and nDCG@k, plus a
:class:`RetrievalEvaluator` that runs a labelled eval set through any
``retrieve_fn(query) -> list[str]`` (chunk ids) and returns an
:class:`EvalReport`.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field


def recall_at_k(relevant: set[str], retrieved: Sequence[str], k: int) -> float:
    """Fraction of relevant docs found within the top-k retrieved."""
    if not relevant:
        return 0.0
    top = retrieved[:k]
    hits = sum(1 for r in top if r in relevant)
    return hits / len(relevant)


def precision_at_k(relevant: set[str], retrieved: Sequence[str], k: int) -> float:
    """Fraction of top-k retrieved docs that are relevant."""
    top = retrieved[:k]
    if not top:
        return 0.0
    hits = sum(1 for r in top if r in relevant)
    return hits / len(top)


def mrr(relevant: set[str], retrieved: Sequence[str]) -> float:
    """Reciprocal rank of the first relevant item (0.0 if none)."""
    for i, r in enumerate(retrieved):
        if r in relevant:
            return 1.0 / (i + 1)
    return 0.0


def ndcg_at_k(relevant: set[str], retrieved: Sequence[str], k: int) -> float:
    """Normalised Discounted Cumulative Gain at k."""

    def _dcg(gains: list[float]) -> float:
        return sum(g / math.log2(i + 2) for i, g in enumerate(gains))

    top = retrieved[:k]
    gains = [1.0 if r in relevant else 0.0 for r in top]
    ideal = [1.0] * min(len(relevant), k)
    denom = _dcg(ideal)
    return _dcg(gains) / denom if denom > 0 else 0.0


@dataclass
class EvalQuery:
    """A single labelled query: the query text and its relevant chunk ids."""

    query: str
    relevant_ids: set[str]


@dataclass
class EvalReport:
    """Aggregate retrieval-quality report across an eval set."""

    num_queries: int = 0
    recall_at_k: dict[int, float] = field(default_factory=dict)
    precision_at_k: dict[int, float] = field(default_factory=dict)
    mrr: float = 0.0
    ndcg_at_k: dict[int, float] = field(default_factory=dict)


class RetrievalEvaluator:
    """Run a labelled eval set through a ``retrieve_fn`` and score it."""

    def __init__(self, retrieve_fn: Callable[[str], Sequence[str]]) -> None:
        self.retrieve_fn = retrieve_fn

    def run(
        self,
        eval_set: Sequence[EvalQuery],
        ks: Sequence[int] = (1, 3, 5, 10),
    ) -> EvalReport:
        report = EvalReport(num_queries=len(eval_set))
        if not eval_set:
            return report
        for q in eval_set:
            retrieved = list(self.retrieve_fn(q.query))
            for k in ks:
                report.recall_at_k[k] = report.recall_at_k.get(k, 0.0) + recall_at_k(
                    q.relevant_ids,
                    retrieved,
                    k,
                )
                report.precision_at_k[k] = report.precision_at_k.get(k, 0.0) + precision_at_k(
                    q.relevant_ids,
                    retrieved,
                    k,
                )
                report.ndcg_at_k[k] = report.ndcg_at_k.get(k, 0.0) + ndcg_at_k(
                    q.relevant_ids,
                    retrieved,
                    k,
                )
            report.mrr += mrr(q.relevant_ids, retrieved)
        n = len(eval_set)
        report.mrr /= n
        for k in ks:
            report.recall_at_k[k] /= n
            report.precision_at_k[k] /= n
            report.ndcg_at_k[k] /= n
        return report
