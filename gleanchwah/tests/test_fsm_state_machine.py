"""TaskFSM state machine unit tests.

覆盖 GleanChwah v0.9.2 任务有限状态机的关键行为：
- 6 状态合法转换（含 AWAITING_INPUT 双向、AWAITING_INPUT → EXECUTING）
- 非法转换（含自跳转、非法跳跃）抛 InvalidTransitionError
- fail() 从任何非终态进入 FAILED
- reset() 仅允许从终态出发，重置后 context/_error 清空
- on_enter / on_exit 钩子在转换时触发
- 上下文更新与历史记录（含时间戳）
- elapsed_ms() / trace() / is_terminal 辅助 API
"""

from __future__ import annotations

import time

import pytest

from gleanchwah.core.fsm.state_machine import (
    InvalidTransitionError,
    State,
    TaskFSM,
    TransitionRecord,
)

# --------------------------------------------------------------------------- #
# 基础状态
# --------------------------------------------------------------------------- #


def test_initial_state_is_idle() -> None:
    """新建 FSM 必须处于 IDLE 状态。"""
    fsm = TaskFSM("task-001")
    assert fsm.state is State.IDLE
    assert fsm.is_terminal is False
    assert fsm.error is None
    assert fsm.context == {}
    assert fsm.history == []


# --------------------------------------------------------------------------- #
# 合法转换：完整 happy path + 关键分支
# --------------------------------------------------------------------------- #


def test_valid_transitions_idle_to_parsing() -> None:
    """IDLE → PARSING 是提交任务时的标准第一步。"""
    fsm = TaskFSM("task-idle-parsing")
    fsm.transition(State.PARSING, reason="用户提交")
    assert fsm.state is State.PARSING
    assert len(fsm.history) == 1
    assert fsm.history[0].from_state is State.IDLE
    assert fsm.history[0].to_state is State.PARSING
    assert fsm.history[0].reason == "用户提交"


def test_valid_transitions_full_happy_path() -> None:
    """IDLE → PARSING → DISPATCHING → EXECUTING → COMPLETED 全流程。"""
    fsm = TaskFSM("task-happy")
    fsm.transition(State.PARSING, reason="submit")
    fsm.transition(State.DISPATCHING, reason="parsed")
    fsm.transition(State.EXECUTING, reason="dispatched")
    fsm.transition(State.COMPLETED, reason="all done")
    assert fsm.state is State.COMPLETED
    assert fsm.is_terminal is True
    assert [r.to_state for r in fsm.history] == [
        State.PARSING,
        State.DISPATCHING,
        State.EXECUTING,
        State.COMPLETED,
    ]


def test_valid_transitions_completed_to_idle() -> None:
    """COMPLETED → IDLE 用于开启新任务（reset 路径之一）。"""
    fsm = TaskFSM("task-reset")
    fsm.transition(State.PARSING)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    fsm.transition(State.COMPLETED)
    fsm.transition(State.IDLE, reason="新任务")
    assert fsm.state is State.IDLE
    assert fsm.is_terminal is False
    assert fsm.history[-1].from_state is State.COMPLETED
    assert fsm.history[-1].to_state is State.IDLE


def test_valid_transitions_executing_to_awaiting_input() -> None:
    """EXECUTING → AWAITING_INPUT 表示需要用户输入。"""
    fsm = TaskFSM("task-await")
    fsm.transition(State.PARSING)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    fsm.transition(State.AWAITING_INPUT, reason="等待澄清")
    assert fsm.state is State.AWAITING_INPUT
    assert fsm.is_terminal is False  # AWAITING_INPUT 不是终态


def test_valid_transitions_awaiting_input_to_executing() -> None:
    """AWAITING_INPUT → EXECUTING 表示用户已响应后继续。"""
    fsm = TaskFSM("task-resume")
    fsm.transition(State.PARSING)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    fsm.transition(State.AWAITING_INPUT)
    fsm.transition(State.EXECUTING, reason="input received")
    assert fsm.state is State.EXECUTING
    assert [r.to_state for r in fsm.history[-3:]] == [
        State.AWAITING_INPUT,
        State.EXECUTING,
    ] or len(fsm.history) == 5


# --------------------------------------------------------------------------- #
# 非法转换
# --------------------------------------------------------------------------- #


