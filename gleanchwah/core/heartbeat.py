"""heartbeat — Agent心跳机制.

参考竞品 OpenHands/Devin 的Agent健康监控，提供:
  1. 心跳注册和周期检测
  2. Agent健康状态跟踪 (alive/dead/degraded)
  3. 超时自动标记和回调通知
  4. 集群级别健康摘要
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class AgentHealth(Enum):
    """Agent健康状态."""

    ALIVE = "alive"
    DEGRADED = "degraded"
    DEAD = "dead"
    UNKNOWN = "unknown"


@dataclass
class HeartbeatRecord:
    """单次心跳记录."""

    agent_id: str
    timestamp: float
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentHealthInfo:
    """Agent健康信息."""

    agent_id: str
    status: AgentHealth = AgentHealth.UNKNOWN
    last_heartbeat: float = 0.0
    heartbeat_count: int = 0
    missed_count: int = 0
    avg_interval: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def last_heartbeat_ago(self) -> float:
        if self.last_heartbeat == 0.0:
            return float("inf")
        return time.time() - self.last_heartbeat


class HeartbeatMonitor:
    """心跳监控器.

    注册Agent → 周期心跳 → 超时检测 → 状态更新 → 回调通知
    """

    def __init__(
        self,
        *,
        timeout_seconds: float = 30.0,
        degraded_threshold: float = 15.0,
        check_interval: float = 5.0,
    ) -> None:
        self._timeout = timeout_seconds
        self._degraded_threshold = degraded_threshold
        self._check_interval = check_interval
        self._agents: dict[str, AgentHealthInfo] = {}
        self._history: dict[str, list[HeartbeatRecord]] = {}
        self._callbacks: list[Callable[[str, AgentHealth, AgentHealth], None]] = []
        self._lock = threading.RLock()
        self._running = False
        self._thread: threading.Thread | None = None

    def register(self, agent_id: str, metadata: dict[str, Any] | None = None) -> None:
        """注册Agent到心跳监控."""
        with self._lock:
            self._agents[agent_id] = AgentHealthInfo(
                agent_id=agent_id,
                status=AgentHealth.UNKNOWN,
                metadata=metadata or {},
            )
            self._history[agent_id] = []
        logger.info("Heartbeat: registered agent '%s'", agent_id)

    def unregister(self, agent_id: str) -> None:
        """注销Agent."""
        with self._lock:
            self._agents.pop(agent_id, None)
            self._history.pop(agent_id, None)

    def heartbeat(self, agent_id: str, metadata: dict[str, Any] | None = None) -> None:
        """报告心跳."""
        now = time.time()
        with self._lock:
            if agent_id not in self._agents:
                self.register(agent_id)

            info = self._agents[agent_id]
            old_status = info.status

            if info.last_heartbeat > 0:
                interval = now - info.last_heartbeat
                info.avg_interval = (info.avg_interval * info.heartbeat_count + interval) / (
                    info.heartbeat_count + 1
                )

            info.last_heartbeat = now
            info.heartbeat_count += 1
            info.missed_count = 0
            info.status = AgentHealth.ALIVE
            info.metadata.update(metadata or {})

            self._history[agent_id].append(
                HeartbeatRecord(agent_id=agent_id, timestamp=now, metadata=metadata or {})
            )
            if len(self._history[agent_id]) > 100:
                self._history[agent_id] = self._history[agent_id][-100:]

            if old_status != AgentHealth.ALIVE:
                self._notify_callbacks(agent_id, old_status, AgentHealth.ALIVE)

    def on_status_change(self, callback: Callable[[str, AgentHealth, AgentHealth], None]) -> None:
        """注册状态变更回调."""
        self._callbacks.append(callback)

    def get_health(self, agent_id: str) -> AgentHealthInfo | None:
        """获取Agent健康信息."""
        with self._lock:
            info = self._agents.get(agent_id)
            if info is None:
                return None
            return AgentHealthInfo(
                agent_id=info.agent_id,
                status=self._compute_status(info),
                last_heartbeat=info.last_heartbeat,
                heartbeat_count=info.heartbeat_count,
                missed_count=info.missed_count,
                avg_interval=info.avg_interval,
                metadata=dict(info.metadata),
            )

    def get_cluster_health(self) -> dict[str, Any]:
        """获取集群健康摘要."""
        with self._lock:
            total = len(self._agents)
            alive = sum(
                1 for i in self._agents.values() if self._compute_status(i) == AgentHealth.ALIVE
            )
            degraded = sum(
                1 for i in self._agents.values() if self._compute_status(i) == AgentHealth.DEGRADED
            )
            dead = sum(
                1 for i in self._agents.values() if self._compute_status(i) == AgentHealth.DEAD
            )
            unknown = sum(
                1 for i in self._agents.values() if self._compute_status(i) == AgentHealth.UNKNOWN
            )
            return {
                "total": total,
                "alive": alive,
                "degraded": degraded,
                "dead": dead,
                "unknown": unknown,
                "health_ratio": alive / total if total > 0 else 0.0,
            }

    def start_monitoring(self) -> None:
        """启动后台监控线程."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()
        logger.info("Heartbeat: monitoring started (timeout=%ss)", self._timeout)

    def stop_monitoring(self) -> None:
        """停止后台监控."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _monitor_loop(self) -> None:
        while self._running:
            with self._lock:
                for agent_id, info in self._agents.items():
                    new_status = self._compute_status(info)
                    if new_status != info.status:
                        old_status = info.status
                        info.status = new_status
                        if new_status == AgentHealth.DEAD:
                            info.missed_count += 1
                        self._notify_callbacks(agent_id, old_status, new_status)
            time.sleep(self._check_interval)

    def _compute_status(self, info: AgentHealthInfo) -> AgentHealth:
        if info.last_heartbeat == 0.0:
            return AgentHealth.UNKNOWN
        elapsed = time.time() - info.last_heartbeat
        if elapsed > self._timeout:
            return AgentHealth.DEAD
        if elapsed > self._degraded_threshold:
            return AgentHealth.DEGRADED
        return AgentHealth.ALIVE

    def _notify_callbacks(self, agent_id: str, old: AgentHealth, new: AgentHealth) -> None:
        for cb in self._callbacks:
            try:
                cb(agent_id, old, new)
            except Exception as e:
                logger.warning("Heartbeat: callback error: %s", e)
