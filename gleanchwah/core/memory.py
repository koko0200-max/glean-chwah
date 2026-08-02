"""UnifiedMemory — multi-layer memory with SQLite FTS5 backend.

Combines OpenClaw's four memory layers (L0–L3) with full-text search
via SQLite FTS5, providing a single interface for ingestion, retrieval,
and persistence.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from gleanchwah.core.memory_promotion import create_default_promotion_task
from gleanchwah.data.fts_tokenizer import tokenize as _fts_tokenize

logger = logging.getLogger(__name__)


# ── Schema ─────────────────────────────────────────────────────────────────

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS memory_entries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    layer       TEXT    NOT NULL,
    source      TEXT    NOT NULL,
    content     TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    metadata    TEXT    DEFAULT '{}'
);

CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
    content,
    tokenize='unicode61'
);

CREATE INDEX IF NOT EXISTS idx_memory_layer ON memory_entries(layer);
"""

TRIGGER_FTS_INSERT = """
CREATE TRIGGER IF NOT EXISTS memory_fts_insert AFTER INSERT ON memory_entries
BEGIN
    INSERT INTO memory_fts(rowid, content) VALUES (new.id, new.content);
END;
"""

TRIGGER_FTS_DELETE = """
-- FTS5 DELETE must be handled in Python (forget method).
-- SQLite FTS5 does not support INSERT INTO fts_table('delete', ...) in triggers on real tables.
"""

TRIGGER_FTS_UPDATE = """
-- FTS5 UPDATE must be handled in Python (update method).
"""


# ── Layer labels ───────────────────────────────────────────────────────────

LAYER_L0 = "L0"  # Daily notes
LAYER_L1 = "L1"  # Session context
LAYER_L2 = "L2"  # MEMORY.md
LAYER_L3 = "L3"  # USER.md
ALL_LAYERS = (LAYER_L0, LAYER_L1, LAYER_L2, LAYER_L3)


# ── MemoryEntry ────────────────────────────────────────────────────────────


@dataclass
class MemoryEntry:
    """A single memory record returned from a search."""

    id: int
    layer: str
    source: str
    content: str
    created_at: str
    updated_at: str
    metadata: dict[str, Any] = field(default_factory=dict)
    score: float = 0.0  # FTS relevance score


# ── UnifiedMemory ──────────────────────────────────────────────────────────


# ── FTS5 Query Sanitization ────────────────────────────────────────────────

# FTS5 query syntax reserves 28 ASCII characters that cause syntax errors
# when appearing unescaped in a MATCH clause.  Rather than maintaining an
# ever-growing deny-list of problematic characters, we use a **whitelist**
# approach: keep only alphanumeric, underscore, and CJK characters; replace
# everything else with spaces.  Each resulting token is then wrapped in
# double-quotes to form a phrase query, which is the safest FTS5 query form.
#
# Whitelist: [a-zA-Z0-9_] + CJK Unified Ideographs (U+4E00–U+9FFF,
# U+3400–U+4DBF, U+F900–U+FAFF) + CJK Extension B (U+20000–U+2A6DF).
#
# This replaces the previous ad-hoc deny-list regex which missed characters
# like `&` and `` ` `` and incorrectly preserved FTS5 operators like
# `*` (prefix), `+`, and `^` (adjacent) that alter query semantics.

_FTS5_TOKEN_RE = re.compile(
    r"[a-zA-Z0-9_"
    r"一-鿿"  # CJK Unified Ideographs
    r"㐀-䶿"  # CJK Extension A
    r"豈-﫿"  # CJK Compatibility Ideographs
    r"]+",
)

# Maximum number of tokens in a single FTS5 query.
# SQLite FTS5 has an internal limit (~1000); we cap much lower for
# performance and to avoid generating enormous query strings.
_FTS5_MAX_TOKENS = 64


