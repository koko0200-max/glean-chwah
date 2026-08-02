"""RunLedger — 运行账本与保守恢复。

为什么需要它
------------
自主 Agent 最大工程风险不是「算错」，而是「卡死」：模型流没结束、工具调用尾部挂住、
等待人工审批超时、进程崩溃留下半截 JSONL……传统做法是「重启即重放」，但重放模型流和
工具调用会引入不确定性，还可能重复副作用（重复发邮件、重复写库）。

Maka Agent 给出的答案很务实——**事件溯源账本 + 保守恢复**：
把所有运行状态以 append-only JSONL 记录下来；崩溃重启时**不重放**，只把非终态的运行
「收敛」到确定的终态（失败/完成），让会话永远不会永久卡在中间状态。

本模块只负责账本与恢复，不依赖任何上层业务，可独立使用。

用法::

    ledger = RunLedger("runs.jsonl")
    with ledger.session("run-123") as run:
        run.record(RunPhase.TOOL_CALLING, tool="sql_gen")
        ...
        run.complete(result="ok")
    # 崩溃后重启
    recovered = ledger.recover()   # 把所有卡死的运行强制收敛到终态
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

# 规范账本路径：CLI(learning self-rotate/dashboard) 与看板脚本的默认账本同源，
# Orchestrator 未显式传 ledger 但开启自转/给了路径时，也落到此处——保证「真实运行
# 自动进入看板可见的账本」这一闭环路径唯一、可对齐。
DEFAULT_LEDGER_PATH = Path.home() / ".gleanchwah" / "data" / "run_ledger.jsonl"

# 治理拦截错误前缀：GovernedExecutor 拦截（policy 拒绝 / approval 驳回 / 被叫停）时写在
# ToolCall.error 上。record_agent_execution 据此识别为 RunPhase.BLOCKED 终态——它代表
# 「技能未执行即被门禁拦下」，与 CANCELLED 同源，皆非技能质量信号，需排除出成功率分母。
GOVERNANCE_ERROR_PREFIX = "governance:"


class RunPhase(StrEnum):
    """运行生命周期相位。``COMPLETED / FAILED / CANCELLED`` 为终态。"""

    CREATED = "created"
    RUNNING = "running"
    MODEL_STREAMING = "model_streaming"
    TOOL_CALLING = "tool_calling"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"  # 治理拦截（policy 拒绝 / approval 驳回 / 被叫停）：技能未执行，非质量信号

    @property
    def is_terminal(self) -> bool:
        return self in (RunPhase.COMPLETED, RunPhase.FAILED, RunPhase.CANCELLED, RunPhase.BLOCKED)


@dataclass
class RunEvent:
    """账本中的一条事件记录。"""

    run_id: str
    phase: RunPhase
    ts: float = field(default_factory=lambda: time.time())
    kind: str = "phase"  # phase | recovery | meta
    payload: dict[str, Any] = field(default_factory=dict)

    def to_line(self) -> str:
        return json.dumps(
            {
                "run_id": self.run_id,
                "phase": self.phase.value,
                "ts": self.ts,
                "kind": self.kind,
                "payload": self.payload,
            },
            ensure_ascii=False,
        )

    @classmethod
    def from_line(cls, line: str) -> RunEvent | None:
        try:
            obj = json.loads(line)
            return cls(
                run_id=obj["run_id"],
                phase=RunPhase(obj["phase"]),
                ts=obj.get("ts", time.time()),
                kind=obj.get("kind", "phase"),
                payload=obj.get("payload", {}),
            )
        except (json.JSONDecodeError, KeyError, ValueError):
            return None  # 损坏行：跳过但计入 recovery 审计

    @property
    def phase_obj(self) -> RunPhase:
        return self.phase


class _RunHandle:
    """``with ledger.session(...) as run:`` 的上下文句柄。"""

    def __init__(self, ledger: RunLedger, run_id: str, meta: dict[str, Any]) -> None:
        self._ledger = ledger
        self.run_id = run_id
        self.meta = meta

    def record(self, phase: RunPhase, **payload: Any) -> None:
        self._ledger.append(RunEvent(self.run_id, phase, payload=payload))

    def complete(self, **payload: Any) -> None:
        self.record(RunPhase.COMPLETED, **payload)

    def fail(self, error: str = "", **payload: Any) -> None:
        self.record(RunPhase.FAILED, error=str(error), **payload)

    def cancel(self, **payload: Any) -> None:
        self.record(RunPhase.CANCELLED, **payload)

    def __enter__(self) -> _RunHandle:
        self._ledger.append(RunEvent(self.run_id, RunPhase.RUNNING, payload=self.meta))
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if exc_type is not None:
            self.record(
                RunPhase.FAILED,
                error=f"{exc_type.__name__}: {exc}" if exc else str(exc_type),
            )
        else:
            # 正常退出但未显式 complete —— 视为完成（上层应显式调用 complete）
            last = self._ledger.last_phase(self.run_id)
            if last is None or not last.is_terminal:
                self.record(RunPhase.COMPLETED, auto=True)


class RunLedger:
    """append-only JSONL 运行账本 + 保守恢复。

    线程安全：所有写操作走一把锁，保证多 worker 并发追加不交错。
    恢复语义：**只收敛、不重放**——非终态运行被强制标记终态，不重新执行任何动作。
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()
        self._lock = threading.Lock()

    # -- 写入 ---------------------------------------------------------------

    def append(self, event: RunEvent) -> None:
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(event.to_line() + "\n")

    # -- 读取 ---------------------------------------------------------------

    def events(self, run_id: str | None = None) -> Iterator[RunEvent]:
        """按行读取事件；损坏行自动跳过。可筛选单个 run。"""
        if not self.path.exists():
            return
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                ev = RunEvent.from_line(line)
                if ev is None:
                    continue
                if run_id is None or ev.run_id == run_id:
                    yield ev

    def last_phase(self, run_id: str) -> RunPhase | None:
        last: RunPhase | None = None
        for ev in self.events(run_id):
            last = ev.phase
        return last

    def all_run_ids(self) -> list[str]:
        seen: list[str] = []
        for ev in self.events():
            if ev.run_id not in seen:
                seen.append(ev.run_id)
        return seen

    # -- 会话上下文 ---------------------------------------------------------

    def session(self, run_id: str | None = None, meta: dict[str, Any] | None = None) -> _RunHandle:
        rid = run_id or uuid.uuid4().hex[:12]
        return _RunHandle(self, rid, meta or {})

    # -- 保守恢复 -----------------------------------------------------------

    def recover(self) -> list[str]:
        """扫描所有运行，把非终态的强制收敛到终态。

        收敛规则（对应 Maka 的六类故障场景）：
            收到停止意图标记       -> CANCELLED（用户/外部叫停后崩溃，是「主动取消」而非「失败」）
            CREATED / 无事件        -> FAILED（从未真正开始）
            RUNNING / MODEL_STREAMING / TOOL_CALLING -> FAILED（执行中途卡死）
            WAITING_APPROVAL       -> FAILED（审批等待超时）
        返回被恢复（强制终态化）的运行 ID 列表。

        为什么区分 CANCELLED 与 FAILED：用户主动按下停止键后进程若崩溃，一律记 FAILED
        会污染「成功率/失败率」统计，也会让 GEP 的 execution_fitness 把「被人叫停」误判为
        「技能干砸了」。凡带停止意图标记的运行，收敛到 CANCELLED——既是终态，又不算失败。
        """
        recovered: list[str] = []
        for rid in self.all_run_ids():
            last = self.last_phase(rid)
            if last is not None and last.is_terminal:
                continue
            # 判定收敛后的终态：停止意图优先（主动取消 > 被动失败）
            if self._has_cancel_request(rid):
                terminal = RunPhase.CANCELLED
                reason = "stop_requested"
            elif last is None or last == RunPhase.CREATED:
                terminal = RunPhase.FAILED
                reason = "never_started"
            elif last == RunPhase.WAITING_APPROVAL:
                terminal = RunPhase.FAILED
                reason = "approval_timeout"
            else:  # RUNNING / MODEL_STREAMING / TOOL_CALLING
                terminal = RunPhase.FAILED
                reason = "stuck_non_terminal"
            self.append(
                RunEvent(
                    rid,
                    terminal,
                    kind="recovery",
                    payload={
                        "_recovered": True,
                        "from_phase": last.value if last else None,
                        "reason": reason,
                    },
                )
            )
            recovered.append(rid)
        return recovered

    def recover_to_completed(self, run_id: str) -> bool:
        """特例：若确认某运行实际已成功（如外部系统已确认交付），手动收敛为完成。"""
        last = self.last_phase(run_id)
        if last is not None and last.is_terminal:
            return False
        self.append(
            RunEvent(
                run_id,
                RunPhase.COMPLETED,
                kind="recovery",
                payload={"_recovered": True, "reason": "manual_converge"},
            )
        )
        return True

    # -- 协作式中断的账本侧收敛 ----------------------------------------------

    def request_cancel(self, run_id: str, reason: str = "") -> None:
        """记录一个「停止意图」标记（append-only，不改变相位）。

        与 ``control_signals.ControlChannel.request_stop`` 配对使用：control_signals 负责
        「让正在跑的循环停下来」，本方法负责「在账本上留痕」——这样即便进程在优雅退出前
        崩溃，``recover()`` 也能据此把该运行收敛为 CANCELLED 而非 FAILED（见 recover 文档）。
        标记以 ``kind="control"`` 事件承载，相位沿用当前相位，不干扰 ``last_phase`` 的终态判定。
        """
        last = self.last_phase(run_id) or RunPhase.RUNNING
        self.append(
            RunEvent(run_id, last, kind="control", payload={"signal": "stop", "reason": reason})
        )

    def cancel(self, run_id: str, reason: str = "") -> bool:
        """把运行即时收敛为 CANCELLED 终态（编排器捕获 StopRequested 后调用）。

        已是终态则不重复收敛，返回 ``False``——保证幂等，避免重复终态记录。
        """
        last = self.last_phase(run_id)
        if last is not None and last.is_terminal:
            return False
        self.append(
            RunEvent(
                run_id,
                RunPhase.CANCELLED,
                kind="recovery",
                payload={
                    "_recovered": True,
                    "from_phase": last.value if last else None,
                    "reason": reason or "stop_requested",
                },
            )
        )
        return True

    # -- 来自 UnifiedAgent 的真实执行落账（策略 B：UnifiedAgent 为唯一顶层） ------
    def record_agent_execution(
        self,
        run_id: str,
        query: str,
        tool_calls: list,
        *,
        source: str = "unified_agent",
    ) -> None:
        """把一次 UnifiedAgent 运行里的各工具调用写成独立 ledger 运行（每个技能一条）。

        为什么要拆成「每技能一条」：``LedgerFeedbackBridge`` 按事件 payload 的 ``skill``
        键把运行归到技能名下、且一次运行只归因到首个技能名——所以多技能 Agent 运行必须
        拆成多条运行，看板/自转才能按技能正确归集真实适应度。

        零副作用：只读 ``tool_calls``，不改写任何业务状态。``tool_calls`` 需是可访问
        ``.name`` / ``.error`` / ``.duration_ms`` 属性的对象（如 ``ToolCall``）。
        """
        for i, tc in enumerate(tool_calls):
            name = getattr(tc, "name", None) or f"tool_{i}"
            error = getattr(tc, "error", None)
            duration_ms = getattr(tc, "duration_ms", None) or 0.0
            rid = f"{run_id}:{name}:{i}"
            self.append(
                RunEvent(
                    rid,
                    RunPhase.RUNNING,
                    payload={"task": query, "skill": name, "source": source},
                )
            )
            self.append(RunEvent(rid, RunPhase.TOOL_CALLING, payload={"skill": name}))
            err_str = str(error) if error else ""
            if err_str.startswith(GOVERNANCE_ERROR_PREFIX):
                # 治理拦截：技能未执行，记 BLOCKED 终态（不污染成功率分母）
                self.append(
                    RunEvent(
                        rid,
                        RunPhase.BLOCKED,
                        payload={"skill": name, "error": err_str, "duration_ms": duration_ms},
                    )
                )
            elif error:
                self.append(
                    RunEvent(
                        rid,
                        RunPhase.FAILED,
                        payload={
                            "skill": name,
                            "error": err_str,
                            "duration_ms": duration_ms,
                        },
                    )
                )
            else:
                self.append(
                    RunEvent(
                        rid,
                        RunPhase.COMPLETED,
                        payload={"skill": name, "duration_ms": duration_ms},
                    )
                )

    def _has_cancel_request(self, run_id: str) -> bool:
        """该运行是否留有停止意图标记（供 recover 判定收敛终态）。"""
        for ev in self.events(run_id):
            if ev.kind == "control" and ev.payload.get("signal") == "stop":
                return True
        return False


__all__ = ["RunPhase", "RunEvent", "RunLedger"]
