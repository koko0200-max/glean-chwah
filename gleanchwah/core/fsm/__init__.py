"""拾遗核心引擎层：HostAgent FSM 三件套（统一权威实现）。

本包由 `gleanchwah/core/`（独立快照）整合迁入，作为 `gleanchwah` 主包内
任务执行生命周期管理的**单一权威实现**，消除与 `orchestrator.py`
并存的双状态机架构债。

包含：
- ``state_machine``: HostAgent 有限状态机（FR-01）
- ``blackboard``: Agent 间黑板通信（FR-02）
- ``puppeteer``: API/GUI 混合执行（FR-03）

借鉴：Microsoft UFO² AgentOS（MIT）、smolagents 极简核心循环思路。
"""

from __future__ import annotations

from gleanchwah.core.fsm.blackboard import (
    AccessRecord,
    Blackboard,
    BlackboardEntry,
    WatchCallback,
)
from gleanchwah.core.fsm.puppeteer import (
    ActionResult,
    ActionStatus,
    APIBackend,
    ExecutionBackend,
    ExecutionPath,
    GUIBackend,
    Puppeteer,
)
from gleanchwah.core.fsm.state_machine import (
    InvalidTransitionError,
    State,
    StateHook,
    TaskFSM,
    TransitionRecord,
)

__all__ = [
    # FSM
    "State",
    "TaskFSM",
    "TransitionRecord",
    "InvalidTransitionError",
    "StateHook",
    "TaskLifecycleBridge",
    # Blackboard
    "Blackboard",
    "BlackboardEntry",
    "AccessRecord",
    "WatchCallback",
    # Puppeteer
    "Puppeteer",
    "ExecutionBackend",
    "APIBackend",
    "GUIBackend",
    "ExecutionPath",
    "ActionStatus",
    "ActionResult",
]


# ── TaskStatus ↔ State 桥接 ────────────────────────────────────────────
# orchestrator.TaskStatus 描述「任务执行结果维度」（pending/running/...），
# fsm.State 描述「任务生命周期维度」（IDLE/PARSING/.../COMPLETED）。
# 两者语义正交，桥接映射而非强制替换，保证向后兼容。


class TaskLifecycleBridge:
    """Orchestrator 任务状态 与 FSM 生命周期状态 的桥接器。

    将 Orchestrator 的任务执行流程驱动为 FSM 状态流转，
    使一次任务执行产生完整、可回溯的 FSM 轨迹（存入 Blackboard）。

    Example:
        >>> bridge = TaskLifecycleBridge(task_id="task-001")
        >>> bridge.start_parsing(reason="用户提交")
        >>> bridge.start_dispatching()
        >>> bridge.start_executing()
        >>> bridge.complete(reason="全部子任务完成")
        >>> bridge.fsm.state
        <State.COMPLETED: 'completed'>
    """

    def __init__(self, task_id: str, blackboard: Blackboard | None = None) -> None:
        self.fsm = TaskFSM(task_id)
        self.blackboard = blackboard or Blackboard()
        self.task_id = task_id

    def start_parsing(self, reason: str = "任务提交") -> None:
        self.fsm.transition(State.PARSING, reason=reason)
        self._record("parsing")

    def start_dispatching(self, reason: str = "解析完成，分发子任务") -> None:
        self.fsm.transition(State.DISPATCHING, reason=reason)
        self._record("dispatching")

    def start_executing(self, reason: str = "开始执行") -> None:
        self.fsm.transition(State.EXECUTING, reason=reason)
        self._record("executing")

    def await_input(self, reason: str = "等待用户输入") -> None:
        self.fsm.transition(State.AWAITING_INPUT, reason=reason)
        self._record("awaiting_input")

    def resume(self, reason: str = "收到输入，继续执行") -> None:
        self.fsm.transition(State.EXECUTING, reason=reason)
        self._record("executing")

    def complete(self, reason: str = "任务完成") -> None:
        self.fsm.transition(State.COMPLETED, reason=reason)
        self._record("completed")

    def fail(self, error: Exception, reason: str = "") -> None:
        self.fsm.fail(error, reason=reason)
        self._record("failed", detail=f"{type(error).__name__}: {error}")

    def _record(self, status: str, detail: str = "") -> None:
        """将当前 FSM 状态快照写入 Blackboard（可回溯审计）。"""
        self.blackboard.write(
            namespace=f"task:{self.task_id}",
            key="fsm_state",
            value=self.fsm.state.value,
            writer="orchestrator",
        )
        self.blackboard.write(
            namespace=f"task:{self.task_id}",
            key="fsm_status",
            value=status,
            writer="orchestrator",
        )

    def trace(self) -> str:
        """返回人类可读的 FSM 执行轨迹。"""
        return self.fsm.trace()