def _sanitize_fts5_query(text: str) -> str:
    """Sanitize *text* into a safe FTS5 MATCH expression.

    The pipeline:

    1. **CJK tokenize** — splits Chinese text into space-separated
       tokens via jieba (if available) or character-level fallback.
    2. **Whitelist filter** — extract only alphanumeric, underscore, and
       CJK character sequences; all FTS5 syntax characters are removed.
    3. **Deduplicate** — remove duplicate tokens while preserving order.
    4. **Phrase-wrap** — wrap each token in double-quotes so FTS5 treats
       it as an exact phrase (immune to operator interpretation).
    5. **Cap** — limit to ``_FTS5_MAX_TOKENS`` tokens.

    Returns an empty string when no valid tokens remain.  The caller
    should treat an empty result as "no searchable content" and return
    an empty list rather than falling back to the unsanitized query.
    """
    if not text:
        return ""

    # Step 1: CJK tokenization (jieba or character-level)
    tokenized = _fts_tokenize(text)

    # Step 2: extract whitelisted token sequences
    raw_tokens = _FTS5_TOKEN_RE.findall(tokenized)

    # Step 3: deduplicate (preserve first-occurrence order)
    seen: set[str] = set()
    tokens: list[str] = []
    for tok in raw_tokens:
        if tok not in seen:
            seen.add(tok)
            tokens.append(tok)

    # Step 5: cap token count
    if len(tokens) > _FTS5_MAX_TOKENS:
        tokens = tokens[:_FTS5_MAX_TOKENS]

    if not tokens:
        return ""

    # Step 4: phrase-wrap each token and join with implicit AND (space)
    return " ".join(f'"{t}"' for t in tokens)


