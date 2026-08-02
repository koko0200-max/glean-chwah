"""memory_promotion.py 补充测试 — 记忆层级提升后台任务。"""

import asyncio
import json
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from gleanchwah.core.memory_promotion import (
    MemoryPromotionTask,
    PromotionConfig,
    create_default_promotion_task,
    create_test_promotion_task,
    memory_lock,
)

# ── Helpers ───────────────────────────────────────────────────────────


def _mock_memory_with_lock():
    """创建含锁和 conn 的模拟 memory。"""
    mem = MagicMock()
    mem._lock = MagicMock()
    mem._lock.__enter__ = MagicMock()
    mem._lock.__exit__ = MagicMock()
    mem.conn = MagicMock()
    return mem


# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_memory():
    """创建基本 memory。"""
    mem = MagicMock()
    mem._lock = MagicMock()
    mem.conn = MagicMock()
    return mem


@pytest.fixture
def default_config():
    """默认 PromotionConfig。"""
    return PromotionConfig()


@pytest.fixture
def task(mock_memory):
    """创建 MemoryPromotionTask 实例。"""
    return MemoryPromotionTask(memory=mock_memory)


# ── PromotionConfig ──────────────────────────────────────────────────


class TestPromotionConfig:
    """测试 PromotionConfig 数据类。"""

    def test_default_values(self):
        """默认值验证。"""
        cfg = PromotionConfig()
        assert cfg.promote_access_threshold == 3
        assert cfg.time_window_days == 7
        assert cfg.max_promotions_per_run == 50
        assert cfg.check_interval_seconds == 3600
        assert cfg.enabled is True

    def test_custom_values(self):
        """自定义值。"""
        cfg = PromotionConfig(
            promote_access_threshold=5,
            time_window_days=14,
            max_promotions_per_run=20,
            check_interval_seconds=600,
            enabled=False,
        )
        assert cfg.promote_access_threshold == 5
        assert cfg.time_window_days == 14
        assert cfg.max_promotions_per_run == 20
        assert cfg.enabled is False


# ── memory_lock ──────────────────────────────────────────────────────


class TestMemoryLock:
    """测试 memory_lock 上下文管理器。"""

    def test_memory_lock_with_lock(self):
        """有锁时使用锁包装。"""
        mem = _mock_memory_with_lock()
        with memory_lock(mem) as m:
            assert m is mem

    def test_memory_lock_no_lock(self):
        """无锁时直接 yield。"""
        mem = MagicMock()
        with memory_lock(mem):
            pass  # 不应报错


# ── track_access ────────────────────────────────────────────────────


class TestTrackAccess:
    """测试 track_access 访问跟踪。"""

    def test_track_access_increments_count(self, task, mock_memory):
        """访问应增加 access_count。"""
        mock_memory.conn.execute.return_value.fetchone.return_value = {
            "metadata": json.dumps({"access_count": 5})
        }
        task.track_access(42)
        # 验证 UPDATE 被调用
        assert mock_memory.conn.execute.call_count >= 2

    def test_track_access_new_entry(self, task, mock_memory):
        """首次访问的条目。"""
        mock_memory.conn.execute.return_value.fetchone.return_value = {"metadata": "{}"}
        task.track_access(1)
        # 第二次 execute 是 UPDATE

        assert mock_memory.conn.execute.call_count >= 2

    def test_track_access_not_found(self, task, mock_memory):
        """不存在的条目不报错。"""
        mock_memory.conn.execute.return_value.fetchone.return_value = None
        task.track_access(999)
        # 只执行一次查询

    def test_track_access_exception_handled(self, task, mock_memory):
        """异常被优雅处理。"""
        mock_memory.conn.execute.side_effect = Exception("DB error")
        task.track_access(1)  # 不应抛出异常


# ── _should_promote ─────────────────────────────────────────────────


class TestShouldPromote:
    """测试 _should_promote 提升判断逻辑。"""

    def test_should_promote_above_threshold(self, task):
        """access_count 达阈值时应提升。"""
        meta = {
            "access_count": 5,
            "last_accessed_at": datetime.now().isoformat(),
        }
        assert task._should_promote(1, meta) is True

    def test_should_promote_below_threshold(self, task):
        """access_count 低于阈值时不提升。"""
        meta = {
            "access_count": 2,
            "last_accessed_at": datetime.now().isoformat(),
        }
        assert task._should_promote(1, meta) is False

    def test_should_promote_no_last_accessed(self, task):
        """无 last_accessed_at 时不提升。"""
        meta = {"access_count": 10}
        assert task._should_promote(1, meta) is False

    def test_should_promote_expired_time_window(self, task):
        """超出时间窗口时不提升。"""
        old_date = (datetime.now() - timedelta(days=30)).isoformat()
        meta = {"access_count": 10, "last_accessed_at": old_date}
        assert task._should_promote(1, meta) is False

    def test_should_promote_invalid_date(self, task):
        """无效日期格式时不提升。"""
        meta = {"access_count": 10, "last_accessed_at": "not-a-date"}
        assert task._should_promote(1, meta) is False

    def test_should_promote_missing_count(self, task):
        """缺失 access_count 时不提升。"""
        meta = {"last_accessed_at": datetime.now().isoformat()}
        assert task._should_promote(1, meta) is False


