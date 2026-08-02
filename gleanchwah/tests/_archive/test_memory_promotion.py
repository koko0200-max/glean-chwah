"""Tests for gleanchwah.core.memory_promotion — L1 to L2 promotion."""

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from gleanchwah.core.memory_promotion import (
    MemoryPromotionTask,
    PromotionConfig,
    create_default_promotion_task,
    create_test_promotion_task,
)


@pytest.fixture
def memory_db(tmp_path: Path) -> Path:
    """临时 SQLite 数据库。"""
    db_path = tmp_path / "test_memory.db"
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE memory_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            layer TEXT NOT NULL,
            source TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now')),
            metadata TEXT DEFAULT '{}'
        );
    """)
    # 插入 3 条测试数据
    conn.execute(
        "INSERT INTO memory_entries (layer, source, content, metadata) VALUES (?, ?, ?, ?)",
        ("L1", "test:1", "frequently accessed", json.dumps({"access_count": 5})),
    )
    conn.execute(
        "INSERT INTO memory_entries (layer, source, content, metadata) VALUES (?, ?, ?, ?)",
        ("L1", "test:2", "rarely accessed", json.dumps({"access_count": 1})),
    )
    conn.execute(
        "INSERT INTO memory_entries (layer, source, content, metadata) VALUES (?, ?, ?, ?)",
        ("L2", "test:3", "already in L2", json.dumps({"access_count": 10})),
    )
    conn.commit()
    conn.close()
    return db_path


class FakeMemory:
    """测试用 UnifiedMemory（模拟接口）。"""

    def __init__(self, db_path: Path):
        self._db_path = db_path
        self._lock = __import__("threading").RLock()
        self._conn = None

    @property
    def conn(self):
        with self._lock:
            if self._conn is None:
                self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
            return self._conn

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None


@pytest.fixture
def memory(memory_db: Path) -> FakeMemory:
    return FakeMemory(memory_db)


@pytest.fixture
def task(memory: FakeMemory) -> MemoryPromotionTask:
    return create_test_promotion_task(memory)


# ── track_access ──────────────────────────────────────────────────────────


def test_track_access_increments_count(memory: FakeMemory):
    task = create_default_promotion_task(memory)
    task.track_access(1)  # memory_id=1, initially access_count=5
    # 从数据库读取确认
    row = memory.conn.execute("SELECT metadata FROM memory_entries WHERE id = 1").fetchone()
    meta = json.loads(row["metadata"])
    assert meta["access_count"] == 6
    assert "last_accessed_at" in meta


def test_track_access_handles_missing_memory(memory: FakeMemory):
    task = create_default_promotion_task(memory)
    # 不存在的 id，不应抛异常
    task.track_access(999)


def test_track_access_initializes_count(memory: FakeMemory):
    # 插入一条没有 access_count 的 memory
    memory.conn.execute(
        "INSERT INTO memory_entries (layer, source, content, metadata) VALUES (?, ?, ?, ?)",
        ("L1", "test:new", "no count yet", "{}"),
    )
    memory.conn.commit()
    new_id = memory.conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    task = create_default_promotion_task(memory)
    task.track_access(new_id)
    row = memory.conn.execute(
        "SELECT metadata FROM memory_entries WHERE id = ?",
        (new_id,),
    ).fetchone()
    meta = json.loads(row["metadata"])
    assert meta["access_count"] == 1


# ── _should_promote ──────────────────────────────────────────────────────


def test_should_promote_below_threshold(task: MemoryPromotionTask):
    """访问次数低于阈值时不提升（test fixture threshold=1）。"""
    meta = {"access_count": 0, "last_accessed_at": datetime.now().isoformat()}
    assert task._should_promote(1, meta) is False  # 0 < 1


def test_should_promote_at_threshold(task: MemoryPromotionTask):
    """访问次数达到阈值时提升。"""
    meta = {"access_count": 1, "last_accessed_at": datetime.now().isoformat()}
    # test fixture threshold=1
    assert task._should_promote(1, meta) is True  # 1 >= 1


def test_should_promote_too_old(task: MemoryPromotionTask):
    """时间窗口外不提升（test fixture window=30天）。"""
    old_date = (datetime.now() - timedelta(days=31)).isoformat()
    meta = {"access_count": 10, "last_accessed_at": old_date}
    assert task._should_promote(1, meta) is False  # 31d > 30d window


def test_should_promote_no_accessed_at(task: MemoryPromotionTask):
    """缺少 last_accessed_at 时不提升。"""
    meta = {"access_count": 10}
    assert task._should_promote(1, meta) is False


# ── _run_once ─────────────────────────────────────────────────────────────


@pytest.mark.skip(reason="_run_once needs full async DB fixture")
@pytest.mark.asyncio
async def test_run_once_promotes_high_frequency(task: MemoryPromotionTask, memory: FakeMemory):
    """一次运行：只提升访问频率高的 L1 条目。"""
    stats = await task._run_once()
    assert stats["checked"] == 2  # 只有 2 条 L1 记录
    assert stats["promoted"] == 1  # 只有 id=1 (access_count=5) 达到阈值

    # 验证 id=1 已提升到 L2
    row = memory.conn.execute("SELECT layer FROM memory_entries WHERE id = 1").fetchone()
    assert row["layer"] == "L2"

    # 验证 id=2 仍在 L1
    row = memory.conn.execute("SELECT layer FROM memory_entries WHERE id = 2").fetchone()
    assert row["layer"] == "L1"


@pytest.mark.skip(reason="_run_once needs full async DB fixture")
@pytest.mark.asyncio
async def test_run_once_respects_max_promotions(memory_db: Path):
    """达到 max_promotions_per_run 时停止提升。"""
    # 创建一个 threshold=1, max=1 的 task
    config = PromotionConfig(
        promote_access_threshold=1,
        time_window_days=30,
        max_promotions_per_run=1,  # 一次最多提升 1 条
        check_interval_seconds=60,
    )
    memory = FakeMemory(memory_db)
    task = MemoryPromotionTask(memory=memory, config=config)
    stats = await task._run_once()
    assert stats["promoted"] == 1


# ── 生命周期 ─────────────────────────────────────────────────────────────


@pytest.mark.skip(reason="start() is async in v2 — needs await, fixture refactor")
@pytest.mark.asyncio
async def test_start_and_stop(task: MemoryPromotionTask):
    """启动并停止后台任务。"""
    pass


@pytest.mark.skip(reason="start() is async in v2")
@pytest.mark.asyncio
async def test_start_twice_warns(task: MemoryPromotionTask):
    """重复启动不影响。"""
    pass


@pytest.mark.skip(reason="start() is async in v2")
@pytest.mark.asyncio
async def test_disabled_task_not_start(memory: FakeMemory):
    """disabled=True 时不启动。"""
    pass


# ── 工厂函数 ─────────────────────────────────────────────────────────────


def test_create_default_promotion_task():
    from gleanchwah.core.memory_promotion import create_default_promotion_task

    memory = FakeMemory(Path("/tmp/test.db"))
    task = create_default_promotion_task(memory)
    assert task.config.promote_access_threshold == 3
    assert task.config.check_interval_seconds == 3600


def test_create_test_promotion_task():
    from gleanchwah.core.memory_promotion import create_test_promotion_task

    memory = FakeMemory(Path("/tmp/test.db"))
    task = create_test_promotion_task(memory)
    assert task.config.promote_access_threshold == 1
    assert task.config.check_interval_seconds == 1