class UnifiedMemory:
    """Multi-layer memory store backed by SQLite with FTS5 search.

    Layers mirror OpenClaw's memory hierarchy:
    * **L0** — daily notes / scratchpad
    * **L1** — session context
    * **L2** — durable MEMORY.md summaries
    * **L3** — permanent USER.md profile

    Thread-safe for concurrent access.
    """

    def __init__(self, memory_dir: str | Path = "~/.gleanchwah/memories/") -> None:
        self._lock = threading.RLock()
        self._memory_dir = Path(memory_dir).expanduser()
        self._memory_dir.mkdir(parents=True, exist_ok=True)

        self._db_path = self._memory_dir / "memory.db"
        self._conn: sqlite3.Connection | None = None
        self._connect()
        logger.debug("Memory store at %s", self._db_path)
        self._promotion_task = create_default_promotion_task(memory=self)

    async def start_promotion_task(self) -> None:
        """异步启动记忆提升后台任务。"""
        await self._promotion_task.start()

    async def stop_promotion_task(self) -> None:
        """异步停止记忆提升后台任务。"""
        await self._promotion_task.stop()

    # ── Lifecycle ──────────────────────────────────────────────────────────

    def _connect(self) -> None:
        """Open a SQLite connection with WAL mode and create schema."""
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.executescript(TRIGGER_FTS_INSERT)
        self._conn.executescript(TRIGGER_FTS_DELETE)
        self._conn.executescript(TRIGGER_FTS_UPDATE)
        self._conn.commit()

    @property
    def conn(self) -> sqlite3.Connection:
        """Return the active SQLite connection (lazy-open + thread-safe)."""
        with self._lock:
            if self._conn is None:
                self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
            return self._conn

    def close(self) -> None:
        """Close the database connection."""
        with self._lock:
            if self._conn:
                self._conn.close()
                self._conn = None
                logger.debug("Memory store closed")

    # ── CRUD ───────────────────────────────────────────────────────────────

    def ingest(self, content: str, source: str, layer: str = LAYER_L1) -> int:
        """Store a new memory entry.

        Args:
            content: The text content to store.
            source: Origin identifier (e.g. ``session:abc123``, ``daily:2026-07-23``).
            layer: Memory layer (L0–L3).  Defaults to L1.

        Returns:
            The row ID of the inserted entry.
        """
        if layer not in ALL_LAYERS:
            logger.warning("Unknown layer %r, storing as L1", layer)
            layer = LAYER_L1

        with self._lock:
            # Dedup: skip if very similar content already exists in same layer
            content_prefix = content[:120]
            dup = self.conn.execute(
                "SELECT id FROM memory_entries WHERE layer = ? AND content LIKE ? LIMIT 1",
                (layer, content_prefix + "%"),
            ).fetchone()
            if dup:
                # Update access count and timestamp instead of inserting duplicate
                self.conn.execute(
                    "UPDATE memory_entries SET updated_at = datetime('now') WHERE id = ?",
                    (dup["id"],),
                )
                self.conn.commit()
                logger.debug("Dedup: skipped duplicate memory, updated #%d", dup["id"])
                return dup["id"]

            cur = self.conn.execute(
                "INSERT INTO memory_entries (layer, source, content, metadata) VALUES (?, ?, ?, ?)",
                (layer, source, content, "{}"),
            )
            self.conn.commit()
            row_id = cur.lastrowid

            # Pre-tokenize FTS content for CJK search
            tokenized = _fts_tokenize(content)
            if tokenized != content:
                try:
                    self.conn.execute(
                        "UPDATE memory_fts SET content = ? WHERE rowid = ?",
                        (tokenized, row_id),
                    )
                    self.conn.commit()
                except Exception as _exc:
                    logger.debug("FTS tokenize skipped for #%d", row_id)

            row_id = cast(int, row_id)
            logger.debug("Ingested memory #%d (layer=%s, source=%s)", row_id, layer, source)
            return row_id

    def add(self, content: str, source: str, layer: str = LAYER_L1) -> int:
        """Alias for ingest()."""
        return self.ingest(content, source, layer)

    def search(
        self,
        query: str,
        top_k: int = 5,
        layers: list[str] | None = None,
    ) -> list[MemoryEntry]:
        """Full-text search across memory entries.

        Args:
            query: FTS5 query string.
            top_k: Maximum number of results.
            layers: Optional filter — only return entries from these layers.
                    Defaults to all layers.

        Returns:
            List of ``MemoryEntry`` instances, ordered by relevance.
        """
        fts_query = _sanitize_fts5_query(query)
        if not fts_query:
            return []

        with self._lock:
            if layers:
                placeholders = ",".join("?" for _ in layers)
                sql = (
                    "SELECT e.*, fts.rank AS score "
                    "FROM memory_entries e "
                    "JOIN memory_fts fts ON e.id = fts.rowid "
                    "WHERE memory_fts MATCH ? AND e.layer IN ("
                    f"{placeholders}) "  # nosec B608 (placeholders are '?' bound params)
                    "ORDER BY fts.rank "
                    "LIMIT ?"
                )
                params = [fts_query, *layers, top_k]
            else:
                sql = (
                    "SELECT e.*, fts.rank AS score "
                    "FROM memory_entries e "
                    "JOIN memory_fts fts ON e.id = fts.rowid "
                    "WHERE memory_fts MATCH ? "
                    "ORDER BY fts.rank "
                    "LIMIT ?"
                )
                params = [fts_query, top_k]

            rows = self.conn.execute(sql, params).fetchall()

        result = []
        for row in rows:
            meta: dict[str, Any] = {}
            try:
                meta = json.loads(row["metadata"] or "{}")
            except Exception as _exc:
                logger.debug("Non-critical error in memory", exc_info=True)
            result.append(
                MemoryEntry(
                    id=row["id"],
                    layer=row["layer"],
                    source=row["source"],
                    content=row["content"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    metadata=meta,
                    score=row["score"] if row["score"] else 0.0,
                ),
            )
        return result

    def forget(self, memory_id: int) -> bool:
        """Delete a memory entry by ID (and its FTS index entry).

        Args:
            memory_id: The row ID to delete.

        Returns:
            ``True`` if a row was deleted, ``False`` otherwise.
        """
        with self._lock:
            # Fetch content before delete (needed for FTS cleanup)
            row = self.conn.execute(
                "SELECT content FROM memory_entries WHERE id = ?",
                (memory_id,),
            ).fetchone()
            if row is None:
                return False

            # Delete from main table
            cur = self.conn.execute(
                "DELETE FROM memory_entries WHERE id = ?",
                (memory_id,),
            )
            self.conn.commit()
            deleted = cur.rowcount > 0

            # Delete FTS entry manually (SQLite does not support
            # INSERT INTO fts_table('delete', ...) in AFTER DELETE triggers)
            if deleted and row["content"]:
                try:
                    self.conn.execute(
                        "DELETE FROM memory_fts WHERE rowid = ?",
                        (memory_id,),
                    )
                    self.conn.commit()
                except Exception as _exc:
                    logger.debug("Non-critical error in memory", exc_info=True)

            if deleted:
                logger.debug("Deleted memory #%d", memory_id)
            return deleted

    def persist(self) -> None:
        """Force a WAL checkpoint to flush pending writes to disk."""
        with self._lock:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.conn.commit()
            logger.debug("Memory store persisted")

    # ── Stats ──────────────────────────────────────────────────────────────

    def count(self, layer: str | None = None) -> int:
        """Return the number of entries, optionally filtered by layer."""
        with self._lock:
            if layer:
                row = self.conn.execute(
                    "SELECT COUNT(*) AS cnt FROM memory_entries WHERE layer = ?",
                    (layer,),
                ).fetchone()
            else:
                row = self.conn.execute(
                    "SELECT COUNT(*) AS cnt FROM memory_entries",
                ).fetchone()
            return row["cnt"]

    # ── Decay & Maintenance ────────────────────────────────────────────────

    def decay(self, layer: str = LAYER_L0, max_age_days: int = 30, max_entries: int = 500) -> int:
        """Remove stale entries from a memory layer.

        L0 (daily notes) older than *max_age_days* are deleted.
        If the layer exceeds *max_entries*, the oldest are pruned.

        Returns the number of deleted entries.
        """
        deleted = 0
        with self._lock:
            # Age-based decay
            cur = self.conn.execute(
                "DELETE FROM memory_entries WHERE layer = ? AND created_at < datetime('now', ?)",
                (layer, f"-{max_age_days} days"),
            )
            deleted += cur.rowcount

            # Count-based pruning
            cnt = self.conn.execute(
                "SELECT COUNT(*) AS cnt FROM memory_entries WHERE layer = ?",
                (layer,),
            ).fetchone()["cnt"]
            if cnt > max_entries:
                excess = cnt - max_entries
                ids = self.conn.execute(
                    "SELECT id FROM memory_entries WHERE layer = ? ORDER BY created_at ASC LIMIT ?",
                    (layer, excess),
                ).fetchall()
                for row in ids:
                    self.conn.execute("DELETE FROM memory_fts WHERE rowid = ?", (row["id"],))
                cur2 = self.conn.execute(
                    "DELETE FROM memory_entries WHERE layer = ? AND id IN ("
                    + ",".join("?" for _ in ids)
                    + ")",
                    (layer, *[r["id"] for r in ids]),
                )
                deleted += cur2.rowcount

            if deleted:
                self.conn.commit()
                logger.debug("Decayed %d entries from layer %s", deleted, layer)
        return deleted

    def get_recent(self, layer: str | None = None, limit: int = 10) -> list[MemoryEntry]:
        """Return most recent entries, newest first."""
        with self._lock:
            if layer:
                rows = self.conn.execute(
                    "SELECT * FROM memory_entries WHERE layer = ? ORDER BY created_at DESC LIMIT ?",
                    (layer, limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM memory_entries ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        result = []
        for row in rows:
            meta: dict[str, Any] = {}
            try:
                meta = json.loads(row["metadata"] or "{}")
            except Exception as _exc:
                pass
            result.append(
                MemoryEntry(
                    id=row["id"],
                    layer=row["layer"],
                    source=row["source"],
                    content=row["content"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    metadata=meta,
                    score=0.0,
                ),
            )
        return result
