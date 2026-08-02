"""GovernedExecutor — 治理中间件（策略 B：Orchestrator 下沉为治理中间件）。

把 risk policy / approval 交还 / control 协作式中断 三层治理壳从 ``Orchestrator.run()``
抽出来，成为可复用组件。两种执行器（``UnifiedAgent`` 的 executor_chain /
``Orchestrator`` 的 CapabilityRegistry）都能复用同一套治理能力，从而消除「双执行器分叉」
里重复的治理逻辑——这正是策略 B「UnifiedAgent 唯一顶层、Orchestrator 下沉」的核心落地。

设计要点
--------
* **适配式（最小侵入）**：底层执行通过 ``exec_fn`` 闭包注入，GovernedExecutor 不关心执行器
  是谁——它只在执行前后加壳。``UnifiedAgent`` 传 ``executor_chain.execute``，
  ``Orchestrator`` 传 ``registry.execute_capability``。
* **治理拦截 ≠ 技能失败**：policy 拒绝 / approval 驳回 / 被叫停，技能根本没执行。拦截时返回
  带 ``governance:`` 前缀 error 的 ToolCall，下游 ``RunLedger`` 据此记 ``RunPhase.BLOCKED``、
  ``LedgerFeedbackBridge`` 排除出成功率分母——与 CANCELLED 同源，避免污染 GEP 进化方向。
* **协作式中断降级**：在 ``UnifiedAgent`` 上下文默认不抛 ``StopRequested``（会破坏其运行循环），
  而是返回 ``governance:stopped:`` 拦截态；``Orchestrator`` 可设 ``raise_on_stop=True`` 恢复
  抛异常语义（保持原有中断行为）。
* **best-effort**：policy/approval/control 任一环节异常，安全降级——policy 评估异常视为放行，
  approval 异常视为拒绝（软禁用 > 硬放行），绝不反噬业务。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from ..engine.control_signals import ControlChannel, StopRequested
from ..engine.risk_policy import RiskDecision, RiskLevel, RiskPolicy
from ..sandbox.run_ledger import GOVERNANCE_ERROR_PREFIX
from ..types import ToolCall

logger = logging.getLogger(__name__)

# A1 验证门控失败前缀
GOV_VERIFICATION_FAILED = "verification_failed"

# 治理拦截的细分类型（error 前缀后的第一段）
GOV_POLICY_DENIED = "policy_denied"
GOV_APPROVAL_DENIED = "approval_denied"
GOV_STOPPED = "stopped"


class GovernedExecutor:
    """在底层执行前后加 risk policy / approval / control 三层治理壳。"""

    def __init__(
        self,
        policy: RiskPolicy | None = None,
        approval_fn: Callable[[RiskDecision], Any] | None = None,
        control: ControlChannel | None = None,
        raise_on_stop: bool = False,
    ) -> None:
        self.policy = policy
        self.approval_fn = approval_fn
        self.control = control
        # Orchestrator 沿用原有「抛 StopRequested」语义；UnifiedAgent 用降级拦截态
        self.raise_on_stop = raise_on_stop

    async def execute(
        self,
        name: str,
        exec_fn: Callable[[], Awaitable[ToolCall]],
        run_id: str | None = None,
        expectation: Any = None,
        verifier: Any = None,
    ) -> ToolCall:
        """对一次「名为 name 的能力执行」施加治理，返回（可能带治理拦截 error 的）ToolCall。

        ``exec_fn`` 是底层执行闭包（无参、返回 ToolCall）。任何治理拦截都通过返回的
        ``ToolCall.error`` 带 ``governance:`` 前缀表达，绝不抛异常（除非 ``raise_on_stop``）。

        A1 验证门控：若提供 ``expectation`` 和 ``verifier``，执行后验证结果，
        验证失败返回带 ``verification_failed:`` 前缀的 ToolCall，触发 A2 replan。
        """
        # ① 协作式中断：执行前可被叫停
        if self.control is not None and await self._blocked_by_control(run_id):
            return self._blocked(name, GOV_STOPPED, "control channel stopped before execution")

        # ② 风险审批：DENY 硬拒；ASK/REVIEW 交还给人拍板
        if self.policy is not None:
            try:
                decision = self.policy.evaluate(f"execute:{name}")
            except Exception as _exc:
                decision = None  # 评估异常 → 安全放行
            if decision is not None:
                if decision.level == RiskLevel.DENY:
                    return self._blocked(name, GOV_POLICY_DENIED, decision.explain())
                if decision.requires_approval and self.approval_fn is not None:
                    approved = await self._approve(decision)
                    if not approved:
                        return self._blocked(name, GOV_APPROVAL_DENIED, decision.explain())

        # ③ 执行前最后一次中断检查
        if self.control is not None and await self._blocked_by_control(run_id):
            return self._blocked(name, GOV_STOPPED, "control channel stopped at execution")

        # ④ 底层执行（其内部的 StopRequested 也统一降级为拦截态）
        try:
            tool_call = await exec_fn()
        except StopRequested as stop:
            if self.raise_on_stop:
                raise
            return self._blocked(name, GOV_STOPPED, stop.reason or "stopped")

        # ⑤ A1 验证门控：执行后验证 expectation
        if expectation is not None and verifier is not None and tool_call.error is None:
            try:
                vr = await verifier.verify(tool_call, expectation)
                if not vr.passed:
                    return self._verification_failed(name, vr.reason)
            except Exception as ve:
                logger.warning("Verification error (non-blocking): %s", ve)

        return tool_call

    async def _blocked_by_control(self, run_id: str | None) -> bool:
        """返回 True 表示应被叫停。``raise_on_stop=True`` 时重抛 StopRequested（交还调用方语义）。"""
        try:
            await self.control.acheckpoint(run_id or "")
            return False
        except StopRequested:
            if self.raise_on_stop:
                raise
            return True

    async def _approve(self, decision: RiskDecision) -> bool:
        """ASK/REVIEW 二次确认；无回调/异常时安全降级为拒绝（软禁用 > 硬放行）。"""
        if self.approval_fn is None:
            return False
        try:
            out = self.approval_fn(decision)
            if asyncio.iscoroutine(out):
                out = await out
            return bool(out)
        except Exception as _exc:
            return False

    @staticmethod
    def _blocked(name: str, kind: str, reason: str = "") -> ToolCall:
        """构造带 ``governance:`` 前缀 error 的拦截态 ToolCall。"""
        return ToolCall(
            id="",
            name=name,
            arguments={},
            error=f"{GOVERNANCE_ERROR_PREFIX}{kind}:" + (reason or ""),
        )

    @staticmethod
    def _verification_failed(name: str, reason: str = "") -> ToolCall:
        """构造带 ``verification_failed:`` 前缀 error 的验证失败 ToolCall（A1）。"""
        return ToolCall(
            id="",
            name=name,
            arguments={},
            error=f"{GOVERNANCE_ERROR_PREFIX}{GOV_VERIFICATION_FAILED}:" + (reason or ""),
        )


__all__ = [
    "GovernedExecutor",
    "GOVERNANCE_ERROR_PREFIX",
    "GOV_POLICY_DENIED",
    "GOV_APPROVAL_DENIED",
    "GOV_STOPPED",
    "GOV_VERIFICATION_FAILED",
]