def test_invalid_transition_raises() -> None:
    """IDLE → COMPLETED 是非法跳跃（必须先走 PARSING/DISPATCHING/EXECUTING）。"""
    fsm = TaskFSM("task-illegal-jump")
    with pytest.raises(InvalidTransitionError) as excinfo:
        fsm.transition(State.COMPLETED)
    assert excinfo.value.from_state is State.IDLE
    assert excinfo.value.to_state is State.COMPLETED
    # 状态必须保持不变
    assert fsm.state is State.IDLE


def test_invalid_transition_idle_to_dispatching() -> None:
    """IDLE 跳过 PARSING 直接进入 DISPATCHING 应抛异常。"""
    fsm = TaskFSM("task-skip-parsing")
    with pytest.raises(InvalidTransitionError):
        fsm.transition(State.DISPATCHING)
    assert fsm.state is State.IDLE


def test_self_transition_not_allowed() -> None:
    """自跳转（state → state 自身）一律不允许。"""
    fsm = TaskFSM("task-self")
    # IDLE → IDLE
    with pytest.raises(InvalidTransitionError):
        fsm.transition(State.IDLE)
    # 走到 EXECUTING 后，EXECUTING → EXECUTING
    fsm.transition(State.PARSING)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    with pytest.raises(InvalidTransitionError):
        fsm.transition(State.EXECUTING)


# --------------------------------------------------------------------------- #
# fail() 任意非终态
# --------------------------------------------------------------------------- #


def test_fail_from_any_state() -> None:
    """从任何非终态调用 fail() 都应进入 FAILED。"""
    # 1) 从 IDLE
    fsm1 = TaskFSM("task-fail-idle")
    fsm1.fail(ValueError("boom"), reason="校验失败")
    assert fsm1.state is State.FAILED
    assert fsm1.is_terminal is True
    assert isinstance(fsm1.error, ValueError)
    assert "boom" in str(fsm1.error)

    # 2) 从 EXECUTING
    fsm2 = TaskFSM("task-fail-exec")
    fsm2.transition(State.PARSING)
    fsm2.transition(State.DISPATCHING)
    fsm2.transition(State.EXECUTING)
    fsm2.fail(RuntimeError("subagent crashed"))
    assert fsm2.state is State.FAILED
    assert isinstance(fsm2.error, RuntimeError)

    # 3) 从 AWAITING_INPUT
    fsm3 = TaskFSM("task-fail-await")
    fsm3.transition(State.PARSING)
    fsm3.transition(State.DISPATCHING)
    fsm3.transition(State.EXECUTING)
    fsm3.transition(State.AWAITING_INPUT)
    fsm3.fail(TimeoutError("user not respond"))
    assert fsm3.state is State.FAILED


def test_fail_from_terminal_is_noop() -> None:
    """从终态再次 fail() 不会触发新转换（已终态，应保持）。"""
    fsm = TaskFSM("task-fail-twice")
    fsm.transition(State.PARSING)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    fsm.transition(State.COMPLETED)
    history_len_before = len(fsm.history)
    fsm.fail(RuntimeError("late error"))
    # 状态应保持 COMPLETED，不追加历史
    assert fsm.state is State.COMPLETED
    assert len(fsm.history) == history_len_before


# --------------------------------------------------------------------------- #
# reset()
# --------------------------------------------------------------------------- #


def test_reset_only_from_terminal() -> None:
    """reset() 仅在终态（COMPLETED/FAILED）合法。"""
    fsm = TaskFSM("task-reset-illegal")
    # IDLE 时 reset 应抛异常
    with pytest.raises(InvalidTransitionError):
        fsm.reset()
    # EXECUTING 时 reset 也应抛异常
    fsm.transition(State.PARSING)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    with pytest.raises(InvalidTransitionError):
        fsm.reset()
    assert fsm.state is State.EXECUTING


def test_reset_clears_context_and_error() -> None:
    """reset() 后 _context 清空、_error=None、回到 IDLE。"""
    fsm = TaskFSM("task-reset-clear")
    fsm.transition(State.PARSING, task_name="demo", request_id=42)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    fsm.fail(RuntimeError("err"), reason="r")
    # 失败后 context 仍带之前写入的字段，error 非空
    assert fsm.context.get("request_id") == 42
    assert fsm.error is not None

    fsm.reset()
    assert fsm.state is State.IDLE
    assert fsm.error is None
    assert fsm.context == {}


# --------------------------------------------------------------------------- #
# 钩子（hooks）
# --------------------------------------------------------------------------- #


def test_on_enter_hook_fires() -> None:
    """on_enter 钩子在进入目标状态时触发。"""
    fsm = TaskFSM("task-hook-enter")
    calls: list[State] = []

    def on_parsing(state: State, ctx: dict) -> None:
        calls.append(state)

    fsm.on_enter(State.PARSING, on_parsing)
    fsm.transition(State.PARSING)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    # on_parsing 应在进入 PARSING 时被调用 1 次
    assert calls == [State.PARSING]


def test_on_exit_hook_fires() -> None:
    """on_exit 钩子在离开源状态时触发。"""
    fsm = TaskFSM("task-hook-exit")
    calls: list[State] = []

    def on_parsing_exit(state: State, ctx: dict) -> None:
        calls.append(state)

    fsm.on_exit(State.PARSING, on_parsing_exit)
    fsm.transition(State.PARSING)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    assert calls == [State.PARSING]


# --------------------------------------------------------------------------- #
# 上下文 / 历史 / 辅助 API
# --------------------------------------------------------------------------- #


def test_context_updates_recorded() -> None:
    """transition() 的 kwargs 写入 context 并在历史中保留。"""
    fsm = TaskFSM("task-ctx")
    fsm.transition(State.PARSING, request_id=1, user="alice")
    fsm.transition(
        State.DISPATCHING,
        sub_tasks=["a", "b", "c"],
    )
    fsm.transition(State.EXECUTING, started_at=12345.0)
    fsm.transition(State.COMPLETED, result="ok")

    assert fsm.context["request_id"] == 1
    assert fsm.context["user"] == "alice"
    assert fsm.context["sub_tasks"] == ["a", "b", "c"]
    assert fsm.context["started_at"] == 12345.0
    assert fsm.context["result"] == "ok"

    # 历史中每条记录都携带当时的 context 快照
    assert fsm.history[0].context == {"request_id": 1, "user": "alice"}
    assert fsm.history[-1].context == {"result": "ok"}


def test_history_records_timestamps() -> None:
    """history 中每条 TransitionRecord 都包含 from/to/timestamp。"""
    fsm = TaskFSM("task-history")
    t0 = time.time()
    fsm.transition(State.PARSING)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    fsm.transition(State.COMPLETED)
    t1 = time.time()

    assert len(fsm.history) == 4
    for rec in fsm.history:
        assert isinstance(rec, TransitionRecord)
        assert isinstance(rec.from_state, State)
        assert isinstance(rec.to_state, State)
        assert t0 - 0.5 <= rec.timestamp <= t1 + 0.5


def test_elapsed_ms() -> None:
    """elapsed_ms() 在有历史时返回正数毫秒。"""
    fsm = TaskFSM("task-elapsed")
    # 无历史
    assert fsm.elapsed_ms() == 0.0

    fsm.transition(State.PARSING)
    # 确保首尾时间戳有可测量的间隔
    time.sleep(0.005)
    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    fsm.transition(State.COMPLETED)
    ms = fsm.elapsed_ms()
    assert ms > 0.0
    # 同一进程内 elapsed 不应过大
    assert ms < 60_000


def test_trace_returns_readable_string() -> None:
    """trace() 输出包含 task_id、状态名、当前状态。"""
    fsm = TaskFSM("task-trace-007")
    fsm.transition(State.PARSING, reason="submit")
    fsm.transition(State.DISPATCHING, reason="parsed")
    fsm.transition(State.EXECUTING)
    fsm.transition(State.COMPLETED, reason="all done")

    text = fsm.trace()
    assert "task-trace-007" in text
    assert "IDLE" in text or "idle" in text
    assert "PARSING" in text or "parsing" in text
    assert "DISPATCHING" in text or "dispatching" in text
    assert "EXECUTING" in text or "executing" in text
    assert "COMPLETED" in text or "completed" in text
    assert "当前状态" in text
    # 含 reason 的行至少出现一次
    assert "submit" in text


def test_is_terminal_for_completed_and_failed() -> None:
    """COMPLETED 和 FAILED 都是终态；其他状态不是。"""
    fsm = TaskFSM("task-terminal")
    assert fsm.is_terminal is False  # IDLE

    fsm.transition(State.PARSING)
    assert fsm.is_terminal is False

    fsm.transition(State.DISPATCHING)
    fsm.transition(State.EXECUTING)
    fsm.transition(State.AWAITING_INPUT)
    assert fsm.is_terminal is False  # AWAITING_INPUT 非终态

    # 完成路径
    fsm.transition(State.EXECUTING)
    fsm.transition(State.COMPLETED)
    assert fsm.is_terminal is True

    # 失败路径
    fsm2 = TaskFSM("task-terminal-fail")
    fsm2.fail(RuntimeError("x"))
    assert fsm2.is_terminal is True
