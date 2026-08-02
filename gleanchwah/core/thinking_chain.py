"""ThinkingChainEmitter — Agent 思考链事件发射器（P0 优先）.

按 UPGRADE_PLAN.md 方案三 + 评估建议：
  - 复用 EventBus（已有，非新建通道）
  - 复用 observability/tracing.py 的 trace() 装饰器
  - SSE 推送（已在 desktop/server/api.py 实现）
  - 与 Hermes 今日交付的 skill_executor 策略模式集成

Usage::

    emitter = ThinkingChainEmitter(event_bus)
    task_id = emitter.start_task("帮我分析上周销量")
    emitter.emit_step_started(1, "读取数据库")
    emitter.emit_step_completed(1, 1500, "共23条记录")
    emitter.complete_task("分析完成，销量增长5%")
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ThinkingEventType(StrEnum):
    TASK_RECEIVED = "task_received"
    TASK_DECOMPOSED = "task_decomposed"
    STEP_STARTED = "step_started"
    STEP_COMPLETED = "step_completed"
    STEP_FAILED = "step_failed"
    STATE_CHANGED = "state_changed"
    THINKING = "thinking"
    PROGRESS = "progress"
    TASK_COMPLETED = "task_completed"
    TASK_FAILED = "task_failed"


@dataclass
class ThinkingEvent:
    """思考链事件。"""

    event_type: ThinkingEventType
    timestamp: float = field(default_factory=time.time)
    task_id: str = ""
    step_id: int | None = None
    title: str = ""
    detail: str = ""
    status: str = "info"
    duration_ms: float = 0.0
    progress: tuple[int, int] = (0, 0)
    metadata: dict[str, Any] = field(default_factory=dict)


class ThinkingChainEmitter:
    """思考链事件发射器。

    将 FSM 状态转换、Planner 步骤更新统一为结构化事件，
    通过 EventBus → SSE 推送到前端。
    """

    def __init__(self, event_bus: Any):
        self._event_bus = event_bus
        self._task_id: str = ""
        self._events: list[ThinkingEvent] = []
        self._start_time: float = 0.0

    # ── 任务生命周期 ─────────────────────────────────────────────────────

    def start_task(self, query: str) -> str:
        """开始新任务，返回 task_id。"""
        self._task_id = uuid.uuid4().hex[:8]
        self._events.clear()
        self._start_time = time.monotonic()
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.TASK_RECEIVED,
                task_id=self._task_id,
                title=f"任务: {query[:80]}",
            )
        )
        return self._task_id

    def complete_task(self, summary: str = "") -> str:
        """任务完成。返回摘要。"""
        elapsed = time.monotonic() - self._start_time
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.TASK_COMPLETED,
                task_id=self._task_id,
                title="任务完成",
                detail=summary[:200] if summary else "",
                status="success",
                duration_ms=elapsed * 1000,
            )
        )
        return summary

    def fail_task(self, error: str) -> None:
        """任务失败。"""
        elapsed = time.monotonic() - self._start_time
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.TASK_FAILED,
                task_id=self._task_id,
                title="任务失败",
                detail=error[:200],
                status="error",
                duration_ms=elapsed * 1000,
            )
        )

    # ── 步骤事件 ─────────────────────────────────────────────────────────

    def emit_decomposition(self, steps: list[dict]) -> None:
        """任务拆解。"""
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.TASK_DECOMPOSED,
                task_id=self._task_id,
                title=f"拆解为 {len(steps)} 步",
                detail="\n".join(f"  {i + 1}. {s.get('action', '')}" for i, s in enumerate(steps)),
                progress=(0, len(steps)),
            )
        )

    def emit_step_started(self, step_id: int, action: str) -> None:
        """步骤开始。"""
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.STEP_STARTED,
                task_id=self._task_id,
                step_id=step_id,
                title=action,
            )
        )

    def emit_step_completed(self, step_id: int, duration_ms: float, result: str = "") -> None:
        """步骤完成。"""
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.STEP_COMPLETED,
                task_id=self._task_id,
                step_id=step_id,
                title=f"完成 ({duration_ms:.0f}ms)",
                detail=result[:200],
                duration_ms=duration_ms,
                status="success",
            )
        )

    def emit_step_failed(self, step_id: int, error: str) -> None:
        """步骤失败。"""
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.STEP_FAILED,
                task_id=self._task_id,
                step_id=step_id,
                title="失败",
                detail=error[:200],
                status="error",
            )
        )

    # ── 中间事件 ─────────────────────────────────────────────────────────

    def emit_thinking(self, message: str) -> None:
        """Agent 中间思考。"""
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.THINKING,
                task_id=self._task_id,
                title="思考中",
                detail=message[:200],
            )
        )

    def emit_state_change(self, from_state: str, to_state: str) -> None:
        """FSM 状态转换。"""
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.STATE_CHANGED,
                task_id=self._task_id,
                title=f"{from_state} → {to_state}",
            )
        )

    def emit_progress(self, current: int, total: int) -> None:
        """进度更新。"""
        self._emit(
            ThinkingEvent(
                event_type=ThinkingEventType.PROGRESS,
                task_id=self._task_id,
                progress=(current, total),
                title=f"{current}/{total}",
            )
        )

    # ── 内部 ─────────────────────────────────────────────────────────────

    def _emit(self, event: ThinkingEvent) -> None:
        """发射事件到 EventBus。"""
        self._events.append(event)
        if self._event_bus and hasattr(self._event_bus, "publish"):
            self._event_bus.publish("thinking_chain", event)

    @property
    def events(self) -> list[ThinkingEvent]:
        return list(self._events)

    @property
    def task_id(self) -> str:
        return self._task_id

    @property
    def step_count(self) -> int:
        return sum(1 for e in self._events if e.event_type == ThinkingEventType.STEP_STARTED)

    def get_summary(self) -> dict[str, Any]:
        """获取当前任务的摘要。"""
        elapsed = (time.monotonic() - self._start_time) * 1000 if self._start_time else 0
        return {
            "task_id": self._task_id,
            "events_count": len(self._events),
            "steps": self.step_count,
            "elapsed_ms": round(elapsed, 0),
            "last_event": self._events[-1].event_type.value if self._events else "none",
        }
