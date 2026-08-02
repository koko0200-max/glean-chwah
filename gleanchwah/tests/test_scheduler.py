"""Scheduler 测试 — B8 定时任务+心跳。"""

from __future__ import annotations

import asyncio

import pytest

from gleanchwah.core.scheduler import Heartbeat, ScheduledTask, Scheduler


class TestScheduler:
    def test_disabled_by_default(self):
        sched = Scheduler()
        assert not sched.enabled

    def test_enable(self):
        sched = Scheduler()
        sched.enable()
        assert sched.enabled

    def test_add_task(self):
        sched = Scheduler()
        sched.add_task("t1", _async_noop, interval=60)
        assert sched.task_count == 1

    def test_remove_task(self):
        sched = Scheduler()
        sched.add_task("t1", _async_noop, interval=60)
        sched.remove_task("t1")
        assert sched.task_count == 0

    def test_enable_disable_task(self):
        sched = Scheduler()
        sched.add_task("t1", _async_noop, interval=60)
        assert sched.disable_task("t1")
        assert not sched._tasks["t1"].enabled
        assert sched.enable_task("t1")
        assert sched._tasks["t1"].enabled

    def test_register_heartbeat(self):
        sched = Scheduler()
        sched.register_heartbeat("agent-1")
        assert sched.heartbeat_count == 1

    def test_update_heartbeat(self):
        sched = Scheduler()
        sched.register_heartbeat("agent-1")
        assert sched.update_heartbeat("agent-1", status="busy")

    def test_update_heartbeat_nonexistent(self):
        sched = Scheduler()
        assert not sched.update_heartbeat("nonexistent")

    @pytest.mark.asyncio
    async def test_run_task_once(self):
        sched = Scheduler()
        sched.add_task("t1", _async_counter, interval=60)
        assert await sched.run_task_once("t1")
        assert sched._tasks["t1"].run_count == 1

    @pytest.mark.asyncio
    async def test_run_task_once_nonexistent(self):
        sched = Scheduler()
        assert not await sched.run_task_once("nonexistent")

    @pytest.mark.asyncio
    async def test_start_stop(self):
        sched = Scheduler()
        sched.enable()
        sched.add_task("t1", _async_noop, interval=0.1)
        await sched.start()
        assert sched.is_running
        await asyncio.sleep(0.15)
        await sched.stop()
        assert not sched.is_running

    def test_scheduled_task_defaults(self):
        task = ScheduledTask(name="x", coro_factory=_async_noop, interval=60)
        assert task.last_run is None
        assert task.run_count == 0
        assert task.enabled

    def test_heartbeat_defaults(self):
        hb = Heartbeat(agent_id="a1")
        assert hb.status == "alive"
        assert hb.metadata == {}


async def _async_noop() -> None:
    pass


_counter = 0


async def _async_counter() -> None:
    global _counter
    _counter += 1
