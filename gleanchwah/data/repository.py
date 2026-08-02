"""Repository - unified CRUD layer for business.db.

All business data operations go through this module.  Skills and API
endpoints never touch SQLite directly -- they call ``repo.query(...)``,
``repo.insert_rows(...)``, etc.

Supports:
- Safe parameterised queries
- Bulk insert with auto-commit
- Table discovery via schema_registry
- Export to dict/csv
- Transaction context manager (atomic batch operations)
- Thread-safe connection access via RLock
"""

from __future__ import annotations

import csv
import io
import logging
import re
import sqlite3
import threading
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from gleanchwah.data.schema import get_connection

logger = logging.getLogger(__name__)

# Strict identifier whitelist -- table/column names are interpolated into SQL
# strings (the VALUES are parameterised), so they must be validated to block
# SQL injection via attacker-controlled identifiers.
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _check_identifier(name: str, kind: str) -> None:
    """Raise ``ValueError`` if *name* is not a safe SQL identifier."""
    if not _IDENT_RE.match(name):
        raise ValueError(f"Invalid {kind} identifier: {name!r}")


class Repository:
    """Unified CRUD for the business database.

    Thread-safe via per-instance RLock.  All mutations auto-commit unless
    wrapped in ``with repo.transaction():``.
    """

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._in_transaction = False
        self._conn: sqlite3.Connection | None = None
        # 连接配置
        self._busy_timeout: int = 5000  # 锁等待超时（毫秒）
        self._statement_timeout: int = 30000  # 查询超时（毫秒，SQLite 3.45+）

    # -- Connection -----------------------------------------------------------

    @property
    def conn(self) -> sqlite3.Connection:
        if not hasattr(self, "_conn") or self._conn is None:
            with self._lock:
                if not hasattr(self, "_conn") or self._conn is None:
                    self._conn = get_connection(self.db_path)
                    # 连接级 pragma 配置
                    self._conn.execute(f"PRAGMA busy_timeout = {self._busy_timeout}")
                    self._conn.execute("PRAGMA journal_mode = WAL")
                    self._conn.execute("PRAGMA foreign_keys = ON")
                    try:
                        self._conn.execute(f"PRAGMA statement_timeout = {self._statement_timeout}")
                    except sqlite3.OperationalError:
                        logger.debug("statement_timeout not supported (requires SQLite >= 3.45)")
        return self._conn

    def close(self) -> None:
        with self._lock:
            if hasattr(self, "_conn") and self._conn:
                self._conn.close()
                self._conn = None

    # -- Transaction support --------------------------------------------------

    @contextmanager
    def transaction(self) -> Generator[Repository, None, None]:
        """Context manager for atomic batch operations.

        Usage::

            with repo.transaction() as tx:
                tx.execute("INSERT INTO ...")
                tx.execute("UPDATE ...")
                # If any statement fails -> automatic rollback
                # On success -> automatic commit
        """
        with self._lock:
            try:
                self._in_transaction = True
                self.conn.execute("BEGIN IMMEDIATE")
                yield self
                self.conn.commit()
                logger.debug("Transaction committed")
            except Exception as _exc:
                self.conn.rollback()
                logger.exception("Transaction rolled back")
                raise
            finally:
                self._in_transaction = False

    # -- Query ----------------------------------------------------------------

    def query(
        self,
        sql: str,
        params: tuple | dict | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a SELECT and return rows as dicts."""
        with self._lock:
            cur = self.conn.execute(sql, params or ())
            rows = cur.fetchall()
            return [dict(r) for r in rows]

    def query_one(
        self,
        sql: str,
        params: tuple | dict | None = None,
    ) -> dict[str, Any] | None:
        """Execute a SELECT and return the first row or None."""
        with self._lock:
            cur = self.conn.execute(sql, params or ())
            row = cur.fetchone()
            return dict(row) if row else None

    # -- Mutations ------------------------------------------------------------

    def execute(
        self,
        sql: str,
        params: tuple | dict | None = None,
    ) -> int:
        """Run INSERT/UPDATE/DELETE. Returns lastrowid or rowcount."""
        with self._lock:
            cur = self.conn.execute(sql, params or ())
            if not self._in_transaction:
                self.conn.commit()
            return cur.lastrowid or cur.rowcount

    def insert_rows(self, table: str, rows: list[dict[str, Any]]) -> int:
        """Bulk insert. Returns number of rows inserted."""
        if not rows:
            return 0
        _check_identifier(table, "table")
        with self._lock:
            columns = list(rows[0].keys())
            for c in columns:
                _check_identifier(c, "column")
            placeholders = ", ".join(f":{c}" for c in columns)
            sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"  # nosec B608 (identifiers validated)
            cur = self.conn.executemany(sql, rows)
            if not self._in_transaction:
                self.conn.commit()
            return cur.rowcount

    def upsert_rows(
        self,
        table: str,
        rows: list[dict[str, Any]],
        conflict_cols: list[str],
    ) -> int:
        """Insert-or-replace on conflict. Returns rowcount."""
        if not rows:
            return 0
        _check_identifier(table, "table")
        for c in conflict_cols:
            _check_identifier(c, "column")
        with self._lock:
            columns = list(rows[0].keys())
            for c in columns:
                _check_identifier(c, "column")
            vals = ", ".join(f":{c}" for c in columns)
            conflict = ", ".join(conflict_cols)
            # nosec B608 (identifiers validated)
            updates = ", ".join(f"{c}=excluded.{c}" for c in columns if c not in conflict_cols)  # nosec B608 (identifiers validated)
            if updates:
                sql = (
                    f"INSERT INTO {table} ({', '.join(columns)}) "
                    f"VALUES ({vals}) "
                    f"ON CONFLICT({conflict}) DO UPDATE SET {updates}"
                )  # nosec B608 (identifiers validated)
            else:
                sql = (
                    f"INSERT INTO {table} ({', '.join(columns)}) "
                    f"VALUES ({vals}) "
                    f"ON CONFLICT({conflict}) DO NOTHING"
                )  # nosec B608 (identifiers validated)
            cur = self.conn.executemany(sql, rows)
            if not self._in_transaction:
                self.conn.commit()
            return cur.rowcount

    # -- Discovery ------------------------------------------------------------

    def tables(self) -> list[dict[str, Any]]:
        """List all business tables.

        Primary source: ``schema_registry`` (project-managed metadata).
        Fallback: infer from ``sqlite_master`` for external databases
        that don't have the registry.
        """
        # Try schema_registry first (project's own metadata source)
        try:
            row = self.query_one(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_registry'"
            )
            if row:
                registered = self.query("SELECT * FROM schema_registry ORDER BY created_at")
                if registered:
                    return registered
        except Exception as e:
            logger.debug("schema_registry lookup failed: %s", e)

        # Fallback: introspect sqlite_master + PRAGMA
        rows = self.query(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        result = []
        for r in rows:
            tname = r["name"]
            try:
                # 表名带特殊字符需要用引号包裹
                quoted = f'"{tname}"' if any(ch in tname for ch in " -") else tname
                col_rows = self.query(f"PRAGMA table_info({quoted})")
                cols = [
                    {"name": c["name"], "type": c["type"], "is_measure": False} for c in col_rows
                ]
                result.append(
                    {
                        "table_name": tname,
                        "columns_json": __import__("json").dumps(cols, ensure_ascii=False),
                        "description": "Auto-inferred from sqlite_master",
                    }
                )
            except Exception as e:
                logger.warning("Failed to introspect table %s: %s", tname, e)
        return result

    def columns(self, table: str) -> list[dict[str, Any]]:
        """Return column metadata for *table*.

        Primary: schema_registry's ``columns_json`` (richer metadata).
        Fallback: PRAGMA table_info for external databases.
        """
        _check_identifier(table, "table")
        # Try schema_registry first
        try:
            row = self.query_one(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_registry'"
            )
            if row:
                reg_row = self.query_one(
                    "SELECT columns_json FROM schema_registry WHERE table_name = ?",
                    (table,),
                )
                if reg_row:
                    import json

                    return json.loads(reg_row["columns_json"])
        except Exception as e:
            logger.debug("schema_registry columns lookup failed: %s", e)

        # Fallback: PRAGMA table_info
        rows = self.query(f"PRAGMA table_info({table})")
        return [
            {
                "name": r["name"],
                "type": r["type"],
                "comment": "",
                "is_measure": False,
            }
            for r in rows
        ]

    # -- Export ---------------------------------------------------------------

    def export_csv(
        self,
        sql: str,
        params: tuple | dict | None = None,
    ) -> str:
        """Export query result as CSV string."""
        rows = self.query(sql, params)
        if not rows:
            return ""
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
        return buf.getvalue()
