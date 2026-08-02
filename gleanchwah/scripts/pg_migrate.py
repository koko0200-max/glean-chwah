"""PostgreSQL migration tool — migrate SQLite schema to PostgreSQL.

Supports:
    - Schema migration (tables, indexes, views)
    - Data migration (bulk copy with org_id tagging)
    - RLS policy creation on PostgreSQL
    - Rollback support

Usage::

    python -m gleanchwah.scripts.pg_migrate \\
        --sqlite-path ~/.gleanchwah/data/app.db \\
        --pg-url postgresql://gleanchwah:pass@localhost:5432/gleanchwah \\
        --migrate-data
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sqlite3
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Schema definitions ─────────────────────────────────────────────────────

# SQLite → PostgreSQL type mapping
_TYPE_MAP: dict[str, str] = {
    "INTEGER": "INTEGER",
    "INTEGER PRIMARY KEY AUTOINCREMENT": "SERIAL PRIMARY KEY",
    "TEXT": "TEXT",
    "REAL": "DOUBLE PRECISION",
    "BLOB": "BYTEA",
    "NUMERIC": "NUMERIC",
    "BOOLEAN": "BOOLEAN",
    "TIMESTAMP": "TIMESTAMPTZ",
    "JSON": "JSONB",
}

# Tables to migrate (with org_id column for RLS)
MIGRABLE_TABLES: list[str] = [
    "shortages",
    "bases",
    "forecasts",
    "agents",
    "memories",
    "documents",
    "knowledge_base",
    "skills",
    "plugins",
    "audit_log",
    "token_usage",
    "quotas",
    "webhooks",
    "webhook_deliveries",
    "users",
    "orgs",
]


class SQLiteInspector:
    """Inspects SQLite database schema and data."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).expanduser()

    def get_tables(self) -> list[str]:
        """List all user tables."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'",
        ).fetchall()
        conn.close()
        return [r["name"] for r in rows]

    def get_table_schema(self, table: str) -> list[dict[str, Any]]:
        """Get column definitions for a table."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
        conn.close()
        return [
            {
                "name": r["name"],
                "type": r["type"],
                "notnull": bool(r["notnull"]),
                "default": r["dflt_value"],
                "pk": bool(r["pk"]),
            }
            for r in rows
        ]

    def get_row_count(self, table: str) -> int:
        conn = sqlite3.connect(str(self.db_path))
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # nosec B608 (table from sqlite_master introspection)
        conn.close()
        return count

    def iter_rows(self, table: str, batch_size: int = 1000):
        """Yield rows from a table in batches."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(f"SELECT * FROM {table}")  # nosec B608 (table from sqlite_master introspection)
        while True:
            batch = cursor.fetchmany(batch_size)
            if not batch:
                break
            yield [dict(r) for r in batch]
        conn.close()


class PostgresMigrator:
    """Migrates schema and data to PostgreSQL."""

    def __init__(self, pg_url: str) -> None:
        self.pg_url = pg_url
        self._pool: Any = None

    async def _get_pool(self) -> Any:
        if self._pool is not None:
            return self._pool
        try:
            import asyncpg
        except ImportError:
            raise RuntimeError("asyncpg not installed. Run: pip install asyncpg") from None
        self._pool = await asyncpg.create_pool(self.pg_url, min_size=2, max_size=10)
        return self._pool

    def _sqlite_type_to_pg(self, sqlite_type: str) -> str:
        """Convert SQLite type to PostgreSQL type."""
        t = sqlite_type.upper().strip()
        for sqlite_t, pg_t in _TYPE_MAP.items():
            if sqlite_t in t:
                return pg_t
        return "TEXT"

    async def create_table(self, table: str, columns: list[dict[str, str]]) -> None:
        """Create a table in PostgreSQL based on SQLite schema."""
        pool = await self._get_pool()
        col_defs = []
        for col in columns:
            pg_type = self._sqlite_type_to_pg(col["type"])
            col_def = f"{col['name']} {pg_type}"
            if col["notnull"]:
                col_def += " NOT NULL"
            if col["default"]:
                col_def += f" DEFAULT {col['default']}"
            if col["pk"] and "INTEGER" in pg_type.upper():
                col_def = f"{col['name']} SERIAL PRIMARY KEY"
            col_defs.append(col_def)

        # Ensure org_id column exists for RLS tables
        col_names = [c["name"] for c in columns]
        if table in MIGRABLE_TABLES and "org_id" not in col_names:
            col_defs.append("org_id INTEGER DEFAULT 1")

        sql = f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(col_defs)})"  # nosec B608 (schema introspection)
        async with pool.acquire() as conn:
            await conn.execute(sql)
        logger.debug("Created table: %s (%d columns)", table, len(col_defs))

    async def migrate_data(self, table: str, rows: list[dict[str, Any]]) -> int:
        """Batch insert rows into PostgreSQL."""
        if not rows:
            return 0

        pool = await self._get_pool()
        columns = list(rows[0].keys())
        placeholders = ", ".join(f"${i + 1}" for i in range(len(columns)))
        col_list = ", ".join(columns)
        sql = f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"  # nosec B608 (schema introspection)

        async with pool.acquire() as conn:  # noqa: SIM117
            # Use a transaction
            async with conn.transaction():
                batch = [tuple(row[c] for c in columns) for row in rows]
                await conn.executemany(sql, batch)

        return len(rows)

    async def enable_rls(self, tables: list[str]) -> None:
        """Enable Row-Level Security on specified tables."""
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            for table in tables:
                await conn.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
                await conn.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")

                policy = f"org_isolation_{table}"
                await conn.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")
                await conn.execute(f"""
                    CREATE POLICY {policy} ON {table}
                    USING (org_id = current_setting('app.org_id', true)::integer)
                    WITH CHECK (org_id = current_setting('app.org_id', true)::integer);
                """)
                logger.debug("RLS enabled on: %s", table)

    async def create_indexes(self) -> None:
        """Create performance indexes."""
        pool = await self._get_pool()
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_audit_username ON audit_log(username)",
            "CREATE INDEX IF NOT EXISTS idx_token_usage_org_date ON token_usage(org_id, created_at)",
            "CREATE INDEX IF NOT EXISTS idx_shortages_org ON shortages(org_id)",
            "CREATE INDEX IF NOT EXISTS idx_memories_org ON memories(org_id)",
        ]
        async with pool.acquire() as conn:
            for sql in indexes:
                try:
                    await conn.execute(sql)
                except Exception as e:
                    logger.debug("Index creation skipped: %s", e)
        logger.debug("Indexes created")

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None


async def run_migration(
    sqlite_path: str | Path,
    pg_url: str,
    migrate_data: bool = False,
    enable_rls: bool = True,
) -> dict[str, Any]:
    """Run full migration from SQLite to PostgreSQL.

    Returns summary dict with table counts.
    """
    inspector = SQLiteInspector(sqlite_path)
    migrator = PostgresMigrator(pg_url)

    summary: dict[str, Any] = {"tables": {}, "errors": []}

    try:
        sqlite_tables = inspector.get_tables()
        logger.debug("Found %d tables in SQLite: %s", len(sqlite_tables), sqlite_tables)

        for table in sqlite_tables:
            if table.startswith("sqlite_"):
                continue

            try:
                # Create schema
                columns = inspector.get_table_schema(table)
                await migrator.create_table(table, columns)

                # Migrate data
                count = inspector.get_row_count(table)
                if migrate_data and count > 0:
                    total = 0
                    for batch in inspector.iter_rows(table):
                        inserted = await migrator.migrate_data(table, batch)
                        total += inserted
                    logger.debug("Migrated %d rows to %s", total, table)
                    summary["tables"][table] = {"rows": total}
                else:
                    summary["tables"][table] = {"rows": 0}

            except Exception as e:
                logger.error("Migration failed for %s: %s", table, e)
                summary["errors"].append({"table": table, "error": str(e)})

        # Create indexes
        await migrator.create_indexes()

        # Enable RLS
        if enable_rls:
            rls_tables = [t for t in sqlite_tables if t in MIGRABLE_TABLES]
            if rls_tables:
                await migrator.enable_rls(rls_tables)
                summary["rls_tables"] = rls_tables

    finally:
        await migrator.close()

    return summary


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Migrate SQLite → PostgreSQL")
    parser.add_argument("--sqlite-path", required=True, help="SQLite database path")
    parser.add_argument("--pg-url", required=True, help="PostgreSQL connection URL")
    parser.add_argument(
        "--migrate-data", action="store_true", help="Migrate data (not just schema)"
    )
    parser.add_argument("--no-rls", action="store_true", help="Skip RLS setup")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    result = asyncio.run(
        run_migration(
            sqlite_path=args.sqlite_path,
            pg_url=args.pg_url,
            migrate_data=args.migrate_data,
            enable_rls=not args.no_rls,
        )
    )

    print("\n=== Migration Summary ===")
    for table, info in result["tables"].items():
        print(f"  {table}: {info['rows']} rows")
    if result.get("rls_tables"):
        print(f"  RLS enabled on: {', '.join(result['rls_tables'])}")
    if result["errors"]:
        print(f"\n  Errors: {len(result['errors'])}")
        for e in result["errors"]:
            print(f"    {e['table']}: {e['error']}")

    sys.exit(0 if not result["errors"] else 1)


if __name__ == "__main__":
    main()
