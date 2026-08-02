"""FTS5VectorStore — SQLite FTS5 fallback when chromadb is unavailable.

Provides the same interface as ``VectorStore`` but uses SQLite FTS5 for
text search instead of vector embeddings.  The embedder is still called to
generate embeddings, but they are discarded — search uses keyword matching
via FTS5 instead of cosine similarity.  This keeps the RAG system fully
functional without the ~500 MB chromadb dependency.  When chromadb is
installed, ``VectorStore`` is used automatically.

.. versionchanged:: 0.9.3
    Added LRU query cache, batch insert transaction control, and automatic
    ANALYZE/OPTIMIZE for 50+ chunk collections (IMP-06).
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from gleanchwah.rag.types import Chunk, KnowledgeBase

# ── IMP-06: Constants ───────────────────────────────────────────────────

_OPTIMIZE_THRESHOLD: int = 50  # Trigger ANALYZE/OPTIMIZE at 50+ chunks
_LRU_CACHE_SIZE: int = 128  # Max cached query results

logger = logging.getLogger(__name__)

DEFAULT_DB_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "fts5_db",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS kb_meta (
    name TEXT PRIMARY KEY,
    description TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')),
    chunk_count INTEGER DEFAULT 0
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    kb_name,
    chunk_text,
    content=''  -- external content table
);

CREATE TABLE IF NOT EXISTS chunks_content (
    rowid INTEGER PRIMARY KEY AUTOINCREMENT,
    kb_name TEXT NOT NULL,
    chunk_id TEXT NOT NULL,
    chunk_text TEXT NOT NULL,
    metadata TEXT DEFAULT '{}',
    created_at TEXT DEFAULT (datetime('now'))
);
"""

TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS chunks_content_ai AFTER INSERT ON chunks_content
BEGIN
    INSERT INTO chunks_fts(rowid, kb_name, chunk_text)
    VALUES (new.rowid, new.kb_name, new.chunk_text);
END;

CREATE TRIGGER IF NOT EXISTS chunks_content_ad AFTER DELETE ON chunks_content
BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, kb_name, chunk_text)
    VALUES ('delete', old.rowid, old.kb_name, old.chunk_text);
END;

CREATE TRIGGER IF NOT EXISTS chunks_content_au AFTER UPDATE ON chunks_content
BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, kb_name, chunk_text)
    VALUES ('delete', old.rowid, old.kb_name, old.chunk_text);
    INSERT INTO chunks_fts(rowid, kb_name, chunk_text)
    VALUES (new.rowid, new.kb_name, new.chunk_text);
