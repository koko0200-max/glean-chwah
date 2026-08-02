"""Handoff — 交还控制权协议（Human-in-the-Loop 的表达层）。

为什么需要它
------------
``risk_policy`` 已经能判定「这一步要不要人来拍板」（ASK / REVIEW），但判定完就没有下文
了——**后端知道要问人，却没有一个结构化的方式把问题递到人面前、再把人的回答收回来**。
四篇文章把这一步称作「打转向灯」：Agent 不仅要会踩刹车（``control_signals``），还要在
需要时**明确地把方向盘交回给人**，并说清楚「我要做什么、风险在哪、你有哪些选项」。

本模块就是这条「交还 → 等待 → 恢复」链路的协议层，把 ``RiskDecision`` 翻译成一个人类
可读、可回应的 ``HandoffRequest``，并管理它的挂起 / 解决 / 超时。

设计取舍
--------
* **协议与 UI 解耦** —— 本模块只定义「请求 / 响应」数据结构与一个内存 broker，不假设
  任何前端。CLI、Web、IM 机器人都能在其上实现自己的呈现。
* **与既有 approval_fn 无缝对接** —— ``broker.as_approval_fn()`` 直接返回
  ``GuardedSandbox`` / ``Orchestrator`` 需要的 ``ApprovalFn``：风险命中 ASK/REVIEW 时自动
  建一个 handoff 请求并阻塞等待人答复，超时按「保守拒绝」降级（软禁用 > 硬放行）。
* **不阻塞事件循环** —— 提供同步 ``wait`` 与异步 ``await_response`` 两版。

用法::

    broker = HandoffBroker(default_timeout=60)
    sbx = GuardedSandbox.default(approval_fn=broker.as_approval_fn())
    # 另一端（UI）：
    for req in broker.pending():
        ans = ask_human(req)                       # 展示 req.summary / req.options
        broker.resolve(req.id, approved=ans.ok, choice=ans.choice, responder="刘老师")
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from .risk_policy import RiskDecision, RiskLevel


class HandoffKind(StrEnum):
    """交还类型。"""

    APPROVAL = "approval"  # 请人批准/拒绝一个动作（对应 ASK/REVIEW）
    CLARIFICATION = "clarification"  # 请人澄清缺失信息（对应「感知/意图」补问）
    CONFIRMATION = "confirmation"  # 请人确认一次不可逆结果前的最后一道关
    CHOICE = "choice"  # 请人在多个选项中选一个


class HandoffStatus(StrEnum):
    PENDING = "pending"
    RESOLVED = "resolved"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


@dataclass
class HandoffRequest:
    """一次「把控制权交还给人」的结构化请求。"""

    id: str
    kind: HandoffKind
    summary: str  # 一句话说清「我要做什么」
    detail: str = ""  # 展开：为什么要问、风险点
    level: RiskLevel = RiskLevel.ASK
    options: list[str] = field(default_factory=list)  # CHOICE/APPROVAL 的候选
    context: dict[str, Any] = field(default_factory=dict)
    run_id: str | None = None
    created_ts: float = field(default_factory=time.time)

    def as_prompt(self) -> str:
        """渲染成给人看的一段提示（CLI / IM 可直接打印）。"""
        head = f"[需要你确认 · {self.level.label}] {self.summary}"
        body = f"\n说明：{self.detail}" if self.detail else ""
        opts = ("\n选项：" + " | ".join(self.options)) if self.options else ""
        return head + body + opts


@dataclass
class HandoffResponse:
    """人对某个 ``HandoffRequest`` 的回应。"""

    request_id: str
    approved: bool | None = None
    choice: str | None = None
    note: str = ""
    responder: str = ""
    ts: float = field(default_factory=time.time)


@dataclass
class _Pending:
    request: HandoffRequest
    event: threading.Event
    response: HandoffResponse | None = None
    status: HandoffStatus = HandoffStatus.PENDING


def from_risk_decision(
    decision: RiskDecision,
    *,
    run_id: str | None = None,
    action_desc: str | None = None,
) -> HandoffRequest:
    """把风险引擎的 ASK/REVIEW 判定翻译成一个交还请求（核心桥接点）。"""
    summary = action_desc or f"即将执行：{decision.target[:80]}"
    kind = HandoffKind.APPROVAL
    return HandoffRequest(
        id=uuid.uuid4().hex[:12],
        kind=kind,
        summary=summary,
        detail=decision.explain(),
        level=decision.level,
        options=["批准", "拒绝"],
        context={"matched_rules": decision.matched_rules, "target": decision.target},
        run_id=run_id,
    )


class HandoffBroker:
    """内存版交还请求中枢：登记挂起、等待答复、按超时保守降级。

    线程安全。跨进程 / 持久化可另做实现，接口保持一致。
    """

    def __init__(self, default_timeout: float | None = None, auto_approve: bool = False) -> None:
        self.default_timeout = default_timeout
        # auto_approve 仅用于测试 / 全自动场景；生产默认 False（无人应答 = 拒绝）
        self.auto_approve = auto_approve
        self._pending: dict[str, _Pending] = {}
        self._history: list[HandoffResponse] = []
        self._lock = threading.Lock()
        self._listeners: list[Callable[[HandoffRequest], Any]] = []

    # -- 订阅（UI 可注册，收到新请求即时呈现） ------------------------------

    def on_request(self, cb: Callable[[HandoffRequest], Any]) -> None:
        self._listeners.append(cb)

    # -- 登记 / 查询 --------------------------------------------------------

    def submit(self, request: HandoffRequest) -> HandoffRequest:
        with self._lock:
            self._pending[request.id] = _Pending(request=request, event=threading.Event())
        for cb in self._listeners:
            try:
                cb(request)
            except Exception as _exc:
                pass
        return request

    def pending(self) -> list[HandoffRequest]:
        with self._lock:
            return [p.request for p in self._pending.values() if p.status == HandoffStatus.PENDING]

    def get(self, request_id: str) -> HandoffRequest | None:
        with self._lock:
            p = self._pending.get(request_id)
            return p.request if p else None

    # -- 解决 ---------------------------------------------------------------

    def resolve(
        self,
        request_id: str,
        approved: bool | None = None,
        choice: str | None = None,
        note: str = "",
        responder: str = "",
    ) -> bool:
        """人给出答复。唤醒正在等待该请求的 ``wait`` / ``await_response``。"""
        with self._lock:
            p = self._pending.get(request_id)
            if p is None or p.status != HandoffStatus.PENDING:
                return False
            p.response = HandoffResponse(
                request_id=request_id,
                approved=approved,
                choice=choice,
                note=note,
                responder=responder,
            )
            p.status = HandoffStatus.RESOLVED
            self._history.append(p.response)
            p.event.set()
            return True

    def cancel(self, request_id: str) -> bool:
        with self._lock:
            p = self._pending.get(request_id)
            if p is None or p.status != HandoffStatus.PENDING:
                return False
            p.status = HandoffStatus.CANCELLED
            p.event.set()
            return True

    # -- 等待答复 -----------------------------------------------------------

    def wait(self, request_id: str, timeout: float | None = None) -> HandoffResponse:
        """同步阻塞等待答复。超时 / 取消按保守拒绝返回（approved=False）。"""
        with self._lock:
            p = self._pending.get(request_id)
        if p is None:
            return HandoffResponse(request_id, approved=False, note="unknown_request")
        to = timeout if timeout is not None else self.default_timeout
        got = p.event.wait(to)
        if not got:
            with self._lock:
                if p.status == HandoffStatus.PENDING:
                    p.status = HandoffStatus.TIMEOUT
            if self.auto_approve:
                return HandoffResponse(request_id, approved=True, note="auto_approve_on_timeout")
            return HandoffResponse(request_id, approved=False, note="timeout")
        return p.response or HandoffResponse(request_id, approved=False, note="cancelled")

    async def await_response(
        self, request_id: str, timeout: float | None = None
    ) -> HandoffResponse:
        """异步等待答复（不阻塞事件循环）。语义同 ``wait``。"""
        import asyncio

        with self._lock:
            p = self._pending.get(request_id)
        if p is None:
            return HandoffResponse(request_id, approved=False, note="unknown_request")
        to = timeout if timeout is not None else self.default_timeout
        deadline = None if to is None else (time.time() + to)
        while not p.event.is_set():
            if deadline is not None and time.time() >= deadline:
                with self._lock:
                    if p.status == HandoffStatus.PENDING:
                        p.status = HandoffStatus.TIMEOUT
                if self.auto_approve:
                    return HandoffResponse(
                        request_id, approved=True, note="auto_approve_on_timeout"
                    )
                return HandoffResponse(request_id, approved=False, note="timeout")
            await asyncio.sleep(0.02)
        return p.response or HandoffResponse(request_id, approved=False, note="cancelled")

    # -- 对接 GuardedSandbox / Orchestrator 的 approval_fn -------------------

    def as_approval_fn(self, *, run_id: str | None = None, timeout: float | None = None):
        """返回一个异步 ``ApprovalFn``：风险命中即建交还请求并等待人答复。"""

        async def _approve(decision: RiskDecision) -> bool:
            req = from_risk_decision(decision, run_id=run_id)
            self.submit(req)
            resp = await self.await_response(req.id, timeout=timeout)
            return bool(resp.approved)

        return _approve

    def history(self) -> list[HandoffResponse]:
        with self._lock:
            return list(self._history)


__all__ = [
    "HandoffKind",
    "HandoffStatus",
    "HandoffRequest",
    "HandoffResponse",
    "HandoffBroker",
    "from_risk_decision",
]
