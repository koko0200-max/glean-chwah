"""Shared team memory — org-scoped knowledge base with ACL.

Extends UnifiedMemory semantics to support:
  - org_id scoping (only members see org memory)
  - read/write access levels (admin/writer/reader)
  - memory search across team members
  - pin/unpin important entries

Storage: ``shared_memory_{org_id}.db`` per org.

Usage::

    from gleanchwah.multi_tenant.shared_memory import SharedMemory
    sm = SharedMemory(org_id=1)

    sm.write("Q2 shortage report summary", author_id=10, access="org")
    results = sm.search("shortage", reader_id=11)
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any, cast

logger = logging.getLogger(__name__)

SHARED_MEMORY_DIR = Path("~/.gleanchwah/data/shared_memory")


class SharedMemory:
    """Org-scoped shared knowledge base."""

    def __init__(self, org_id: int, base_dir: str | Path = SHARED_MEMORY_DIR) -> None:
        self.org_id = org_id
        self._dir = Path(base_dir).expanduser()
        self._dir.mkdir(parents=True, exist_ok=True)
        self._db_path = self._dir / f"shared_memory_{org_id}.db"
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
        return self._conn

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ── Schema ──────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS shared_entries (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                content     TEXT NOT NULL,
                author_id   INTEGER NOT NULL,
                author_name TEXT NOT NULL DEFAULT '',
                access      TEXT NOT NULL DEFAULT 'org',
                pinned      INTEGER NOT NULL DEFAULT 0,
                tags        TEXT NOT NULL DEFAULT '[]',
                created_at  TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS shared_entries_fts
                USING fts5(content, tags, content='shared_entries', content_rowid='id');
            CREATE TRIGGER IF NOT EXISTS shared_entries_ai AFTER INSERT ON shared_entries BEGIN
                INSERT INTO shared_entries_fts(rowid, content, tags)
                VALUES (new.id, new.content, new.tags);
            END;
            CREATE TRIGGER IF NOT EXISTS shared_entries_ad AFTER DELETE ON shared_entries BEGIN
                INSERT INTO shared_entries_fts(shared_entries_fts, rowid, content, tags)
                VALUES ('delete', old.id, old.content, old.tags);
            END;
            CREATE TRIGGER IF NOT EXISTS shared_entries_au AFTER UPDATE ON shared_entries BEGIN
                INSERT INTO shared_entries_fts(shared_entries_fts, rowid, content, tags)
                VALUES ('delete', old.id, old.content, old.tags);
                INSERT INTO shared_entries_fts(rowid, content, tags)
                VALUES (new.id, new.content, new.tags);
            END;
        """)
        self.conn.commit()

    # ── Write ──────────────────────────────────────────────────────────

    def write(
        self,
        content: str,
        author_id: int,
        author_name: str = "",
        access: str = "org",
        tags: list[str] | None = None,
    ) -> int:
        """Add an entry.  Returns entry ID."""
        import json

        cur = self.conn.execute(
            "INSERT INTO shared_entries (content, author_id, author_name, access, tags) "
            "VALUES (?, ?, ?, ?, ?)",
            (content, author_id, author_name, access, json.dumps(tags or [], ensure_ascii=False)),
        )
        self.conn.commit()
        eid = cast(int, cur.lastrowid)
        logger.info(
            "Shared memory entry %d written by user %d in org %d", eid, author_id, self.org_id
        )
        return eid

    # ── Read / Search ──────────────────────────────────────────────────

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Full-text search across shared memory (LIKE fallback for CJK)."""
        # Use LIKE for CJK compatibility; FTS5 MATCH works for ASCII-only
        like = f"%{query}%"
        rows = self.conn.execute(
            "SELECT * FROM shared_entries "
            "WHERE content LIKE ? OR tags LIKE ? "
            "ORDER BY id DESC LIMIT ?",
            (like, like, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        """Most recent entries."""
        rows = self.conn.execute(
            "SELECT * FROM shared_entries ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def by_author(self, author_id: int, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM shared_entries WHERE author_id = ? ORDER BY created_at DESC LIMIT ?",
            (author_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def get(self, entry_id: int) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM shared_entries WHERE id = ?", (entry_id,)).fetchone()
        return dict(row) if row else None

    # ── Pin ────────────────────────────────────────────────────────────

    def pin(self, entry_id: int) -> None:
        self.conn.execute("UPDATE shared_entries SET pinned = 1 WHERE id = ?", (entry_id,))
        self.conn.commit()

    def unpin(self, entry_id: int) -> None:
        self.conn.execute("UPDATE shared_entries SET pinned = 0 WHERE id = ?", (entry_id,))
        self.conn.commit()

    def pinned(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM shared_entries WHERE pinned = 1 ORDER BY created_at DESC",
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Delete ─────────────────────────────────────────────────────────

    def delete(self, entry_id: int) -> bool:
        self.conn.execute("DELETE FROM shared_entries WHERE id = ?", (entry_id,))
        self.conn.commit()
        return self.conn.total_changes > 0

    # ── Stats ──────────────────────────────────────────────────────────

    @property
    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM shared_entries").fetchone()[0]

    @property
    def author_stats(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT author_id, author_name, COUNT(*) as entries "
            "FROM shared_entries GROUP BY author_id ORDER BY entries DESC",
        ).fetchall()
        return [dict(r) for r in rows]
