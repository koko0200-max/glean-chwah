"""Blackboard 全局黑板通信机制

借鉴 Microsoft UFO² 的 Blackboard 设计：
HostAgent 通过全局黑板接口与 AppAgents 交换中间结果、
依赖状态和执行元数据，支持跨应用复杂工作流协调，
并为系统调试和回放提供透明性。

本实现特性：
- 命名空间隔离（每个子任务独立命名空间）
- 读写历史追踪（可回放）
- 观察者模式（值变更通知）
- 过期策略（TTL）
- 线程安全
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

logger = logging.getLogger(__name__)
from dataclasses import dataclass, field  # noqa: E402
from typing import Any  # noqa: E402


@dataclass
class BlackboardEntry:
    """黑板上的单条记录。"""

    key: str
    value: Any
    namespace: str
    writer: str  # 写入者标识（如 agent 名称）
    timestamp: float = field(default_factory=time.time)
    ttl: float | None = None  # 存活时间（秒），None 表示永不过期

    @property
    def is_expired(self) -> bool:
        """是否已过期。"""
        if self.ttl is None:
            return False
        return (time.time() - self.timestamp) > self.ttl


@dataclass
class AccessRecord:
    """一次读写操作记录（用于回放与审计）。"""

    action: str  # "read" | "write" | "delete"
    key: str
    namespace: str
    actor: str
    timestamp: float = field(default_factory=time.time)
    detail: str = ""


# 值变更回调：fn(namespace, key, new_value, old_value)
WatchCallback = Callable[[str, str, Any, Any], None]


class Blackboard:
    """Agent 间全局黑板。

    线程安全的键值存储，支持命名空间隔离与变更通知。

    Example:
        >>> bb = Blackboard()
        >>> bb.write("subtask_1", "result", {"rows": 42}, writer="excel_agent")
        >>> bb.read("subtask_1", "result")
        {'rows': 42}
        >>> bb.read("subtask_1", "missing", default="N/A")
        'N/A'
    """

    def __init__(self) -> None:
        self._store: dict[str, dict[str, BlackboardEntry]] = {}
        self._lock = threading.RLock()
        self._history: list[AccessRecord] = []
        self._watchers: dict[str, list[WatchCallback]] = {}  # key: "ns:key" 或 "ns:*"

    # ---------- 核心读写 ----------

    def write(
        self,
        namespace: str,
        key: str,
        value: Any,
        writer: str = "system",
        ttl: float | None = None,
    ) -> None:
        """写入数据到黑板。

        Args:
            namespace: 命名空间（通常为子任务 ID）
            key: 键名
            value: 值（任意可序列化对象）
            writer: 写入者标识
            ttl: 可选存活时间（秒）
        """
        with self._lock:
            ns = self._store.setdefault(namespace, {})
            old_value = ns[key].value if key in ns else None
            ns[key] = BlackboardEntry(
                key=key,
                value=value,
                namespace=namespace,
                writer=writer,
                ttl=ttl,
            )
            self._record("write", namespace, key, writer, f"value_type={type(value).__name__}")
        self._notify(namespace, key, value, old_value)

    def read(
        self,
        namespace: str,
        key: str,
        default: Any = None,
        reader: str = "system",
    ) -> Any:
        """从黑板读取数据。

        Args:
            namespace: 命名空间
            key: 键名
            default: 键不存在或已过期时的默认值
            reader: 读取者标识（用于审计）

        Returns:
            存储的值，或 default
        """
        with self._lock:
            entry = self._store.get(namespace, {}).get(key)
            self._record("read", namespace, key, reader)
            if entry is None or entry.is_expired:
                return default
            return entry.value

    def delete(self, namespace: str, key: str, actor: str = "system") -> bool:
        """删除键。返回是否存在并删除成功。"""
        with self._lock:
            ns = self._store.get(namespace, {})
            if key in ns:
                old_value = ns[key].value
                del ns[key]
                self._record("delete", namespace, key, actor)
                self._notify(namespace, key, None, old_value)
                return True
            return False

    # ---------- 命名空间操作 ----------

    def keys(self, namespace: str) -> list[str]:
        """列出命名空间下所有未过期键。"""
        with self._lock:
            return [k for k, e in self._store.get(namespace, {}).items() if not e.is_expired]

    def snapshot(self, namespace: str) -> dict[str, Any]:
        """获取命名空间的完整快照（键→值）。"""
        with self._lock:
            return {
                k: e.value for k, e in self._store.get(namespace, {}).items() if not e.is_expired
            }

    def clear_namespace(self, namespace: str, actor: str = "system") -> int:
        """清空命名空间，返回清除的键数量。"""
        with self._lock:
            count = len(self._store.get(namespace, {}))
            self._store[namespace] = {}
            self._record("delete", namespace, "*", actor, f"cleared {count} keys")
            return count

    # ---------- 观察者 ----------

    def watch(self, namespace: str, key: str, callback: WatchCallback) -> None:
        """监听某个键的变更。key 可用 "*" 监听整个命名空间。"""
        watch_key = f"{namespace}:{key}"
        with self._lock:
            self._watchers.setdefault(watch_key, []).append(callback)

    def _notify(self, namespace: str, key: str, new_value: Any, old_value: Any) -> None:
        """触发变更通知。"""
        with self._lock:
            callbacks = list(self._watchers.get(f"{namespace}:{key}", []))
            callbacks += self._watchers.get(f"{namespace}:*", [])
        for cb in callbacks:
            try:
                cb(namespace, key, new_value, old_value)
            except Exception as _exc:
                logger.debug("Blackboard observer callback error", exc_info=True)

    # ---------- 历史与回放 ----------

    def _record(self, action: str, namespace: str, key: str, actor: str, detail: str = "") -> None:
        self._history.append(
            AccessRecord(action=action, key=key, namespace=namespace, actor=actor, detail=detail),
        )

    def history(self, namespace: str | None = None) -> list[AccessRecord]:
        """获取访问历史，可按命名空间过滤。"""
        with self._lock:
            if namespace is None:
                return list(self._history)
            return [r for r in self._history if r.namespace == namespace]

    def replay(self, namespace: str) -> str:
        """生成命名空间的可读回放轨迹。"""
        lines = [f"Blackboard 回放 [{namespace}]："]
        for rec in self.history(namespace):
            ts = time.strftime("%H:%M:%S", time.localtime(rec.timestamp))
            lines.append(
                f"  [{ts}] {rec.actor:20s} {rec.action:6s} {rec.key}"
                + (f"  ({rec.detail})" if rec.detail else ""),
            )
        return "\n".join(lines)
