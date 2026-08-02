"""Tests for gleanchwah.data.migrations — Framework-level schema versioning."""

import sqlite3
from pathlib import Path

import pytest

from gleanchwah.data.migrations import (
    Migration,
    MigrationManager,
    V001FrameworkSchema,
    auto_migrate_framework,
    get_builtin_migrations,
)


@pytest.fixture
def tmp_db(tmp_path: Path) -> Path:
    return tmp_path / "framework.db"


@pytest.fixture
def manager(tmp_db: Path) -> MigrationManager:
    mgr = MigrationManager(tmp_db)
    mgr.register_all(get_builtin_migrations())
    return mgr


# ── 初始状态 ──────────────────────────────────────────────────────────────


def test_initial_version_zero(tmp_db: Path):
    mgr = MigrationManager(tmp_db)
    assert mgr.current_version() == 0


def test_get_builtin_migrations_returns_list():
    migrations = get_builtin_migrations()
    assert len(migrations) == 3
    versions = [m.version for m in migrations]
    assert versions == [1, 2, 3]


# ── 执行 migration ──────────────────────────────────────────────────────


def test_migrate_creates_framework_tables(manager: MigrationManager, tmp_db: Path):
    records = manager.migrate()
    assert len(records) == 3

    with sqlite3.connect(str(tmp_db)) as conn:
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

    assert "agents" in tables
    assert "skills" in tables
    assert "traces" in tables
    assert "nudges" in tables
    assert "benchmark_results" in tables
    assert "permission_audit_log" in tables
    assert "framework_migrations" in tables


def test_migrate_idempotent(manager: MigrationManager):
    records1 = manager.migrate()
    assert len(records1) == 3
    records2 = manager.migrate()
    assert len(records2) == 0


def test_migrate_target_version(manager: MigrationManager):
    records = manager.migrate(target_version=2)
    assert len(records) == 2

    with sqlite3.connect(str(manager.db_path)) as conn:
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

    assert "agents" in tables
    assert "benchmark_results" in tables
    assert "permission_audit_log" not in tables  # v3 未执行


def test_current_version_updates(manager: MigrationManager):
    assert manager.current_version() == 0
    manager.migrate()
    assert manager.current_version() == 3


def test_applied_migrations_metadata(manager: MigrationManager):
    manager.migrate()
    applied = manager.applied_migrations()
    assert len(applied) == 3
    assert applied[0].version == 1
    assert applied[0].description
    assert applied[0].applied_at
    assert applied[0].execution_ms >= 0
    assert applied[0].checksum  # 新增字段


def test_pending_migrations_after_partial(manager: MigrationManager):
    manager.migrate(target_version=1)
    pending = manager.pending_migrations()
    versions = [m.version for m in pending]
    assert versions == [2, 3]


# ── 状态查询 ─────────────────────────────────────────────────────────────


def test_status_returns_summary(manager: MigrationManager):
    status = manager.status()
    assert status["current_version"] == 0
    assert status["applied_count"] == 0
    assert status["pending_count"] == 3
    manager.migrate()
    status = manager.status()
    assert status["current_version"] == 3
    assert status["applied_count"] == 3
    assert status["pending_count"] == 0


# ── 自动迁移入口 ─────────────────────────────────────────────────────────


def test_auto_migrate_framework(tmp_db: Path):
    ver = auto_migrate_framework(tmp_db)
    assert ver == 3

    with sqlite3.connect(str(tmp_db)) as conn:
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    assert "agents" in tables
    assert "permission_audit_log" in tables


# ── 持久化 ──────────────────────────────────────────────────────────────


def test_persists_across_manager_instances(tmp_db: Path):
    mgr1 = MigrationManager(tmp_db)
    mgr1.register(V001FrameworkSchema())
    mgr1.migrate()

    mgr2 = MigrationManager(tmp_db)
    assert mgr2.current_version() == 1
    assert len(mgr2.applied_migrations()) == 1


# ── 失败处理 ─────────────────────────────────────────────────────────────


def test_migrate_failure_rolls_back(manager: MigrationManager, tmp_db: Path):
    class FailingMigration(Migration):
        version = 99
        description = "always fails"

        def up(self, conn):
            raise RuntimeError("intentional failure")

    manager.register(FailingMigration())
    with pytest.raises(RuntimeError, match="intentional failure"):
        manager.migrate()

    applied = manager.applied_migrations()
    assert len(applied) == 3
    assert all(r.version != 99 for r in applied)


# ── 与 schema.py 共存验证 ────────────────────────────────────────────────


def test_migrations_do_not_conflict_with_business_schema(tmp_path: Path):
    """框架级迁移和业务级迁移使用不同的数据库文件，互不干扰。"""
    business_db = tmp_path / "business.db"
    framework_db = tmp_path / "framework.db"

    # 业务级：用 schema.py 的 auto_migrate
    from gleanchwah.data.schema import auto_migrate

    auto_migrate(str(business_db))

    # 框架级：用 migrations.py 的 auto_migrate_framework
    auto_migrate_framework(framework_db)

    # 两个数据库都有表
    with sqlite3.connect(str(business_db)) as conn:
        business_tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    assert "bases" in business_tables
    assert "products" in business_tables
    assert "shipments" in business_tables

    with sqlite3.connect(str(framework_db)) as conn:
        framework_tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    assert "agents" in framework_tables
    assert "permission_audit_log" in framework_tables

    # 业务表不在框架库，框架表不在业务库
    assert "agents" not in business_tables
    assert "bases" not in framework_tables
