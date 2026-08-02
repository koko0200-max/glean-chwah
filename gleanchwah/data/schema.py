"""Business data layer — schema definitions and automatic migration.

Each migration is a plain SQL string.  New tables are added by appending
to the ``MIGRATIONS`` list below.  ``auto_migrate()`` compares the
current ``PRAGMA user_version`` against the list length and runs any
missing steps in order.

Design principle:
    - All business tables live in one ``business.db``.
    - ``schema_registry`` is the self-describing catalogue — query it to
      discover available tables at runtime.
    - Adding a new scenario (procurement, quality, orders, ...) is a
      one-liner: append a ``CREATE TABLE IF NOT EXISTS`` to the list.
"""

from __future__ import annotations

import logging
import sqlite3

logger = logging.getLogger(__name__)

# ── Public API ──────────────────────────────────────────────────────────────

MIGRATIONS: list[str] = [
    # v1 — core dimensions + schema registry
    """
    CREATE TABLE IF NOT EXISTS schema_registry (
        table_name   TEXT PRIMARY KEY,
        version      INTEGER NOT NULL DEFAULT 1,
        description  TEXT NOT NULL DEFAULT '',
        columns_json TEXT NOT NULL DEFAULT '[]',
        created_at   TEXT NOT NULL DEFAULT (datetime('now'))
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS bases (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        code    TEXT    NOT NULL UNIQUE,
        name    TEXT    NOT NULL,
        region  TEXT    NOT NULL DEFAULT '',
        status  TEXT    NOT NULL DEFAULT 'active'   -- active | inactive
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS products (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        sku       TEXT    NOT NULL UNIQUE,
        name      TEXT    NOT NULL,
        category  TEXT    NOT NULL DEFAULT '',
        unit      TEXT    NOT NULL DEFAULT '个',
        status    TEXT    NOT NULL DEFAULT 'active'
    );
    """,
    # v2 — shipments
    """
    CREATE TABLE IF NOT EXISTS shipments (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        base_id     INTEGER NOT NULL REFERENCES bases(id),
        product_id  INTEGER NOT NULL REFERENCES products(id),
        order_date  TEXT    NOT NULL,         -- YYYY-MM-DD
        ship_date   TEXT,                     -- YYYY-MM-DD
        quantity    REAL    NOT NULL DEFAULT 0,
        status      TEXT    NOT NULL DEFAULT 'pending',  -- pending|shipped|delivered|cancelled
        notes       TEXT    DEFAULT '',
        created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
    );
    """,
    # v3 — shortages
    """
    CREATE TABLE IF NOT EXISTS shortages (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        base_id         INTEGER NOT NULL REFERENCES bases(id),
        product_id      INTEGER NOT NULL REFERENCES products(id),
        period          TEXT    NOT NULL,     -- YYYY-MM
        shortage_qty    REAL    NOT NULL DEFAULT 0,
        shortage_rate   REAL    NOT NULL DEFAULT 0,
        reason          TEXT    DEFAULT '',
        severity        TEXT    DEFAULT 'medium',  -- low|medium|high|critical
        created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
    );
    """,
    # v4 — freight
    """
    CREATE TABLE IF NOT EXISTS freight (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        base_id       INTEGER NOT NULL REFERENCES bases(id),
        period        TEXT    NOT NULL,       -- YYYY-MM
        route         TEXT    DEFAULT '',
        distance_km   REAL    DEFAULT 0,
        total_cost    REAL    NOT NULL DEFAULT 0,
        cost_per_unit REAL    DEFAULT 0,
        carrier       TEXT    DEFAULT '',
        notes         TEXT    DEFAULT '',
        created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
    );
    """,
    # v5 — register tables in schema_registry
    """
    INSERT OR IGNORE INTO schema_registry (table_name, version, description, columns_json) VALUES

    ('schema_registry', 1, '元数据表 — 记录所有业务表的结构',
     '[{"name":"table_name","type":"TEXT"},{"name":"version","type":"INTEGER"},{"name":"description","type":"TEXT"},{"name":"columns_json","type":"TEXT"},{"name":"created_at","type":"TEXT"}]'),

    ('bases', 1, '基地/公司维度',
     '[{"name":"code","type":"TEXT"},{"name":"name","type":"TEXT"},{"name":"region","type":"TEXT"},{"name":"status","type":"TEXT"}]'),

    ('products', 1, '产品 SPU/SKU 维度',
     '[{"name":"sku","type":"TEXT"},{"name":"name","type":"TEXT"},{"name":"category","type":"TEXT"},{"name":"unit","type":"TEXT"},{"name":"status","type":"TEXT"}]'),

    ('shipments', 1, '发货记录',
     '[{"name":"base_id","type":"INTEGER"},{"name":"product_id","type":"INTEGER"},{"name":"order_date","type":"TEXT"},{"name":"ship_date","type":"TEXT"},{"name":"quantity","type":"REAL"},{"name":"status","type":"TEXT"}]'),

    ('shortages', 1, '缺货数据',
     '[{"name":"base_id","type":"INTEGER"},{"name":"product_id","type":"INTEGER"},{"name":"period","type":"TEXT"},{"name":"shortage_qty","type":"REAL"},{"name":"shortage_rate","type":"REAL"},{"name":"reason","type":"TEXT"},{"name":"severity","type":"TEXT"}]'),

    ('freight', 1, '运费数据',
     '[{"name":"base_id","type":"INTEGER"},{"name":"period","type":"TEXT"},{"name":"route","type":"TEXT"},{"name":"distance_km","type":"REAL"},{"name":"total_cost","type":"REAL"},{"name":"cost_per_unit","type":"REAL"},{"name":"carrier","type":"TEXT"}]');
    """,
]


def auto_migrate(db_path: str) -> int:
    """Run all pending migrations on *db_path*.

    Uses ``PRAGMA user_version`` as a simple migration counter.  Each
    entry in ``MIGRATIONS`` corresponds to one version step (1-indexed).

    Returns:
        The new ``user_version`` after migration.
    """
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")

    current = conn.execute("PRAGMA user_version").fetchone()[0]
    target = len(MIGRATIONS)

    if current >= target:
        conn.close()
        return current

    logger.debug("Migrating %s: v%d → v%d (%d steps)", db_path, current, target, target - current)
    for i in range(current, target):
        try:
            conn.executescript(MIGRATIONS[i])
        except Exception as _exc:
            logger.exception("Migration v%d failed", i + 1)
            raise
        conn.execute(f"PRAGMA user_version = {i + 1}")
        logger.debug("  v%d applied", i + 1)

    conn.commit()
    conn.close()
    logger.debug("Migration complete: v%d", target)
    return target


def get_connection(db_path: str) -> sqlite3.Connection:
    """Return a thread-safe connection to *db_path*."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn
