"""MultiLevelContext — D2 多层上下文。

借鉴 D3D-VLP §3.2 的 multi-level context：
任务级/会话级/领域级三层上下文自动组装。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ContextLayer:
    """一层上下文。"""

    level: str  # "task" / "session" / "domain"
    content: str
    priority: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)


class MultiLevelContext:
    """三层上下文管理器。

    Usage::

        ctx = MultiLevelContext()
        ctx.add_task("current task info")
        ctx.add_session("previous conversation summary")
        ctx.add_domain("domain knowledge")
        assembled = ctx.assemble("user query")
    """

    def __init__(self) -> None:
        self._task: list[ContextLayer] = []
        self._session: list[ContextLayer] = []
        self._domain: list[ContextLayer] = []

    def add_task(self, content: str, priority: float = 1.0) -> None:
        self._task.append(ContextLayer(level="task", content=content, priority=priority))

    def add_session(self, content: str, priority: float = 0.8) -> None:
        self._session.append(ContextLayer(level="session", content=content, priority=priority))

    def add_domain(self, content: str, priority: float = 0.6) -> None:
        self._domain.append(ContextLayer(level="domain", content=content, priority=priority))

    def assemble(self, query: str = "", max_tokens: int = 4096) -> str:
        """组装三层上下文，按优先级排序。"""
        all_layers = self._task + self._session + self._domain
        all_layers.sort(key=lambda x: x.priority, reverse=True)

        parts: list[str] = []
        total_len = 0
        for layer in all_layers:
            if total_len + len(layer.content) > max_tokens:
                break
            parts.append(f"[{layer.level}] {layer.content}")
            total_len += len(layer.content)

        return "\n".join(parts) if parts else ""

    def clear_task(self) -> None:
        self._task.clear()

    def clear_session(self) -> None:
        self._session.clear()

    @property
    def task_count(self) -> int:
        return len(self._task)

    @property
    def session_count(self) -> int:
        return len(self._session)

    @property
    def domain_count(self) -> int:
        return len(self._domain)


__all__ = ["MultiLevelContext", "ContextLayer"]
