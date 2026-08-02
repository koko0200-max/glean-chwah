"""测试 gleanchwah.core.heartbeat — Agent心跳监控机制."""

from __future__ import annotations

import time

import pytest

from gleanchwah.core.heartbeat import (
    AgentHealth,
    AgentHealthInfo,
    HeartbeatMonitor,
    HeartbeatRecord,
)


@pytest.fixture
def monitor():
    return HeartbeatMonitor(timeout_seconds=30.0, degraded_threshold=15.0)


# ── 注册/注销 ─────────────────────────────────────────────────────────────


def test_register_agent(monitor):
    monitor.register("agent-1")
    info = monitor.get_health("agent-1")
    assert info is not None
    assert info.status == AgentHealth.UNKNOWN
    assert info.heartbeat_count == 0


def test_register_with_metadata(monitor):
    monitor.register("agent-1", metadata={"role": "worker"})
    info = monitor.get_health("agent-1")
    assert info.metadata["role"] == "worker"


def test_unregister_agent(monitor):
    monitor.register("agent-1")
    monitor.unregister("agent-1")
    assert monitor.get_health("agent-1") is None


def test_unregister_nonexistent(monitor):
    monitor.unregister("nonexistent")


# ── 心跳报告 ──────────────────────────────────────────────────────────────


def test_heartbeat_sets_alive(monitor):
    monitor.register("agent-1")
    monitor.heartbeat("agent-1")
    info = monitor.get_health("agent-1")
    assert info.status == AgentHealth.ALIVE
    assert info.heartbeat_count == 1


def test_heartbeat_auto_registers(monitor):
    monitor.heartbeat("auto-agent")
    info = monitor.get_health("auto-agent")
    assert info is not None
    assert info.heartbeat_count == 1


def test_multiple_heartbeats(monitor):
    monitor.register("agent-1")
    for _ in range(5):
        monitor.heartbeat("agent-1")
        time.sleep(0.01)
    info = monitor.get_health("agent-1")
    assert info.heartbeat_count == 5
    assert info.avg_interval > 0


def test_heartbeat_with_metadata(monitor):
    monitor.register("agent-1")
    monitor.heartbeat("agent-1", metadata={"task": "processing"})
    info = monitor.get_health("agent-1")
    assert info.metadata["task"] == "processing"


# ── 状态计算 ──────────────────────────────────────────────────────────────


def test_status_unknown_before_heartbeat(monitor):
    monitor.register("agent-1")
    info = monitor.get_health("agent-1")
    assert info.status == AgentHealth.UNKNOWN


def test_status_alive_after_recent_heartbeat(monitor):
    monitor.register("agent-1")
    monitor.heartbeat("agent-1")
    info = monitor.get_health("agent-1")
    assert info.status == AgentHealth.ALIVE


def test_status_degraded_after_threshold(monitor):
    mon = HeartbeatMonitor(timeout_seconds=1.0, degraded_threshold=0.05)
    mon.register("agent-1")
    mon.heartbeat("agent-1")
    time.sleep(0.1)
    info = mon.get_health("agent-1")
    assert info.status == AgentHealth.DEGRADED


def test_status_dead_after_timeout(monitor):
    mon = HeartbeatMonitor(timeout_seconds=0.05, degraded_threshold=0.02)
    mon.register("agent-1")
    mon.heartbeat("agent-1")
    time.sleep(0.1)
    info = mon.get_health("agent-1")
    assert info.status == AgentHealth.DEAD


# ── 回调通知 ──────────────────────────────────────────────────────────────


def test_status_change_callback(monitor):
    notifications = []
    monitor.on_status_change(lambda agent_id, old, new: notifications.append((agent_id, old, new)))
    monitor.register("agent-1")
    monitor.heartbeat("agent-1")
    assert len(notifications) == 1
    assert notifications[0] == ("agent-1", AgentHealth.UNKNOWN, AgentHealth.ALIVE)


def test_no_callback_when_status_unchanged(monitor):
    notifications = []
    monitor.on_status_change(lambda agent_id, old, new: notifications.append((agent_id, old, new)))
    monitor.register("agent-1")
    monitor.heartbeat("agent-1")
    notifications.clear()
    monitor.heartbeat("agent-1")
    assert len(notifications) == 0


# ── 集群健康 ──────────────────────────────────────────────────────────────


def test_cluster_health_empty(monitor):
    health = monitor.get_cluster_health()
    assert health["total"] == 0
    assert health["health_ratio"] == 0.0


def test_cluster_health_mixed(monitor):
    mon = HeartbeatMonitor(timeout_seconds=0.05, degraded_threshold=0.02)
    mon.register("agent-1")
    mon.register("agent-2")
    mon.heartbeat("agent-1")
    mon.heartbeat("agent-2")
    time.sleep(0.1)
    health = mon.get_cluster_health()
    assert health["total"] == 2
    assert health["dead"] == 2
    assert health["alive"] == 0


def test_cluster_health_all_alive(monitor):
    monitor.register("agent-1")
    monitor.register("agent-2")
    monitor.heartbeat("agent-1")
    monitor.heartbeat("agent-2")
    health = monitor.get_cluster_health()
    assert health["alive"] == 2
    assert health["health_ratio"] == 1.0


# ── 监控线程 ──────────────────────────────────────────────────────────────


def test_start_stop_monitoring(monitor):
    monitor.register("agent-1")
    monitor.start_monitoring()
    assert monitor._running is True
    monitor.stop_monitoring()
    assert monitor._running is False


def test_start_monitoring_idempotent(monitor):
    monitor.start_monitoring()
    monitor.start_monitoring()
    assert monitor._running is True
    monitor.stop_monitoring()


# ── AgentHealthInfo 属性 ──────────────────────────────────────────────────


def test_last_heartbeat_ago_never():
    info = AgentHealthInfo(agent_id="x")
    assert info.last_heartbeat_ago == float("inf")


def test_last_heartbeat_ago_recent():
    info = AgentHealthInfo(agent_id="x", last_heartbeat=time.time())
    assert info.last_heartbeat_ago >= 0
    assert info.last_heartbeat_ago < 1.0


# ── HeartbeatRecord ───────────────────────────────────────────────────────


def test_heartbeat_record_defaults():
    rec = HeartbeatRecord(agent_id="x", timestamp=1.0)
    assert rec.metadata == {}


def test_heartbeat_record_with_metadata():
    rec = HeartbeatRecord(agent_id="x", timestamp=1.0, metadata={"k": "v"})
    assert rec.metadata["k"] == "v"
