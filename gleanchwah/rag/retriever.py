"""Retriever — hybrid retrieval engine.

Combines:
1. Dense retrieval (vector similarity via Chroma)
2. Sparse retrieval (BM25 keyword matching)
3. Cross-encoder re-ranking (for top-N fusion)

Configurable: pure vector, pure BM25, or hybrid (default).
"""

from __future__ import annotations

import logging
import time
from typing import Any

from gleanchwah.rag.embedder import Embedder
from gleanchwah.rag.hypergraph import HypergraphStore, retrieve_augmented
from gleanchwah.rag.rerank import LexicalReranker
from gleanchwah.rag.types import Chunk, RetrievalResult
from gleanchwah.rag.vector_store import VectorStore

logger = logging.getLogger(__name__)


class Retriever:
    """Hybrid retriever with re-ranking.

    Args:
        vector_store: VectorStore instance.
        embedder: Embedder instance.
        use_hybrid: Enable hybrid (vector + BM25) search.
        top_k: Default top-K results.
        rerank: Enable cross-encoder re-ranking.
    """

    def __init__(
        self,
        vector_store: VectorStore | None = None,
        embedder: Embedder | None = None,
        use_hybrid: bool = True,
        top_k: int = 5,
        rerank: bool = True,
        hypergraph: HypergraphStore | None = None,
    ) -> None:
        self.vs = vector_store or VectorStore()
        self.embedder = embedder or Embedder()
        self.use_hybrid = use_hybrid
        self.top_k = top_k
        self.rerank = rerank
        self.hypergraph = hypergraph
        self._bm25_index: dict[str, Any] = {}

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        collection: str | None = None,
        where: dict[str, Any] | None = None,
    ) -> RetrievalResult:
        """Run hybrid retrieval pipeline.

        Args:
            query: Search query.
            top_k: Number of results (default: self.top_k).
            collection: Knowledge base name.
            where: Metadata filter.

        Returns:
            RetrievalResult with ranked chunks.
        """
        start = time.monotonic()
        k = top_k or self.top_k

        # 1. Dense retrieval (vector search)
        query_vec = self.embedder.embed(query)
        vector_chunks = self.vs.search(
            query_vec,
            top_k=k * 2,
            collection=collection,
            where=where,
        )

        # 2. Sparse retrieval (BM25)
        bm25_chunks: list[Chunk] = []
        if self.use_hybrid:
            bm25_chunks = self._bm25_search(query, collection=collection, top_k=k * 2)

        # 3. Fusion (Reciprocal Rank Fusion)
        fused = self._rrf_fusion(vector_chunks, bm25_chunks, k=k * 2)

        # 4. Re-ranking
        if self.rerank and fused:
            fused = self._rerank(query, fused)
            fused = fused[:k]
        else:
            fused = fused[:k]

        # 5. Optional hypergraph augmentation (Hyper Extract inspired)
        if self.hypergraph is not None:
            fused = retrieve_augmented(
                fused,
                self.hypergraph,
                query,
                top_k=k,
                boost=0.15,
            )

        duration = (time.monotonic() - start) * 1000

        return RetrievalResult(
            chunks=fused,
            query=query,
            total_time_ms=duration,
            method="hybrid" if self.use_hybrid else "vector",
        )

    def retrieve_vector_only(
        self,
        query: str,
        top_k: int | None = None,
        collection: str | None = None,
    ) -> RetrievalResult:
        """Pure vector search."""
        start = time.monotonic()
        query_vec = self.embedder.embed(query)
        chunks = self.vs.search(
            query_vec,
            top_k=top_k or self.top_k,
            collection=collection,
        )
        duration = (time.monotonic() - start) * 1000
        return RetrievalResult(
            chunks=chunks,
            query=query,
            total_time_ms=duration,
            method="vector",
        )

    def build_bm25_index(self, collection: str | None = None) -> None:
        """Build or rebuild BM25 index for a collection."""
        try:
            import rank_bm25

            # Fetch all documents from the collection
            col_name = collection or self.vs.collection_name
            col = self.vs.client.get_collection(col_name)
            all_data = col.get(include=["documents", "metadatas"])

            docs = all_data.get("documents", []) or []
            ids = all_data.get("ids", []) or []
            metas = all_data.get("metadatas", []) or []

            if not docs:
                self._bm25_index[col_name] = {"bm25": None, "ids": [], "metas": []}
                return

            tokenized = [self._tokenize(d) for d in docs]
            bm25 = rank_bm25.BM25Okapi(tokenized)

            self._bm25_index[col_name] = {
                "bm25": bm25,
                "ids": ids,
                "metas": metas,
                "docs": docs,
            }
            logger.info(
                "BM25 index built for '%s': %d docs",
                col_name,
                len(docs),
            )
        except Exception as e:
            logger.warning("BM25 index build failed: %s", e)

    def _bm25_search(
        self,
        query: str,
        collection: str | None = None,
        top_k: int = 5,
    ) -> list[Chunk]:
        """Search using BM25."""
        col_name = collection or self.vs.collection_name

        # Lazy-build index if needed
        if col_name not in self._bm25_index:
            self.build_bm25_index(collection)

        index = self._bm25_index.get(col_name)
        if not index or index["bm25"] is None:
            return []

        try:
            tokenized_query = self._tokenize(query)
            scores = index["bm25"].get_scores(tokenized_query)
        except Exception as e:
            logger.warning("BM25 search failed: %s", e)
            return []

        # Get top-K indices
        scored = sorted(
            enumerate(scores),
            key=lambda x: x[1],
            reverse=True,
        )[:top_k]

        chunks: list[Chunk] = []
        for idx, score in scored:
            if score <= 0:
                continue
            chunks.append(
                Chunk(
                    id=index["ids"][idx],
                    text=index["docs"][idx],
                    metadata=index["metas"][idx] if len(index["metas"]) > idx else {},
                    score=float(score),
                )
            )

        return chunks

    def _rrf_fusion(
        self,
        vector_chunks: list[Chunk],
        bm25_chunks: list[Chunk],
        k: int = 60,
        rrf_constant: int = 60,
    ) -> list[Chunk]:
        """Reciprocal Rank Fusion for merging two ranked lists."""
        if not bm25_chunks:
            return vector_chunks

        rrf_scores: dict[str, float] = {}
        chunk_map: dict[str, Chunk] = {}

        # Vector ranks
        for rank, chk in enumerate(vector_chunks):
            rrf_scores[chk.id] = rrf_scores.get(chk.id, 0) + 1 / (rank + rrf_constant)
            chunk_map[chk.id] = chk

        # BM25 ranks
        for rank, chk in enumerate(bm25_chunks):
            rrf_scores[chk.id] = rrf_scores.get(chk.id, 0) + 1 / (rank + rrf_constant)
            chunk_map[chk.id] = chk

        # Sort by RRF score
        sorted_ids = sorted(rrf_scores, key=lambda x: rrf_scores[x], reverse=True)

        result: list[Chunk] = []
        for cid in sorted_ids:
            chk = chunk_map[cid]
            chk.score = rrf_scores[cid]
            result.append(chk)
            if len(result) >= k:
                break

        return result

    def _rerank(self, query: str, chunks: list[Chunk]) -> list[Chunk]:
        """Re-rank using cross-encoder."""
        if not chunks:
            return chunks

        try:
            from sentence_transformers import CrossEncoder

            model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-4-v2")
            pairs = [(query, c.text[:512]) for c in chunks]
            scores = model.predict(pairs)

            for i, chk in enumerate(chunks):
                chk.score = float(scores[i])

            chunks.sort(key=lambda c: c.score, reverse=True)
        except Exception as e:
            logger.debug("Cross-encoder rerank unavailable (%s); using lexical rerank", e)
            chunks = LexicalReranker().rerank(query, chunks)

        return chunks

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        """Simple tokenizer for Chinese + English text."""
        import re

        # Split Chinese characters individually, keep English words intact
        tokens: list[str] = []
        for char in text:
            if "\u4e00" <= char <= "\u9fff":
                tokens.append(char)
            elif char.isalnum():
                tokens.append(char.lower())
        # Also add bigrams for Chinese
        chinese = re.findall(r"[\u4e00-\u9fff]+", text)
        for cw in chinese:
            if len(cw) > 1:
                tokens.extend([cw, cw[:2], cw[-2:]])
        return tokens
