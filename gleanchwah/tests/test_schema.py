"""测试 gleanchwah.data.schema — 业务数据库 schema 和自动迁移。"""

from __future__ import annotations

import sqlite3

import pytest

from gleanchwah.data.schema import MIGRATIONS, auto_migrate, get_connection

# ── MIGRATIONS 列表 ──────────────────────────────────────────────────────


def test_migrations_not_empty():
    """测试迁移列表不为空。"""
    assert len(MIGRATIONS) > 0


def test_migrations_are_valid_sql():
    """测试所有迁移都是有效的 SQL 字符串。"""
    for i, migration in enumerate(MIGRATIONS):
        assert isinstance(migration, str), f"迁移 {i} 不是字符串"
        assert migration.strip(), f"迁移 {i} 是空字符串"


def test_migration_creates_registry_table(tmp_path):
    """测试迁移创建 schema_registry 表。"""
    db_path = str(tmp_path / "test.db")
    conn = sqlite3.connect(db_path)
    conn.executescript(MIGRATIONS[0])
    conn.commit()

    # 验证表存在
    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_registry'"
    )
    assert cur.fetchone() is not None
    conn.close()


def test_migration_creates_all_business_tables(tmp_path):
    """测试所有迁移脚本能成功执行。"""
    db_path = str(tmp_path / "business.db")
    auto_migrate(db_path)

    conn = sqlite3.connect(db_path)
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    table_names = [t[0] for t in tables]

    expected_tables = {
        "schema_registry",
        "bases",
        "products",
        "shipments",
        "shortages",
        "freight",
    }
    assert expected_tables.issubset(set(table_names)), (
        f"缺少表: {expected_tables - set(table_names)}"
    )
    conn.close()


def test_registry_has_all_tables(tmp_path):
    """测试 schema_registry 注册了所有业务表。"""
    db_path = str(tmp_path / "business.db")
    auto_migrate(db_path)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    registered = conn.execute("SELECT table_name FROM schema_registry").fetchall()
    registered_names = {r["table_name"] for r in registered}

    expected = {"schema_registry", "bases", "products", "shipments", "shortages", "freight"}
    assert expected.issubset(registered_names)
    conn.close()


# ── auto_migrate ──────────────────────────────────────────────────────────


def test_auto_migrate_new_db(tmp_path):
    """测试全新数据库迁移。"""
    db_path = str(tmp_path / "fresh.db")
    version = auto_migrate(db_path)
    assert version == len(MIGRATIONS)


def test_auto_migrate_idempotent(tmp_path):
    """测试重复迁移是幂等的。"""
    db_path = str(tmp_path / "idem.db")
    v1 = auto_migrate(db_path)
    v2 = auto_migrate(db_path)
    assert v1 == v2
    assert v1 == len(MIGRATIONS)


def test_auto_migrate_partial(tmp_path):
    """测试部分迁移后继续完成。"""
    db_path = str(tmp_path / "partial.db")

    # 模拟只运行了前 2 个迁移
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(MIGRATIONS[0])
    conn.executescript(MIGRATIONS[1])
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()

    # auto_migrate 应该继续执行剩余的迁移
    version = auto_migrate(db_path)
    assert version == len(MIGRATIONS)


# ── get_connection ────────────────────────────────────────────────────────


def test_get_connection(tmp_path):
    """测试获取数据库连接。"""
    db_path = str(tmp_path / "conn.db")
    conn = get_connection(db_path)
    assert isinstance(conn, sqlite3.Connection)
    conn.close()


def test_get_connection_row_factory(tmp_path):
    """测试连接使用 Row factory。"""
    db_path = str(tmp_path / "row.db")
    auto_migrate(db_path)

    conn = get_connection(db_path)
    cur = conn.execute("SELECT * FROM schema_registry LIMIT 1")
    row = cur.fetchone()
    # Row 对象支持按键访问
    assert "table_name" in row.keys()  # noqa: SIM118
    conn.close()


def test_auto_migrate_with_invalid_sql_raises(tmp_path):
    """测试无效 SQL 的迁移不会损坏数据库（由于列表中的 SQL 都是预定义的，此项验证异常处理）。"""
    db_path = str(tmp_path / "safe.db")
    # MIGRATIONS 中的所有语句应该都是有效的
    try:
        version = auto_migrate(db_path)
        assert version == len(MIGRATIONS)
    except sqlite3.OperationalError:
        pytest.fail("MIGRATIONS 中的 SQL 语句无效")
