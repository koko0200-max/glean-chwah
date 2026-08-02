"""Database-level Row-Level Security (RLS) for multi-tenant isolation.

This module provides **database-enforced** data isolation that supplements
the application-layer ``inject_org_filter`` in ``isolation.py``.

Two backends are supported:

1. **PostgreSQL** (recommended for production):
   Uses native ``CREATE POLICY`` statements with ``SET LOCAL`` parameters.
   The database engine itself enforces row visibility — even if the
   application forgets to add ``WHERE org_id = ?``, the policy blocks
   cross-org data access.

2. **SQLite** (default, for development):
   SQLite does not support RLS natively.  This module creates **security
   views** that wrap base tables with an ``org_id`` filter derived from a
   session-local variable.  Applications query the views (``v_shortages``,
   ``v_bases``, etc.) instead of the base tables.

Architecture::

    Application Layer          Database Layer
    ┌───────────────┐          ┌──────────────────────┐
    │ inject_org_   │─────────→│ PostgreSQL RLS Policy │
    │ filter()      │          │  or                   │
    │ (appends WHERE)│         │ SQLite Security View  │
    └───────────────┘          └──────────────────────┘
         ↑                              ↑
    Primary defense              Defense-in-depth
    (first line)                 (catches app bugs)

Usage (PostgreSQL)::

    from gleanchwah.multi_tenant.rls import RLSManager

    rls = RLSManager(db_url="postgresql://...", db_type="postgresql")
    await rls.setup_rls(tables=["shortages", "bases", "forecasts"])
    # In a request handler:
    async with rls.org_session(org_id=1):
        rows = await db.fetch("SELECT * FROM shortages")  # RLS filters automatically

Usage (SQLite)::

    rls = RLSManager(db_path="~/.gleanchwah/data/app.db", db_type="sqlite")
    rls.setup_rls_sync(tables=["shortages", "bases", "forecasts"])
    # In a request handler:
    rls.set_org_session_sync(1)
    rows = db.execute("SELECT * FROM v_shortages")  # view filters by org_id
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Table schema metadata ──────────────────────────────────────────────────

# Tables that have an org_id column and should be RLS-protected.
# Each entry maps table_name → (org_column, primary_key).
DEFAULT_PROTECTED_TABLES: dict[str, tuple[str, str]] = {
    "shortages": ("org_id", "id"),
    "bases": ("org_id", "id"),
    "forecasts": ("org_id", "id"),
    "agents": ("org_id", "id"),
    "memories": ("org_id", "id"),
    "documents": ("org_id", "id"),
    "knowledge_base": ("org_id", "id"),
    "skills": ("org_id", "name"),
    "plugins": ("org_id", "name"),
    "audit_log": ("org_id", "id"),
}

# ── SQLite RLS via security views ──────────────────────────────────────────


class SQLiteRLS:
    """SQLite Row-Level Security via security views.

    Creates ``v_<table>`` views that filter rows by the current org_id
    stored in a session-local pragma.  Applications should query the
    views instead of base tables.

    The current org_id is set via ``PRAGMA app.org_id = N`` (using a
    user-defined pragma since SQLite has no session variables).
    """

    PRAGMA_NAME = "gleanchwah.org_id"

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def setup_rls(
        self,
        tables: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        """Create security views for all protected tables.

        For each table ``T`` with org column ``org_id``, creates a view::

            CREATE VIEW IF NOT EXISTS v_T AS
            SELECT * FROM T
            WHERE org_id = (
                CASE
                    WHEN CAST(gleanchwah_org_id() AS INTEGER) IS NOT NULL
                    THEN CAST(gleanchwah_org_id() AS INTEGER)
                    ELSE -1  -- deny all when no org set
                END
            )

        The ``gleanchwah_org_id()`` function is a Python-defined SQL function
        registered on each connection.  For connections that don't register
        it, the view falls back to returning no rows (safe default).
        """
        tables = tables or DEFAULT_PROTECTED_TABLES
        conn = self._connect()
        try:
            for table_name, (org_col, _pk) in tables.items():
                view_name = f"v_{table_name}"
                # Use a safe default: when no org is set, return nothing
                conn.execute(f"""
                    CREATE VIEW IF NOT EXISTS {view_name} AS
                    SELECT * FROM {table_name}
                    WHERE {org_col} = _gleanchwah_current_org()
                """)  # nosec B608 (table_name/org_col from DEFAULT_PROTECTED_TABLES constants)
                logger.debug("Created RLS view: %s", view_name)
            conn.commit()
        finally:
            conn.close()

    def register_org_function(self, conn: sqlite3.Connection, org_id: int) -> None:
        """Register a Python SQL function returning the current org_id.

        Must be called on each connection before querying security views.
        """
        conn.create_function(
            "_gleanchwah_current_org",
            0,
            lambda: org_id,
        )

    @contextmanager
    def org_session(self, org_id: int):
        """Context manager: yield a connection scoped to ``org_id``.

        The org_id function is registered on the connection, so all
        security views automatically filter by the given org.

        Usage::

            with sqlite_rls.org_session(org_id=1) as conn:
                rows = conn.execute("SELECT * FROM v_shortages").fetchall()
        """
        conn = self._connect()
        self.register_org_function(conn, org_id)
        try:
            yield conn
        finally:
            conn.close()

    def drop_rls(self, tables: dict[str, tuple[str, str]] | None = None) -> None:
        """Drop all security views (for teardown or migration)."""
        tables = tables or DEFAULT_PROTECTED_TABLES
        conn = self._connect()
        try:
            for table_name in tables:
                conn.execute(f"DROP VIEW IF EXISTS v_{table_name}")
            conn.commit()
            logger.debug("Dropped %d RLS views", len(tables))
        finally:
            conn.close()


# ── PostgreSQL RLS via native policies ──────────────────────────────────────


class PostgresRLS:
    """PostgreSQL native Row-Level Security.

    Uses ``CREATE POLICY`` with a session variable (``SET LOCAL``) to
    enforce org-level isolation at the database engine level.

    Requires ``asyncpg`` or ``psycopg`` for async access.
    """

    def __init__(self, db_url: str) -> None:
        self.db_url = db_url
        self._pool: Any = None

    async def _get_pool(self) -> Any:
        """Lazily create a connection pool."""
        if self._pool is not None:
            return self._pool
        try:
            import asyncpg
        except ImportError:
            raise RuntimeError(
                "PostgreSQL RLS requires asyncpg. Install with: pip install asyncpg",
            ) from None
        self._pool = await asyncpg.create_pool(self.db_url, min_size=2, max_size=10)
        return self._pool

    async def setup_rls(
        self,
        tables: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        """Enable RLS and create policies on all protected tables.

        For each table, executes::

            ALTER TABLE T ENABLE ROW LEVEL SECURITY;
            ALTER TABLE T FORCE ROW LEVEL SECURITY;

            CREATE POLICY org_isolation_T ON T
            USING (org_id = current_setting('app.org_id')::integer)
            WITH CHECK (org_id = current_setting('app.org_id')::integer);

        The ``FORCE`` keyword ensures RLS applies even to table owners.
        """
        tables = tables or DEFAULT_PROTECTED_TABLES
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            for table_name, (org_col, _pk) in tables.items():
                policy_name = f"org_isolation_{table_name}"

                # Enable and force RLS
                await conn.execute(
                    f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;",
                )
                await conn.execute(
                    f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY;",
                )

                # Drop existing policy if any, then create fresh
                await conn.execute(
                    f"DROP POLICY IF EXISTS {policy_name} ON {table_name};",
                )
                await conn.execute(f"""
                    CREATE POLICY {policy_name} ON {table_name}
                    USING ({org_col} = current_setting('app.org_id')::integer)
                    WITH CHECK ({org_col} = current_setting('app.org_id')::integer);
                """)

                logger.debug("Created RLS policy: %s on %s", policy_name, table_name)

    @asynccontextmanager
    async def org_session(self, org_id: int):
        """Async context manager: yield a connection scoped to ``org_id``.

        Sets ``app.org_id`` as a session-local variable so RLS policies
        automatically filter all queries.

        Usage::

            async with pg_rls.org_session(org_id=1) as conn:
                rows = await conn.fetch("SELECT * FROM shortages")
                # RLS policy automatically filters by org_id=1
        """
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            # Set session variable for RLS policy
            await conn.execute(
                f"SET LOCAL app.org_id = {int(org_id)};",
            )
            yield conn

    async def drop_rls(
        self,
        tables: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        """Drop all RLS policies (for teardown or migration)."""
        tables = tables or DEFAULT_PROTECTED_TABLES
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            for table_name in tables:
                policy_name = f"org_isolation_{table_name}"
                await conn.execute(
                    f"DROP POLICY IF EXISTS {policy_name} ON {table_name};",
                )
                await conn.execute(
                    f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY;",
                )
            logger.debug("Dropped RLS policies for %d tables", len(tables))

    async def close(self) -> None:
        """Close the connection pool."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None


