"""knowledge_base - RAG-style document indexing and search using SQLite FTS5."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

skill_meta = {
    "name": "knowledge_base",
    "description": "RAG-style document indexing and search via SQLite FTS5",
    "category": "data",
    "version": "1.0.0",
}

DB_DIR = Path.home() / ".gleanchwah"
DB_PATH = DB_DIR / "knowledge_base.db"


def _get_db() -> sqlite3.Connection:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    # Enable FTS5
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            source TEXT DEFAULT '',
            content TEXT NOT NULL,
            metadata TEXT DEFAULT '{}',
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
            title, content, content=documents, content_rowid=id
        )
    """)
    # Triggers to keep FTS in sync
    conn.executescript("""
        CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents BEGIN
            INSERT INTO documents_fts(rowid, title, content)
            VALUES (new.id, new.title, new.content);
        END;
        CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents BEGIN
            INSERT INTO documents_fts(documents_fts, rowid, title, content)
            VALUES ('delete', old.id, old.title, old.content);
        END;
        CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE ON documents BEGIN
            INSERT INTO documents_fts(documents_fts, rowid, title, content)
            VALUES ('delete', old.id, old.title, old.content);
            INSERT INTO documents_fts(rowid, title, content)
            VALUES (new.id, new.title, new.content);
        END;
    """)
    conn.commit()
    return conn


# ── Action handlers ────────────────────────────────────────────────────────


def _do_index(conn: sqlite3.Connection, args: dict) -> str:
    title = args.get("title", "")
    content = args.get("content", "")
    if not title or not content:
        return "❌ title and content are required."
    source = args.get("source", "")
    metadata = json.dumps(args.get("metadata", {}))
    conn.execute(
        "INSERT INTO documents (title, source, content, metadata) VALUES (?, ?, ?, ?)",
        (title, source, content, metadata),
    )
    conn.commit()
    doc_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    return f"✅ Indexed '{title}' (ID: {doc_id}, {len(content)} chars)"


def _do_index_file(conn: sqlite3.Connection, args: dict) -> str:
    file_path = args.get("path", "")
    if not file_path or not os.path.exists(file_path):
        return f"❌ File not found: {file_path}"
    with open(file_path, encoding="utf-8") as f:
        content = f.read()
    title = args.get("title", Path(file_path).name)
    source = str(Path(file_path).resolve())
    conn.execute(
        "INSERT INTO documents (title, source, content, metadata) VALUES (?, ?, ?, ?)",
        (title, source, content, "{}"),
    )
    conn.commit()
    doc_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    return f"✅ Indexed '{title}' from {file_path} (ID: {doc_id}, {len(content)} chars)"


def _do_search(conn: sqlite3.Connection, args: dict) -> str:
    query = args.get("query", "")
    limit = int(args.get("limit", 10))
    if not query:
        return "❌ Search query required."
    safe_query = query.replace('"', '""')
    cursor = conn.execute(
        """SELECT d.id, d.title, d.source, d.created_at,
                  snippet(documents_fts, 1, '<<<', '>>>', '...', 48) AS snippet
           FROM documents_fts f
           JOIN documents d ON d.id = f.rowid
           WHERE documents_fts MATCH ?
           ORDER BY rank
           LIMIT ?""",
        (safe_query, limit),
    )
    results = cursor.fetchall()
    if not results:
        return f"🔍 No results for '{query}'."
    lines = [f"🔍 Search results for '{query}':"]
    for r in results:
        lines.append(
            f"\n[{r['id']}] **{r['title']}**\n    Source: {r['source']}\n    {r['snippet']}",
        )
    return "\n".join(lines)


def _do_list(conn: sqlite3.Connection) -> str:
    cursor = conn.execute(
        "SELECT id, title, source, length(content) as size, "
        "created_at FROM documents ORDER BY created_at DESC",
    )
    docs = cursor.fetchall()
    if not docs:
        return "📋 Knowledge base is empty."
    lines = [f"📋 Knowledge Base ({len(docs)} documents):"]
    for d in docs:
        lines.append(
            f"  [{d['id']}] {d['title']} ({_fmt_size(d['size'])}) — {d['created_at']}",
        )
    return "\n".join(lines)


def _do_delete(conn: sqlite3.Connection, args: dict) -> str:
    doc_id = args.get("doc_id")
    if not doc_id:
        return "❌ doc_id required."
    conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    conn.commit()
    return f"✅ Deleted document #{doc_id}"


def _do_stats(conn: sqlite3.Connection) -> str:
    cursor = conn.execute(
        "SELECT COUNT(*) as count, SUM(length(content)) as total_size FROM documents",
    )
    stats = cursor.fetchone()
    count = stats["count"] or 0
    total_size = stats["total_size"] or 0
    return f"📊 Knowledge Base Stats:\n  Documents: {count}\n  Total size: {_fmt_size(total_size)}"


# ── Dispatch table ─────────────────────────────────────────────────────────

_ACTIONS = {
    "index": _do_index,
    "index_file": _do_index_file,
    "search": _do_search,
    "list": lambda conn, args: _do_list(conn),
    "delete": _do_delete,
    "stats": lambda conn, args: _do_stats(conn),
}


# ── Main entry point ───────────────────────────────────────────────────────


async def execute(args: dict, context: dict) -> str:
    """Knowledge base: index documents and search with FTS5.

    Actions:
      - index: Index a document (text content)
      - index_file: Index a text/markdown file
      - search: Full-text search
      - list: List all indexed documents
      - delete: Remove a document by ID
      - stats: Get KB statistics
    """
    action = args.get("action", "list")
    logger = context.get("logger")
    if logger:
        logger.debug("knowledge_base: action=%s", action)

    handler = _ACTIONS.get(action)
    if handler is None:
        return f"❌ Unknown action '{action}'"

    try:
        conn = _get_db()
        return handler(conn, args)
    except sqlite3.OperationalError as e:
        if "FTS5" in str(e):
            return "❌ FTS5 not available in this SQLite build. Rebuild SQLite with FTS5 support."
        return f"❌ Database error: {e}"
    except Exception as e:
        return f"❌ knowledge_base error: {e}"
    finally:
        conn.close()


def _fmt_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"
