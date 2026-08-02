"""KBManager — Knowledge base lifecycle management.

Combines chunking, embedding, and vector storage into a
unified API for creating, querying, and managing knowledge bases.

When chromadb is installed → uses VectorStore (cosine similarity).
When chromadb is NOT installed → falls back to FTS5VectorStore (keyword
search via SQLite FTS5).  No crash, no 500 — just graceful degradation.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from gleanchwah.document import DocParser
from gleanchwah.rag.embedder import Embedder
from gleanchwah.rag.splitter import TextSplitter
from gleanchwah.rag.types import KBConfig, KnowledgeBase, RetrievalResult, SplitOptions

logger = logging.getLogger(__name__)

# ── Chroma availability ────────────────────────────────────────────────────


def _chroma_available() -> bool:
    try:
        import chromadb  # noqa: F401

        return True
    except ImportError:
        return False


CHROMA_OK = _chroma_available()

if CHROMA_OK:
    from gleanchwah.rag.vector_store import VectorStore as _Store

    logger.info("RAG: chromadb detected — using vector similarity search")
else:
    from gleanchwah.rag.fts5_store import FTS5VectorStore as _Store  # type: ignore[assignment]

    logger.info("RAG: chromadb not installed — using FTS5 keyword search fallback")


class KBManager:
    """Knowledge base manager — end-to-end KB lifecycle.

    Provides:
    - Create / list / delete knowledge bases
    - Add documents (direct text or file → parse → chunk → embed → store)
    - Search across knowledge bases
    """

    def __init__(
        self,
        config: KBConfig | None = None,
        vector_store: Any = None,
        embedder: Embedder | None = None,
        doc_parser: DocParser | None = None,
    ) -> None:
        self.config = config or KBConfig()
        self.vs = vector_store or _Store(
            collection_name=self.config.name,
        )
        self.embedder = embedder or Embedder(
            model_name=self.config.embedding_model,
        )
        self.splitter = TextSplitter(
            SplitOptions(
                chunk_size=self.config.chunk_size,
                chunk_overlap=self.config.chunk_overlap,
            )
        )
        self.doc_parser = doc_parser or DocParser()
        # DegradationGuard for RAG subsystem
        from gleanchwah.observability.degradation import DegradationGuard, degradation_manager

        self._guard = DegradationGuard("rag", timeout_s=10, max_errors=3, cooldown_s=30)
        degradation_manager.register(self._guard)

    # --- KB Management ---

    def create_kb(
        self,
        name: str,
        description: str = "",
        **kwargs: Any,
    ) -> KnowledgeBase:
        """Create a new knowledge base."""
        return self.vs.create_knowledge_base(name, description, **kwargs)

    def list_kbs(self) -> list[KnowledgeBase]:
        """List all knowledge bases."""
        return self.vs.list_knowledge_bases()

    def delete_kb(self, name: str) -> bool:
        """Delete a knowledge base."""
        return self.vs.delete_knowledge_base(name)

    def get_kb(self, name: str) -> KnowledgeBase | None:
        """Get knowledge base details."""
        return self.vs.get_knowledge_base(name)

    def get_chunk_count(self, kb_name: str | None = None) -> int:
        """Get chunk count for a KB."""
        return self.vs.count(collection=kb_name)

    # --- Document Ingestion ---

    def add_text(
        self,
        text: str,
        kb_name: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> int:
        """Add raw text to a knowledge base.

        Args:
            text: Text content to add.
            kb_name: Target knowledge base name.
            metadata: Optional metadata for all chunks.

        Returns:
            Number of chunks added.
        """
        if not text.strip():
            return 0

        # Split into chunks
        chunks = self.splitter.split(text, metadata=metadata)

        # Embed
        texts_to_embed = [c.text for c in chunks]
        embeddings = self.embedder.embed_batch(texts_to_embed)

        for i, chk in enumerate(chunks):
            if i < len(embeddings):
                chk.embedding = embeddings[i]

        # Store
        return self.vs.add_chunks(chunks, collection=kb_name)

    def add_file(
        self,
        file_path: str | Path,
        kb_name: str | None = None,
        extra_metadata: dict[str, Any] | None = None,
    ) -> int:
        """Parse a file and add to knowledge base.

        Args:
            file_path: Path to document file.
            kb_name: Target knowledge base.
            extra_metadata: Additional metadata.

        Returns:
            Number of chunks added.
        """
        # Parse document
        result = self.doc_parser.process_file(file_path)
        if result.error:
            logger.error("File parsing failed: %s", result.error)
            return 0

        meta: dict[str, Any] = {
            "source": str(file_path),
            "file_name": Path(file_path).name,
            "doc_type": result.doc_type,
            "pages": result.pages,
            **(extra_metadata or {}),
        }

        # Add markdown text
        text = result.markdown or result.text
        return self.add_text(text, kb_name=kb_name, metadata=meta)

    # --- Search ---

    def search(
        self,
        query: str,
        kb_name: str | None = None,
        top_k: int | None = None,
        hybrid: bool | None = None,
    ) -> RetrievalResult:
        """Search across a knowledge base."""
        from gleanchwah.rag.retriever import Retriever

        retriever = Retriever(
            vector_store=self.vs,
            embedder=self.embedder,
            use_hybrid=hybrid if hybrid is not None else self.config.use_hybrid_search,
            top_k=top_k or self.config.top_k,
            rerank=self.config.rerank,
        )

        result, ok = self._guard.call_sync(
            retriever.retrieve,
            query,
            collection=kb_name,
        )
        if not ok or result is None:
            logger.warning("RAG search degraded — returning empty result")
            return RetrievalResult(query=query, chunks=[])
        return result

    # --- Advanced ---

    def rebuild_bm25_index(self, kb_name: str | None = None) -> None:
        """Rebuild BM25 index for a KB."""
        from gleanchwah.rag.retriever import Retriever

        retriever = Retriever(vector_store=self.vs, embedder=self.embedder)
        retriever.build_bm25_index(collection=kb_name)

    def evaluate_retrieval(
        self,
        eval_set: list[Any],
        ks: Sequence[int] = (1, 3, 5, 10),
    ) -> Any:
        """Evaluate retrieval quality over a labelled eval set (§5.4).

        Args:
            eval_set: list of ``EvalQuery(query=..., relevant_ids={...})``.
            ks: cutoff values for Recall@k / Precision@k / nDCG@k.

        Returns:
            An ``EvalReport`` with mean Recall@k, Precision@k, MRR, nDCG@k.
        """
        from gleanchwah.rag.evaluation import EvalQuery, RetrievalEvaluator

        def retrieve_fn(q: str) -> list[str]:
            result = self.search(q)
            return [c.id for c in result.chunks]

        evaluator = RetrievalEvaluator(retrieve_fn)
        return evaluator.run(
            [EvalQuery(query=q.query, relevant_ids=set(q.relevant_ids)) for q in eval_set],
            ks=ks,
        )