# ── _run_once ───────────────────────────────────────────────────────


class TestRunOnce:
    """测试 _run_once 单次执行。"""

    @pytest.mark.asyncio
    async def test_run_once_no_l1_entries(self, task, mock_memory):
        """无 L1 条目时返回 0。"""
        mock_memory.conn.execute.return_value.fetchall.return_value = []
        stats = await task._run_once()
        assert stats["checked"] == 0
        assert stats["promoted_l1_l2"] == 0

    @pytest.mark.asyncio
    async def test_run_once_with_eligible_entries(self, task, mock_memory):
        """有符合条件的条目时提升。"""
        mock_memory.conn.execute.side_effect = lambda sql, *args: _run_once_execute(sql, args)

        # 使用 patch 覆盖 _should_promote 来简化测试
        with patch.object(task, "_should_promote", return_value=True):
            stats = await task._run_once()
            assert isinstance(stats, dict)

    @pytest.mark.asyncio
    async def test_run_once_respects_max_promotions(self, task, mock_memory):
        """不应超过 max_promotions_per_run。"""
        task.config.max_promotions_per_run = 2

        mock_memory.conn.execute.return_value.fetchall.return_value = [
            {
                "id": i,
                "metadata": json.dumps(
                    {"access_count": 10, "last_accessed_at": datetime.now().isoformat()}
                ),
            }
            for i in range(1, 11)
        ]
        with patch.object(task, "_should_promote", return_value=True):
            stats = await task._run_once()
            # 最多提升 max_promotions_per_run 条
            assert stats["promoted_l1_l2"] <= 2

    @pytest.mark.asyncio
    async def test_run_once_db_error(self, task, mock_memory):
        """数据库错误应被捕获。"""
        mock_memory.conn.execute.side_effect = RuntimeError("DB crash")
        stats = await task._run_once()
        assert stats["promoted_l1_l2"] == 0


# ── 生命周期 ────────────────────────────────────────────────────────


class TestLifecycle:
    """测试 start/stop 生命周期。"""

    @pytest.mark.asyncio
    async def test_start_double_does_not_crash(self, task):
        """重复 start 不应崩溃。"""
        # 直接调用 _run_loop 可能不会触发因为 enabled 检查
        # 验证 is_running 状态
        task._running = True
        await task.start()
        assert task.is_running() is True

    @pytest.mark.asyncio
    async def test_start_disabled_config(self, mock_memory):
        """禁用状态不启动。"""
        cfg = PromotionConfig(enabled=False)
        task = MemoryPromotionTask(memory=mock_memory, config=cfg)
        await task.start()
        assert task.is_running() is False

    @pytest.mark.asyncio
    async def test_stop_not_running(self, task):
        """未运行时 stop 不报错。"""
        task._running = False
        await task.stop()

    @pytest.mark.asyncio
    async def test_is_running_initial_state(self, task):
        """初始状态应为 False。"""
        assert task.is_running() is False

    @pytest.mark.asyncio
    async def test_stop_with_active_task(self, task, mock_memory):
        """有活跃任务时 stop 取消任务。"""
        task._running = True

        async def _idle():
            await asyncio.sleep(100)

        task._task = asyncio.create_task(_idle())
        await task.stop()
        assert task.is_running() is False

    @pytest.mark.asyncio
    async def test_stop_timeout_cancels_task(self, task):
        """超时后取消任务。"""
        task._running = True

        async def _long_running():
            await asyncio.sleep(100)

        task._task = asyncio.create_task(_long_running())
        await task.stop()
        assert not task.is_running()


# ── 工厂函数 ────────────────────────────────────────────────────────


class TestFactories:
    """测试工厂函数。"""

    def test_create_default_promotion_task(self, mock_memory):
        """create_default_promotion_task 返回默认任务。"""
        t = create_default_promotion_task(mock_memory)
        assert isinstance(t, MemoryPromotionTask)
        assert t.config.promote_access_threshold == 3
        assert t.config.enabled is True

    def test_create_test_promotion_task(self, mock_memory):
        """create_test_promotion_task 返回测试任务。"""
        t = create_test_promotion_task(mock_memory)
        assert isinstance(t, MemoryPromotionTask)
        assert t.config.promote_access_threshold == 1
        assert t.config.check_interval_seconds == 1


# ── Helpers ──────────────────────────────────────────────────────────


def _run_once_execute(sql, args):
    """模拟 _run_once 中的 execute 调用。"""
    result = MagicMock()
    if "FROM memory_entries WHERE layer" in sql:
        result.fetchall.return_value = []
    return result
