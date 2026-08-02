"""db_query - Execute SQL queries against SQLite databases."""

from __future__ import annotations

import os
import sqlite3
from typing import Any

skill_meta = {
    "name": "db_query",
    "description": "Execute SQL queries against SQLite databases",
    "category": "data",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Execute SQL queries against a database.

    Args:
      - db_path (str): Path to SQLite database file
      - query (str): SQL query to execute
      - params (list or dict): Query parameters (optional)
      - action (str): "query" (default), "tables", "schema", "list_databases"
      - limit (int): Max rows to return for SELECT (default 100)

    Config (context["config"]):
      - db.default_path: Default database path if db_path not provided
    """
    db_path = args.get("db_path", "")
    query = args.get("query", "")
    params = args.get("params")
    action = args.get("action", "query")
    limit = int(args.get("limit", 100))
    logger = context.get("logger")

    config = context.get("config", {})
    if not db_path:
        db_path = config.get("db", {}).get("default_path", "")

    if logger:
        logger.debug("db_query: action=%s db=%s", action, db_path)

    try:
        if action == "list_databases":
            return _list_databases(db_path, logger)
        elif action == "tables":
            if not db_path:
                return "❌ No database path specified."
            return _list_tables(db_path, logger)
        elif action == "schema":
            if not db_path:
                return "❌ No database path specified."
            return _show_schema(db_path, logger)
        elif action == "query":
            if not db_path:
                return "❌ No database path specified."
            if not query:
                return "❌ No SQL query provided."
            return _execute_query(db_path, query, params, limit, logger)
        else:
            return f"❌ Unknown action '{action}'"
    except Exception as e:
        return f"❌ db_query error: {e}"


def _connect(db_path: str) -> sqlite3.Connection:
    """Create a connection with row factory."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _list_databases(default_path: str, logger: Any) -> str:
    """List available SQLite databases. Currently shows default or specified."""
    if default_path and os.path.exists(default_path):
        size = os.path.getsize(default_path)
        return f"📂 Default database: {default_path} ({_fmt_size(size)})"
    return "📂 No databases configured. Use db_path argument."


def _list_tables(db_path: str, logger: Any) -> str:
    if not os.path.exists(db_path):
        return f"❌ Database not found: {db_path}"

    conn = _connect(db_path)
    try:
        cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [row["name"] for row in cursor.fetchall()]
        if not tables:
            return f"📋 No tables found in {db_path}"
        return f"📋 Tables in {db_path}:\n" + "\n".join(f"  - {t}" for t in tables)
    finally:
        conn.close()


def _show_schema(db_path: str, logger: Any) -> str:
    if not os.path.exists(db_path):
        return f"❌ Database not found: {db_path}"

    conn = _connect(db_path)
    try:
        cursor = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL",
        )
        schemas = cursor.fetchall()
        if not schemas:
            return f"📋 No tables found in {db_path}"

        lines = [f"📋 Schema for {db_path}:"]
        for row in schemas:
            lines.append(f"\n--- {row['name']} ---")
            lines.append(row["sql"])
        return "\n".join(lines)
    finally:
        conn.close()


def _execute_query(db_path: str, query: str, params: Any, limit: int, logger: Any) -> str:
    if not os.path.exists(db_path):
        return f"❌ Database not found: {db_path}"

    # Safety: only allow SELECT queries on non-memory databases
    query_upper = query.strip().upper()
    if not query_upper.startswith("SELECT"):
        return "❌ Only SELECT queries are allowed for safety."

    conn = _connect(db_path)
    try:
        if params:
            if isinstance(params, list) or isinstance(params, dict):  # noqa: SIM101
                cursor = conn.execute(query, params)
            else:
                return "❌ params must be a list or dict"
        else:
            cursor = conn.execute(query)

        rows = cursor.fetchmany(limit)
        if not rows:
            return "📊 Query returned no results."

        # Build output
        headers = [desc[0] for desc in cursor.description]
        col_widths = {h: len(str(h)) for h in headers}
        for row in rows:
            for i, h in enumerate(headers):
                val = str(row[i]) if row[i] is not None else "NULL"
                col_widths[h] = max(col_widths[h], len(val))

        header_line = " | ".join(h.ljust(col_widths[h]) for h in headers)
        separator = "-+-".join("-" * col_widths[h] for h in headers)
        lines = [f"| {header_line} |", f"| {separator} |"]

        for row in rows:
            vals = []
            for i, h in enumerate(headers):
                val = str(row[i]) if row[i] is not None else "NULL"
                vals.append(val.ljust(col_widths[h]))
            lines.append(f"| {' | '.join(vals)} |")

        summary = f"\n\n📊 {len(rows)} row(s)"
        if cursor.fetchone() is not None:
            summary += " (truncated, use LIMIT in query)"

        return "\n".join(lines) + summary

    finally:
        conn.close()


def _fmt_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"
