"""Framework Migrations — 框架级数据库迁移（修正版：V001 skills 表 schema 与 master 对齐）.

修正点（v1 → v2）：
  1. V001 skills 表 schema 补齐 master 已有字段（state/instructions/related_skills/pinned 等）
  2. 精简代码
"""

from __future__ import annotations

import logging
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


MIGRATIONS_TABLE = """
CREATE TABLE IF NOT EXISTS framework_migrations (
    version INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TEXT NOT NULL,
    execution_ms INTEGER,
    checksum TEXT
)
"""


@dataclass
class MigrationRecord:
    """一条已执行的 migration 记录。"""

    version: int
    description: str
    applied_at: str
    execution_ms: int
    checksum: str = ""


class Migration(ABC):
    """框架级迁移基类。"""

    version: int = 0
    description: str = ""

    @abstractmethod
    def up(self, conn: sqlite3.Connection) -> None:
        """升级逻辑。"""

    def down(self, conn: sqlite3.Connection) -> None:
        """降级逻辑（默认未实现）。"""
        raise NotImplementedError(f"Migration v{self.version} does not support downgrade")


# ── 内置框架级 migration ─────────────────────────────────────────────────


class V001FrameworkSchema(Migration):
    """v1: 框架级 schema（修正：skills 表 schema 与 master 对齐）。"""

    version = 1
    description = "Framework schema: agents, skills, traces, nudge tables"

    def up(self, conn: sqlite3.Connection) -> None:
        conn.executescript("""
            -- Agent 元数据
            CREATE TABLE IF NOT EXISTS agents (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                model_provider TEXT,
                model TEXT,
                system_prompt TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            );

            -- 技能元数据（修正：与 master 的 skills.py 完全对齐）
            CREATE TABLE IF NOT EXISTS skills (
                name TEXT PRIMARY KEY,
                description TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'manual',
                state TEXT NOT NULL DEFAULT 'active',
                instructions TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT 'general',
                version TEXT NOT NULL DEFAULT '1.0.0',
                related_skills TEXT NOT NULL DEFAULT '[]',
                use_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                last_used_at TEXT,
                created_by TEXT,
                file_path TEXT,
                pinned INTEGER NOT NULL DEFAULT 0
            );

            -- 执行轨迹
            CREATE TABLE IF NOT EXISTS traces (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT,
                query TEXT,
                response TEXT,
                tokens_used INTEGER DEFAULT 0,
                tool_calls_count INTEGER DEFAULT 0,
                success INTEGER DEFAULT 1,
                error TEXT,
                duration_ms INTEGER,
                created_at TEXT DEFAULT (datetime('now'))
            );

            -- 用户提示（Nudge）
            CREATE TABLE IF NOT EXISTS nudges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT,
                title TEXT,
                body TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT (datetime('now')),
                resolved_at TEXT
            );

            -- 索引
            CREATE INDEX IF NOT EXISTS idx_traces_agent ON traces(agent_id);
            CREATE INDEX IF NOT EXISTS idx_traces_created ON traces(created_at);
            CREATE INDEX IF NOT EXISTS idx_nudges_status ON nudges(status);
        """)


class V002BenchmarkResults(Migration):
    """v2: benchmark 结果持久化。"""

    version = 2
    description = "Add benchmark_results table for performance trending"

    def up(self, conn: sqlite3.Connection) -> None:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS benchmark_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                duration_ms REAL,
                memory_peak_mb REAL,
                extra_json TEXT,
                passed INTEGER DEFAULT 1,
                note TEXT,
                git_commit TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_benchmarks_name ON benchmark_results(name);
            CREATE INDEX IF NOT EXISTS idx_benchmarks_created ON benchmark_results(created_at);
        """)


class V003PermissionAuditLog(Migration):
    """v3: 权限审批审计日志。"""

    version = 3
    description = "Add permission_audit_log for compliance tracking"

    def up(self, conn: sqlite3.Connection) -> None:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS permission_audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action_kind TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                description TEXT,
                args_json TEXT,
                decision TEXT NOT NULL,
                reason TEXT,
                mode TEXT NOT NULL,
                user_id TEXT,
                execution_ms INTEGER,
                created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_audit_tool ON permission_audit_log(tool_name);
            CREATE INDEX IF NOT EXISTS idx_audit_created ON permission_audit_log(created_at);
            CREATE INDEX IF NOT EXISTS idx_audit_decision ON permission_audit_log(decision);
        """)


# ── Migration Manager ─────────────────────────────────────────────────────


