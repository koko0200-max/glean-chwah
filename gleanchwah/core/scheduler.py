"""Scheduler — B8 定时任务+心跳。

借鉴 LangGraph 的 cron-like 调度 + Agent 心跳机制。
**asyncio 兼容**：不引入线程/进程，纯协程实现。
**默认不激活** — opt-in 启用。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ScheduledTask:
    """一个定时任务。"""

    name: str
    coro_factory: Callable[[], Coroutine[Any, Any, Any]]
    interval: float  # seconds
    last_run: datetime | None = None
    run_count: int = 0
    enabled: bool = True


@dataclass
class Heartbeat:
    """Agent 心跳记录。"""

    agent_id: str
    timestamp: datetime = field(default_factory=datetime.now)
    status: str = "alive"
    metadata: dict[str, Any] = field(default_factory=dict)


class Scheduler:
    """asyncio 定时调度器 + 心跳监控。

    Usage::

        sched = Scheduler()
        sched.add_task("cleanup", async_cleanup, interval=3600)
        sched.register_heartbeat("agent-1")
        await sched.start()  # 开始调度循环
    """

    def __init__(self, heartbeat_timeout: float = 60.0) -> None:
        self._tasks: dict[str, ScheduledTask] = {}
        self._heartbeats: dict[str, Heartbeat] = {}
        self._heartbeat_timeout = heartbeat_timeout
        self._running = False
        self._enabled = False
        self._loop_task: asyncio.Task[None] | None = None

    def enable(self) -> None:
        self._enabled = True

    @property
    def enabled(self) -> bool:
        return self._enabled

    def add_task(
        self,
        name: str,
        coro_factory: Callable[[], Coroutine[Any, Any, Any]],
        interval: float,
    ) -> None:
        self._tasks[name] = ScheduledTask(name=name, coro_factory=coro_factory, interval=interval)

    def remove_task(self, name: str) -> None:
        self._tasks.pop(name, None)

    def enable_task(self, name: str) -> bool:
        task = self._tasks.get(name)
        if task:
            task.enabled = True
            return True
        return False

    def disable_task(self, name: str) -> bool:
        task = self._tasks.get(name)
        if task:
            task.enabled = False
            return True
        return False

    def register_heartbeat(self, agent_id: str) -> None:
        self._heartbeats[agent_id] = Heartbeat(agent_id=agent_id)

    def update_heartbeat(self, agent_id: str, status: str = "alive") -> bool:
        if agent_id not in self._heartbeats:
            return False
        self._heartbeats[agent_id] = Heartbeat(
            agent_id=agent_id,
            status=status,
        )
        return True

    def check_heartbeats(self) -> list[str]:
        """返回超时的 agent 列表。"""
        now = datetime.now()
        timed_out: list[str] = []
        for agent_id, hb in self._heartbeats.items():
            elapsed = (now - hb.timestamp).total_seconds()
            if elapsed > self._heartbeat_timeout:
                timed_out.append(agent_id)
        return timed_out

    async def start(self) -> None:
        if not self._enabled or self._running:
            return
        self._running = True
        self._loop_task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._running = False
        if self._loop_task:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
            self._loop_task = None

    async def _run_loop(self) -> None:
        while self._running:
            now = datetime.now()
            for task in list(self._tasks.values()):
                if not task.enabled:
                    continue
                if task.last_run is None or (now - task.last_run).total_seconds() >= task.interval:
                    try:
                        await task.coro_factory()
                        task.last_run = now
                        task.run_count += 1
                    except Exception as e:
                        logger.warning("Task %s failed: %s", task.name, e)
            await asyncio.sleep(1.0)

    async def run_task_once(self, name: str) -> bool:
        """手动运行一次任务。"""
        task = self._tasks.get(name)
        if not task:
            return False
        try:
            await task.coro_factory()
            task.last_run = datetime.now()
            task.run_count += 1
            return True
        except Exception as e:
            logger.warning("Task %s failed: %s", name, e)
            return False

    @property
    def task_count(self) -> int:
        return len(self._tasks)

    @property
    def heartbeat_count(self) -> int:
        return len(self._heartbeats)

    @property
    def is_running(self) -> bool:
        return self._running


__all__ = ["ScheduledTask", "Heartbeat", "Scheduler"]
