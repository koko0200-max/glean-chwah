"""HostAgent 有限状态机 (Finite State Machine)

借鉴 Microsoft UFO² 的 HostAgent FSM 设计，独立实现。

UFO² 参考：HostAgent 通过 FSM 管理任务执行各阶段，
包括主执行循环、子任务分配、等待用户输入、任务完成、错误处理。

本实现特性：
- 6 个明确定义的状态
- 状态转换守卫（非法转换抛异常）
- 完整执行轨迹记录（可回溯、可调试）
- 错误恢复钩子
- 上下文数据传递
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class State(StrEnum):
    """任务执行状态。

    状态流转图：

        IDLE ──submit──> PARSING ──parsed──> DISPATCHING
                          │                     │
                          │error                │dispatched
                          ▼                     ▼
                        FAILED ◄──error── EXECUTING
                          ▲                     │
                          │            ┌────────┼────────┐
                          │            │        │        │
                          │         completed  error  need_input
                          │            │        │        │
                          │            ▼        │        ▼
                          │        COMPLETED    │  AWAITING_INPUT
                          │                     │        │
                          │                     │   input_received
                          │                     │        │
                          │                     │        ▼
                          └─────────────────────┴── EXECUTING (继续)
    """

    IDLE = "idle"
    PARSING = "parsing"
    DISPATCHING = "dispatching"
    EXECUTING = "executing"
    AWAITING_INPUT = "awaiting_input"
    COMPLETED = "completed"
    FAILED = "failed"


# 合法状态转换表：{当前状态: {允许的下一状态集合}}
_VALID_TRANSITIONS: dict[State, set[State]] = {
    State.IDLE: {State.PARSING, State.FAILED},
    State.PARSING: {State.DISPATCHING, State.FAILED},
    State.DISPATCHING: {State.EXECUTING, State.FAILED},
    State.EXECUTING: {State.COMPLETED, State.FAILED, State.AWAITING_INPUT},
    State.AWAITING_INPUT: {State.EXECUTING, State.FAILED},
    State.COMPLETED: {State.IDLE},  # 完成后的新任务
    State.FAILED: {State.IDLE},  # 失败后可重置
}


@dataclass
class TransitionRecord:
    """单次状态转换记录。"""

    from_state: State
    to_state: State
    timestamp: float
    reason: str = ""
    context: dict[str, Any] = field(default_factory=dict)


class InvalidTransitionError(Exception):
    """非法状态转换异常。"""

    def __init__(self, from_state: State, to_state: Any) -> None:
        from_val = from_state.value if isinstance(from_state, State) else str(from_state)
        to_val = to_state.value if isinstance(to_state, State) else str(to_state)
        valid = (
            [s.value for s in _VALID_TRANSITIONS[from_state]]
            if from_state in _VALID_TRANSITIONS
            else []
        )
        super().__init__(
            f"非法状态转换: {from_val} → {to_val}. 允许的转换: {valid}",
        )
        self.from_state = from_state
        self.to_state = to_state


# 状态进入/退出钩子类型
StateHook = Callable[[State, dict[str, Any]], None]


class TaskFSM:
    """任务执行有限状态机。

    Args:
        task_id: 任务唯一标识

    Example:
        >>> fsm = TaskFSM("task-001")
        >>> fsm.transition(State.PARSING, reason="用户提交任务")
        >>> fsm.transition(State.DISPATCHING, reason="解析完成，分发子任务")
        >>> fsm.transition(State.EXECUTING)
        >>> fsm.transition(State.COMPLETED, reason="全部子任务完成")
        >>> fsm.state
        <State.COMPLETED: 'completed'>
    """

    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        self._state = State.IDLE
        self._history: list[TransitionRecord] = []
        self._context: dict[str, Any] = {}
        self._on_enter: dict[State, list[StateHook]] = {s: [] for s in State}
        self._on_exit: dict[State, list[StateHook]] = {s: [] for s in State}
        self._error: Exception | None = None

    @property
    def state(self) -> State:
        """当前状态。"""
        return self._state

    @property
    def history(self) -> list[TransitionRecord]:
        """完整状态转换历史（只读副本）。"""
        return list(self._history)

    @property
    def context(self) -> dict[str, Any]:
        """状态机共享上下文。"""
        return self._context

    @property
    def error(self) -> Exception | None:
        """最近一次的异常（若状态为 FAILED）。"""
        return self._error

    @property
    def is_terminal(self) -> bool:
        """是否处于终态（COMPLETED 或 FAILED）。"""
        return self._state in (State.COMPLETED, State.FAILED)

    def transition(
        self,
        to_state: State,
        reason: str = "",
        **context_updates: Any,
    ) -> None:
        """执行状态转换。

        Args:
            to_state: 目标状态
            reason: 转换原因（记入历史）
            **context_updates: 更新到上下文的数据

        Raises:
            InvalidTransitionError: 非法转换
        """
        if to_state not in _VALID_TRANSITIONS[self._state]:
            raise InvalidTransitionError(self._state, to_state)

        # 执行退出钩子
        for hook in self._on_exit[self._state]:
            hook(self._state, self._context)

        # 记录转换
        record = TransitionRecord(
            from_state=self._state,
            to_state=to_state,
            timestamp=time.time(),
            reason=reason,
            context=dict(context_updates),
        )
        self._history.append(record)

        # 更新上下文
        self._context.update(context_updates)

        # 切换状态
        _previous = self._state
        self._state = to_state

        # 执行进入钩子
        for hook in self._on_enter[to_state]:
            hook(to_state, self._context)

    def fail(self, error: Exception, reason: str = "") -> None:
        """进入失败状态（从任何非终态）。

        Args:
            error: 导致失败的异常
            reason: 附加说明
        """
        self._error = error
        if not self.is_terminal:
            self.transition(
                State.FAILED,
                reason=reason or f"异常: {type(error).__name__}: {error}",
            )

    def reset(self) -> None:
        """从终态重置到 IDLE（开始新任务）。"""
        if not self.is_terminal:
            raise InvalidTransitionError(self._state, State.IDLE)
        self.transition(State.IDLE, reason="重置开始新任务")
        self._error = None
        self._context.clear()

    def on_enter(self, state: State, hook: StateHook) -> None:
        """注册状态进入钩子。"""
        self._on_enter[state].append(hook)

    def on_exit(self, state: State, hook: StateHook) -> None:
        """注册状态退出钩子。"""
        self._on_exit[state].append(hook)

    def elapsed_ms(self) -> float:
        """从首次转换到当前的耗时（毫秒）。"""
        if not self._history:
            return 0.0
        start = self._history[0].timestamp
        end = self._history[-1].timestamp if self.is_terminal else time.time()
        return (end - start) * 1000

    def trace(self) -> str:
        """生成人类可读的执行轨迹。"""
        lines = [f"TaskFSM[{self.task_id}] 状态轨迹："]
        for rec in self._history:
            ts = time.strftime("%H:%M:%S", time.localtime(rec.timestamp))
            lines.append(
                f"  [{ts}] {rec.from_state.value} → {rec.to_state.value}"
                + (f"  ({rec.reason})" if rec.reason else ""),
            )
        lines.append(f"  当前状态: {self._state.value}")
        if self._error:
            lines.append(f"  异常: {type(self._error).__name__}: {self._error}")
        return "\n".join(lines)