class MigrationManager:
    """框架级迁移管理器。"""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._migrations: list[Migration] = []

    def register(self, migration: Migration) -> None:
        """注册一个 migration。"""
        if migration.version <= 0:
            raise ValueError(f"Migration version must be > 0, got {migration.version}")
        self._migrations.append(migration)
        self._migrations.sort(key=lambda m: m.version)

    def register_all(self, migrations: list[Migration]) -> None:
        """批量注册。"""
        for m in migrations:
            self.register(m)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _ensure_migrations_table(self, conn: sqlite3.Connection) -> None:
        conn.execute(MIGRATIONS_TABLE)
        conn.commit()

    def current_version(self) -> int:
        """获取当前 schema 版本。"""
        with self._connect() as conn:
            self._ensure_migrations_table(conn)
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) AS v FROM framework_migrations"
            ).fetchone()
            return row["v"]

    def applied_migrations(self) -> list[MigrationRecord]:
        """获取所有已执行的 migration 记录。"""
        with self._connect() as conn:
            self._ensure_migrations_table(conn)
            rows = conn.execute(
                "SELECT version, description, applied_at, execution_ms, checksum "
                "FROM framework_migrations ORDER BY version"
            ).fetchall()
            return [
                MigrationRecord(
                    version=r["version"],
                    description=r["description"],
                    applied_at=r["applied_at"],
                    execution_ms=r["execution_ms"] or 0,
                    checksum=r["checksum"] or "",
                )
                for r in rows
            ]

    def pending_migrations(self) -> list[Migration]:
        """获取所有待执行的 migration。"""
        applied = {r.version for r in self.applied_migrations()}
        return [m for m in self._migrations if m.version not in applied]

    def migrate(self, target_version: int | None = None) -> list[MigrationRecord]:
        """执行所有待执行的 migration。"""
        with self._connect() as conn:
            self._ensure_migrations_table(conn)
            applied = {
                r["version"]
                for r in conn.execute("SELECT version FROM framework_migrations").fetchall()
            }
            new_records: list[MigrationRecord] = []
            for migration in self._migrations:
                if migration.version in applied:
                    continue
                if target_version is not None and migration.version > target_version:
                    break
                start = datetime.now()
                logger.info(
                    "Applying framework migration v%d: %s",
                    migration.version,
                    migration.description,
                )
                try:
                    migration.up(conn)
                    elapsed_ms = int((datetime.now() - start).total_seconds() * 1000)
                    import hashlib

                    checksum = hashlib.sha1(
                        f"{migration.version}:{migration.description}".encode(),
                        usedforsecurity=False,
                    ).hexdigest()[:12]
                    conn.execute(
                        "INSERT INTO framework_migrations "
                        "(version, description, applied_at, execution_ms, checksum) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            migration.version,
                            migration.description,
                            datetime.now().isoformat(),
                            elapsed_ms,
                            checksum,
                        ),
                    )
                    conn.commit()
                    new_records.append(
                        MigrationRecord(
                            version=migration.version,
                            description=migration.description,
                            applied_at=datetime.now().isoformat(),
                            execution_ms=elapsed_ms,
                            checksum=checksum,
                        )
                    )
                    logger.info("  ✓ Done in %dms", elapsed_ms)
                except Exception as e:
                    conn.rollback()
                    logger.exception("Migration v%d failed: %s", migration.version, e)
                    raise
            return new_records

    def status(self) -> dict[str, Any]:
        """查看迁移状态摘要。"""
        applied = self.applied_migrations()
        pending = self.pending_migrations()
        return {
            "current_version": self.current_version(),
            "applied_count": len(applied),
            "pending_count": len(pending),
            "applied": [
                {
                    "version": r.version,
                    "description": r.description,
                    "applied_at": r.applied_at,
                    "execution_ms": r.execution_ms,
                    "checksum": r.checksum,
                }
                for r in applied
            ],
            "pending": [{"version": m.version, "description": m.description} for m in pending],
        }


# ── 内置迁移注册 ─────────────────────────────────────────────────────────


def get_builtin_migrations() -> list[Migration]:
    """获取所有内置框架级迁移。"""
    return [
        V001FrameworkSchema(),
        V002BenchmarkResults(),
        V003PermissionAuditLog(),
    ]


def auto_migrate_framework(db_path: str | Path) -> int:
    """自动执行所有内置框架级迁移。"""
    manager = MigrationManager(db_path)
    manager.register_all(get_builtin_migrations())
    manager.migrate()
    return manager.current_version()