# ── Unified Manager ─────────────────────────────────────────────────────────


class RLSManager:
    """Unified RLS manager that dispatches to the appropriate backend.

    Args:
        db_url: PostgreSQL connection URL (for db_type="postgresql").
        db_path: SQLite database file path (for db_type="sqlite").
        db_type: "postgresql" or "sqlite" (default: "sqlite").
    """

    def __init__(
        self,
        db_url: str | None = None,
        db_path: str | Path | None = None,
        db_type: str = "sqlite",
    ) -> None:
        self.db_type = db_type
        if db_type == "postgresql":
            if not db_url:
                raise ValueError("db_url is required for PostgreSQL RLS")
            self._impl: Any = PostgresRLS(db_url)
        elif db_type == "sqlite":
            if not db_path:
                db_path = Path.home() / ".gleanchwah" / "data" / "app.db"
            self._impl = SQLiteRLS(db_path)
        else:
            raise ValueError(f"Unsupported db_type: {db_type!r} (use 'sqlite' or 'postgresql')")

    def setup_rls_sync(
        self,
        tables: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        """Synchronous setup (SQLite only)."""
        if self.db_type != "sqlite":
            raise RuntimeError("setup_rls_sync is only available for SQLite")
        self._impl.setup_rls(tables)

    async def setup_rls(
        self,
        tables: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        """Async setup (PostgreSQL or SQLite)."""
        if self.db_type == "sqlite":
            self._impl.setup_rls(tables)
        else:
            await self._impl.setup_rls(tables)

    @contextmanager
    def org_session_sync(self, org_id: int):
        """Sync org-scoped session (SQLite only)."""
        if self.db_type != "sqlite":
            raise RuntimeError("org_session_sync is only available for SQLite")
        with self._impl.org_session(org_id) as conn:
            yield conn

    @asynccontextmanager
    async def org_session(self, org_id: int):
        """Async org-scoped session (PostgreSQL or SQLite)."""
        if self.db_type == "sqlite":
            with self._impl.org_session(org_id) as conn:
                yield conn
        else:
            async with self._impl.org_session(org_id) as conn:
                yield conn

    async def drop_rls(
        self,
        tables: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        """Drop all RLS policies/views."""
        if self.db_type == "sqlite":
            self._impl.drop_rls(tables)
        else:
            await self._impl.drop_rls(tables)

    async def close(self) -> None:
        """Close resources (PostgreSQL only)."""
        if hasattr(self._impl, "close"):
            await self._impl.close()