END;
"""


# ── IMP-06: LRU Query Cache ──────────────────────────────────────────────


class _LRUCache:
    """Thread-safe LRU cache for search results."""

    def __init__(self, max_size: int = _LRU_CACHE_SIZE) -> None:
        self._cache: OrderedDict[str, list[Chunk]] = OrderedDict()
        self._max_size = max_size
        self._lock = threading.Lock()

    def get(self, key: str) -> list[Chunk] | None:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
            return None

    def set(self, key: str, value: list[Chunk]) -> None:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            else:
                if len(self._cache) >= self._max_size:
                    self._cache.popitem(last=False)
            self._cache[key] = value

    def invalidate(self, kb_name: str | None = None) -> None:
        with self._lock:
            if kb_name is None:
                self._cache.clear()
            else:
                prefix = f"{kb_name}:"
                keys_to_remove = [k for k in self._cache if k.startswith(prefix)]
                for k in keys_to_remove:
                    del self._cache[k]

    def __len__(self) -> int:
        return len(self._cache)


class FTS5VectorStore:
    """SQLite FTS5-based knowledge base store — chromadb-free fallback.

    .. versionchanged:: 0.9.3
        Added LRU query cache, ``optimize_index()``, and
        ``add_chunks_batch()`` with transaction control.
    """

    def __init__(
        self,
        persist_dir: str = DEFAULT_DB_DIR,
        collection_name: str = "default",
    ) -> None:
        self.persist_dir = persist_dir
        self.collection_name = collection_name
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._cache = _LRUCache()
        self._total_chunks: int = 0  # approximate total across all KBs
        os.makedirs(self.persist_dir, exist_ok=True)

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            db_path = Path(self.persist_dir) / "kb.db"
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.executescript(SCHEMA)
            self._conn.executescript(TRIGGERS)
            self._conn.commit()
        return self._conn

    def close(self) -> None:
        with self._lock:
            if self._conn:
                self._conn.close()
                self._conn = None

    # ── IMP-06: Index Optimization ────────────────────────────────────

    def optimize_index(
        self,
        force: bool = False,
    ) -> dict[str, Any]:
        """Run ANALYZE and OPTIMIZE on the FTS5 index.

        Automatically triggered when total chunks exceed
        ``_OPTIMIZE_THRESHOLD`` (50), unless ``force=True``.

        Args:
            force: Run optimization even if below threshold.

        Returns:
            Dict with 'analyzed', 'optimized', 'total_chunks'.
        """
        total = self._get_total_chunks()

        should_optimize = force or total >= _OPTIMIZE_THRESHOLD

        if not should_optimize:
            return {
                "analyzed": False,
                "optimized": False,
                "total_chunks": total,
                "reason": f"Below threshold ({total} < {_OPTIMIZE_THRESHOLD})",
            }

        with self._lock:
            try:
                self.conn.execute("ANALYZE")
                self.conn.commit()
                analyzed = True
            except sqlite3.Error as exc:
                logger.warning("ANALYZE failed: %s", exc)
                analyzed = False

            try:
                self.conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('optimize')")
                self.conn.commit()
                optimized = True
            except sqlite3.Error as exc:
                logger.warning("OPTIMIZE failed: %s", exc)
                optimized = False

        # Invalidate cache after optimization (index content may change)
        self._cache.invalidate()

        return {
            "analyzed": analyzed,
            "optimized": optimized,
            "total_chunks": total,
        }

    # ── IMP-06: Batch Insert with Transaction Control ─────────────────

    def add_chunks_batch(
        self,
        chunks: list[Chunk],
        collection: str | None = None,
        batch_size: int = 500,
    ) -> dict[str, Any]:
        """Insert chunks in batches with explicit transaction control.

        This avoids the "too many SQL variables" error and provides
        progress tracking for large bulk inserts.

        Args:
            chunks: List of Chunk objects to insert.
            collection: KB name override.
            batch_size: Number of chunks per transaction (default 500).

        Returns:
            Dict with 'total', 'inserted', 'batches', 'errors'.
        """
        if not chunks:
            return {"total": 0, "inserted": 0, "batches": 0, "errors": 0}

        kb_name = collection or self.collection_name
        self.create_knowledge_base(kb_name)

        total = len(chunks)
        inserted = 0
        errors = 0
        batch_count = 0

        for start in range(0, total, batch_size):
            batch_count += 1
            batch = chunks[start : start + batch_size]

            try:
                with self._lock:
                    self.conn.execute("BEGIN IMMEDIATE")
                    for c in batch:
                        cid = c.id or f"chk_{time.time_ns()}_{inserted}"
                        meta_json = json.dumps(c.metadata, ensure_ascii=False)
                        self.conn.execute(
                            "INSERT INTO chunks_content (kb_name, chunk_id, chunk_text, metadata) "
                            "VALUES (?, ?, ?, ?)",
                            (kb_name, cid, c.text, meta_json),
                        )
                        inserted += 1
                    self.conn.commit()
                    logger.debug(
                        "Batch %d: %d/%d chunks inserted",
                        batch_count,
                        len(batch),
                        total,
                    )
            except sqlite3.Error as exc:
                logger.error("Batch %d failed: %s", batch_count, exc)
                try:
                    self.conn.rollback()
                except Exception as _exc:
                    pass
                errors += len(batch)

        # Update chunk count
        self.conn.execute(
            "UPDATE kb_meta SET chunk_count = ("
            "SELECT COUNT(*) FROM chunks_content WHERE kb_name = ?"
            "), updated_at = datetime('now') WHERE name = ?",
            (kb_name, kb_name),
        )
        self.conn.commit()

        # Invalidate cache for this KB
        self._cache.invalidate(kb_name)

        # Auto-optimize if threshold exceeded
        self._total_chunks = self._get_total_chunks()
        if self._total_chunks >= _OPTIMIZE_THRESHOLD:
            self.optimize_index()

        return {
            "total": total,
            "inserted": inserted,
            "batches": batch_count,
            "errors": errors,
        }

    def _get_total_chunks(self) -> int:
        """Count total chunks across all knowledge bases."""
        try:
            row = self.conn.execute(
                "SELECT COUNT(*) as cnt FROM chunks_content",
            ).fetchone()
            return row["cnt"]
        except Exception as _exc:
            return 0

    # ── KB Management ──────────────────────────────────────────────────

    def list_knowledge_bases(self) -> list[KnowledgeBase]:
        rows = self.conn.execute(
            "SELECT name, description, chunk_count, created_at, updated_at FROM kb_meta",
        ).fetchall()
        return [
            KnowledgeBase(
                name=r["name"],
                description=r["description"],
                chunk_count=r["chunk_count"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def create_knowledge_base(
        self,
        name: str,
        description: str = "",
        **kwargs: Any,
    ) -> KnowledgeBase:
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute(
            "INSERT OR IGNORE INTO kb_meta (name, description, created_at, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (name, description, now, now),
        )
        self.conn.commit()
        return KnowledgeBase(
            name=name,
            description=description,
            chunk_count=0,
            created_at=now,
            updated_at=now,
        )

    def delete_knowledge_base(self, name: str) -> bool:
        self.conn.execute("DELETE FROM chunks_content WHERE kb_name = ?", (name,))
        self.conn.execute("DELETE FROM kb_meta WHERE name = ?", (name,))
        self.conn.commit()
        return True

    def get_knowledge_base(self, name: str) -> KnowledgeBase | None:
        row = self.conn.execute(
            "SELECT name, description, chunk_count, created_at, updated_at "
            "FROM kb_meta WHERE name = ?",
            (name,),
        ).fetchone()
        if not row:
            return None
        return KnowledgeBase(
            name=row["name"],
            description=row["description"],
            chunk_count=row["chunk_count"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # ── Chunk Operations ──────────────────────────────────────────────

    def add_chunks(
        self,
        chunks: list[Chunk],
        collection: str | None = None,
    ) -> int:
        """批量插入 chunks（executemany，消除 N+1）。"""
        if not chunks:
            return 0
        kb_name = collection or self.collection_name
        self.create_knowledge_base(kb_name)

        rows = []
        for c in chunks:
            cid = c.id or f"chk_{time.time_ns()}"
            meta_json = json.dumps(c.metadata, ensure_ascii=False)
            rows.append((kb_name, cid, c.text, meta_json))

        self.conn.executemany(
            "INSERT INTO chunks_content (kb_name, chunk_id, chunk_text, metadata) "
            "VALUES (?, ?, ?, ?)",
            rows,
        )
        count = len(rows)
        self.conn.commit()

        self.conn.execute(
            "UPDATE kb_meta SET chunk_count = ("
            "SELECT COUNT(*) FROM chunks_content WHERE kb_name = ?"
            "), updated_at = datetime('now') WHERE name = ?",
            (kb_name, kb_name),
        )
        self.conn.commit()

        # ── IMP-06: Auto-optimize and invalidate cache ────────────────
        self._cache.invalidate(kb_name)
        self._total_chunks = self._get_total_chunks()
        if self._total_chunks >= _OPTIMIZE_THRESHOLD:
            self.optimize_index()

        return count

    def search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        collection: str | None = None,
        where: dict[str, Any] | None = None,
        query_text: str | None = None,
    ) -> list[Chunk]:
        """FTS5 关键词检索（传入 query_text 时走真 FTS5 MATCH + bm25）。

        无 query_text 时回退到 rowid 倒序（保留兼容）。

        Note: ``query_embedding`` is received from the retriever but
        ignored for semantic search — FTS5 uses keyword matching instead.

        .. versionchanged:: 0.9.3
            Added LRU cache layer (IMP-06).
        """
        kb_name = collection or self.collection_name

        # ── IMP-06: LRU Cache check ───────────────────────────────────
        cache_key = f"{kb_name}:{top_k}"
        if query_text:
            cache_key += f":{query_text}"
        if where:
            cache_key += f":{json.dumps(where, sort_keys=True)}"

        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug("Cache hit: %s", cache_key)
            return cached

        result: list[Chunk] = []

        if query_text:
            try:
                safe_query = query_text.replace('"', '""')
                rows = self.conn.execute(
                    "SELECT c.rowid, c.chunk_id, c.chunk_text, c.metadata, "
                    "c.kb_name, bm25(chunks_fts) AS score "
                    "FROM chunks_content c "
                    "JOIN chunks_fts fts ON c.rowid = fts.rowid "
                    "WHERE c.kb_name = ? AND chunks_fts MATCH ? "
                    "ORDER BY score LIMIT ?",
                    (kb_name, f'"{safe_query}"', top_k),
                ).fetchall()
            except Exception as _exc:
                logger.warning(
                    "FTS5 MATCH failed for %r, falling back to rowid order",
                    query_text,
                )
                rows = []

            if rows:
                for r in rows:
                    meta = {}
                    try:
                        meta = json.loads(r["metadata"] or "{}")
                    except Exception as _exc:
                        pass
                    result.append(
                        Chunk(
                            id=r["chunk_id"],
                            text=r["chunk_text"],
                            metadata=meta,
                            score=float(r["score"]),
                        )
                    )
                # ── IMP-06: Store in cache ────────────────────────────────
                self._cache.set(cache_key, result)
                return result

        # 回退：无 query_text 或 MATCH 无结果时按 rowid 倒序
        logger.debug("search() called without query_text, using rowid fallback")
        rows = self.conn.execute(
            "SELECT rowid, chunk_id, chunk_text, metadata, kb_name "
            "FROM chunks_content WHERE kb_name = ? "
            "ORDER BY rowid DESC LIMIT ?",
            (kb_name, top_k),
        ).fetchall()

        for r in rows:
            meta = {}
            try:
                meta = json.loads(r["metadata"] or "{}")
            except Exception as _exc:
                logger.debug("Non-critical error in fts5_store", exc_info=True)
            result.append(
                Chunk(
                    id=r["chunk_id"],
                    text=r["chunk_text"],
                    metadata=meta,
                    score=0.5,
                )
            )

        # ── IMP-06: Store in cache ────────────────────────────────────
        self._cache.set(cache_key, result)

        return result

    def delete_chunks(
        self,
        ids: list[str],
        collection: str | None = None,
    ) -> bool:
        """批量删除 chunks（单条 IN 查询，消除 N+1）。"""
        if not ids:
            return True
        kb_name = collection or self.collection_name
        placeholders = ", ".join("?" for _ in ids)
        self.conn.execute(
            f"DELETE FROM chunks_content WHERE chunk_id IN ({placeholders}) AND kb_name = ?",
            (*ids, kb_name),
        )
        self.conn.commit()
        return True

    def count(self, collection: str | None = None) -> int:
        kb_name = collection or self.collection_name
        row = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM chunks_content WHERE kb_name = ?",
            (kb_name,),
        ).fetchone()
        return row["cnt"]
