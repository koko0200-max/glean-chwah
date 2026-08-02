"""VectorStore — Chroma-based vector database wrapper.

Provides:
- Collection create/get/delete (multi-KB support)
- Add/update/delete chunks with embeddings
- Similarity search (cosine)
- Persistence to disk
"""

from __future__ import annotations

import logging
import os
import re
import time
import uuid
from typing import Any


def _normalize_collection_name(name: str) -> str:
    """Normalize a KB/collection name to a chromadb-safe identifier.

    chromadb requires collection names to match ``^[a-zA-Z0-9_-]+$``
    (3-63 chars).  User-supplied or kit-derived names (e.g. ``"supply chain"``)
    often contain spaces, so we slugify them instead of letting chromadb raise
    ``InvalidArgumentError``.  This is the root-cause fix for the F2 RAG
    "collection name with space" failure.
    """
    slug = re.sub(r"[^a-zA-Z0-9_-]", "-", (name or "").strip())
    slug = re.sub(r"-+", "-", slug).strip("-")
    if len(slug) < 3:
        slug = (slug + "---")[:3]
    return slug[:63]


from gleanchwah.rag.types import Chunk, KnowledgeBase  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_DB_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "vector_db",
)


class VectorStore:
    """Chroma-based vector store.

    Args:
        persist_dir: Directory for persistent storage.
        collection_name: Default collection name.
    """

    def __init__(
        self,
        persist_dir: str = DEFAULT_DB_DIR,
        collection_name: str = "default",
    ) -> None:
        self.persist_dir = persist_dir
        self.collection_name = collection_name
        self._client = None
        self._collections: dict[str, Any] = {}

    @property
    def client(self):
        """Lazy-initialized Chroma client."""
        if self._client is None:
            import chromadb
            from chromadb.config import Settings

            os.makedirs(self.persist_dir, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=self.persist_dir,
                settings=Settings(anonymized_telemetry=False),
            )
        return self._client

    def _get_collection(self, name: str | None = None) -> Any:
        """Get or create a collection."""
        cname = _normalize_collection_name(name or self.collection_name)
        if cname not in self._collections:
            try:
                self._collections[cname] = self.client.get_collection(cname)
            except Exception as _exc:
                logger.debug("Collection %r not found, creating new one", cname)
                self._collections[cname] = self.client.create_collection(cname)
        return self._collections[cname]

    # --- KB Management ---

    def list_knowledge_bases(self) -> list[KnowledgeBase]:
        """List all collections as knowledge bases."""
        collections = self.client.list_collections()
        result: list[KnowledgeBase] = []
        for col in collections:
            try:
                meta = col.metadata or {}
                result.append(
                    KnowledgeBase(
                        name=col.name,
                        description=meta.get("description", ""),
                        chunk_count=col.count(),
                        created_at=meta.get("created_at", ""),
                        updated_at=meta.get("updated_at", ""),
                        config=meta,
                    )
                )
            except Exception as _exc:
                logger.debug("Skipping collection %r during listing", col.name)
                result.append(KnowledgeBase(name=col.name, chunk_count=0))
        return result

    def create_knowledge_base(
        self,
        name: str,
        description: str = "",
        **kwargs: Any,
    ) -> KnowledgeBase:
        """Create a new knowledge base."""
        safe_name = _normalize_collection_name(name)
        metadata = {
            "description": description,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            **kwargs,
        }
        try:
            col = self.client.create_collection(safe_name, metadata=metadata)
            self._collections[safe_name] = col
            return KnowledgeBase(
                name=safe_name,
                description=description,
                chunk_count=0,
                created_at=metadata["created_at"],
                updated_at=metadata["updated_at"],
                config=metadata,
            )
        except Exception as e:
            logger.error("Failed to create KB '%s': %s", name, e)
            raise

    def delete_knowledge_base(self, name: str) -> bool:
        """Delete a knowledge base."""
        safe_name = _normalize_collection_name(name)
        try:
            self.client.delete_collection(safe_name)
            self._collections.pop(safe_name, None)
            return True
        except Exception as e:
            logger.error("Failed to delete KB '%s': %s", safe_name, e)
            return False

    def get_knowledge_base(self, name: str) -> KnowledgeBase | None:
        """Get knowledge base info."""
        safe_name = _normalize_collection_name(name)
        try:
            col = self.client.get_collection(safe_name)
            meta = col.metadata or {}
            return KnowledgeBase(
                name=col.name,
                description=meta.get("description", ""),
                chunk_count=col.count(),
                created_at=meta.get("created_at", ""),
                updated_at=meta.get("updated_at", ""),
                config=meta,
            )
        except Exception as _exc:
            logger.debug("Knowledge base %r not found or inaccessible", name)
            return None

    # --- Chunk Operations ---

    def add_chunks(
        self,
        chunks: list[Chunk],
        collection: str | None = None,
    ) -> int:
        """Add chunks with embeddings."""
        if not chunks:
            return 0

        col = self._get_collection(collection)

        # Auto-embed any chunk missing an embedding so raw text chunks can be
        # ingested directly (graceful fallback).  Runtime callers via KBManager
        # pre-embed their chunks, so this is a no-op for them.
        if any(c.embedding is None for c in chunks):
            try:
                from gleanchwah.rag.embedder import Embedder

                _emb = Embedder(use_local=False, api_client=None)
                for c in chunks:
                    if c.embedding is None:
                        c.embedding = _emb.embed(c.text or "")
            except Exception as e:  # pragma: no cover - embedder best-effort
                logger.warning("Auto-embedding skipped for some chunks: %s", e)

        ids = [c.id or f"chk_{uuid.uuid4().hex[:12]}" for c in chunks]
        texts = [c.text for c in chunks]
        embeddings = [c.embedding for c in chunks]
        metadatas = [c.metadata for c in chunks]

        # Filter out chunks without embeddings.  chromadb 1.5.9 rejects empty
        # metadata dicts, so normalize empty/None metadata to None (which
        # chromadb accepts as "no metadata").
        valid_ids, valid_texts, valid_embeddings, valid_metadatas = [], [], [], []
        for i, emb in enumerate(embeddings):
            if emb is not None:
                valid_ids.append(ids[i])
                valid_texts.append(texts[i])
                valid_embeddings.append(emb)
                m = metadatas[i] if metadatas else None
                valid_metadatas.append(m if isinstance(m, dict) and len(m) > 0 else None)

        if not valid_ids:
            return 0

        col.add(
            ids=valid_ids,
            documents=valid_texts,
            embeddings=valid_embeddings,
            metadatas=valid_metadatas,
        )
        return len(valid_ids)

    def search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        collection: str | None = None,
        where: dict[str, Any] | None = None,
    ) -> list[Chunk]:
        """Search by embedding vector."""
        col = self._get_collection(collection)

        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": min(top_k, 100),
        }
        if where:
            kwargs["where"] = where

        try:
            results = col.query(**kwargs)
        except Exception as e:
            logger.error("Vector search failed: %s", e)
            return []

        chunks: list[Chunk] = []
        ids = results.get("ids", [[]])[0]
        distances = results.get("distances", [[]])[0]
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]

        for i in range(len(ids)):
            chunks.append(
                Chunk(
                    id=ids[i],
                    text=documents[i] if len(documents) > i else "",
                    metadata=metadatas[i] if metadatas and len(metadatas) > i else {},
                    score=1.0 - distances[i] if len(distances) > i else 0.0,
                )
            )

        return chunks

    def delete_chunks(
        self,
        ids: list[str],
        collection: str | None = None,
    ) -> bool:
        """Delete chunks by IDs."""
        if not ids:
            return True
        try:
            col = self._get_collection(collection)
            col.delete(ids=ids)
            return True
        except Exception as e:
            logger.error("Failed to delete chunks: %s", e)
            return False

    def count(self, collection: str | None = None) -> int:
        """Get chunk count in a collection."""
        try:
            col = self._get_collection(collection)
            return col.count()
        except Exception as _exc:
            logger.debug("Failed to count collection %r", collection)
            return 0
