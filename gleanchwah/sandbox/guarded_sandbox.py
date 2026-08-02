"""GuardedSandbox — 给 StatefulSandbox 套上「刹车与韧性」。

本模块**不修改**既有的 ``session.py``，而是以组合（wrapper）方式在它外面套一层治理：

1. **默认只读（read-only by default）** —— 这是从 OpenCursor / Maka 提炼的共识：
   自主 Agent 在没有人确认时**默认不执行任何代码**，用「模式」而非提示词保证无副作用。
   需要时显式 ``mode=SandboxMode.EXECUTE`` 才进入执行态。
2. **四档风险审批** —— 每次执行前过一遍 ``RiskPolicy``；DENY 硬拒，ASK/REVIEW 走
   ``approval_fn`` 二次确认，无确认回调时安全降级为拒绝（软禁用 > 硬放行）。
3. **部分失败隔离** —— 单次执行异常被收敛为失败的 ``ExecResult`` 返回，绝不向上抛，
   避免一个坏任务把整个 Agent 跑挂（对应 XpertAI 的「子任务级失败隔离」）。
4. **运行账本** —— 每次执行写入 ``RunLedger``，崩溃重启后由 ``ledger.recover()``
   把卡死的运行收敛为终态（不重放）。

用法::

    sbx = GuardedSandbox.default()            # 默认只读 + 默认风险策略
    async with sbx.execution():               # 进入执行态的上下文
        r = await sbx.run("print(1+1)")

    # 或显式构造执行态沙箱
    sbx = GuardedSandbox(policy, mode=SandboxMode.EXECUTE, ledger=RunLedger("runs.jsonl"))
    r = await sbx.run("df.to_csv('out.csv')")
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from enum import StrEnum
from typing import Any

from ..engine.risk_policy import RiskDecision, RiskLevel, RiskPolicy
from .run_ledger import RunLedger, RunPhase
from .session import ASTGate, ExecResult, StatefulSandbox


class SandboxMode(StrEnum):
    """沙箱运行模式。"""

    READONLY = "readonly"  # 默认：不执行任何代码，仅做静态检查
    EXECUTE = "execute"  # 执行态：经风险审批后运行代码


# 审批回调：返回 True 表示放行；可为同步或异步。
ApprovalFn = Callable[[RiskDecision], Any]


class GuardedSandbox:
    """StatefulSandbox 的治理封装（组合，不改动原类）。"""

    def __init__(
        self,
        policy: RiskPolicy | None = None,
        mode: SandboxMode = SandboxMode.READONLY,
        sandbox: StatefulSandbox | None = None,
        ledger: RunLedger | None = None,
        approval_fn: ApprovalFn | None = None,
        partial_failure: bool = True,
        gate: ASTGate | None = None,
        **sandbox_kwargs: Any,
    ) -> None:
        self.policy = policy if policy is not None else RiskPolicy.default()
        self.mode = mode
        self.ledger = ledger
        self.approval_fn = approval_fn
        self.partial_failure = partial_failure
        self._sandbox = (
            sandbox if sandbox is not None else StatefulSandbox(gate=gate, **sandbox_kwargs)
        )

    # -- 工厂 ---------------------------------------------------------------

    @classmethod
    def default(cls, **kwargs: Any) -> GuardedSandbox:
        """开箱即用的安全默认：只读 + 默认风险策略 + 运行账本。"""
        return cls(policy=RiskPolicy.default(), mode=SandboxMode.READONLY, **kwargs)

    # -- 模式切换 -----------------------------------------------------------

    def enable_execution(self) -> None:
        self.mode = SandboxMode.EXECUTE

    def execution(self) -> _ExecContext:
        """进入执行态的上下文管理器（with 块内允许运行代码）。"""
        return _ExecContext(self)

    # -- 生命周期（委托） ---------------------------------------------------

    async def __aenter__(self) -> GuardedSandbox:
        self._sandbox.start()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self._sandbox.close()

    def close(self) -> None:
        self._sandbox.close()

    # -- 风险审批 -----------------------------------------------------------

    async def _approve(self, decision: RiskDecision) -> bool:
        """ASK/REVIEW 等级的二次确认。无回调时安全降级为拒绝（软禁用）。"""
        if self.approval_fn is None:
            return False
        out = self.approval_fn(decision)
        if asyncio.iscoroutine(out):
            out = await out
        return bool(out)

    # -- 执行 ---------------------------------------------------------------

    async def run(self, code: str, capture_artifacts: bool = True) -> ExecResult:
        """带治理的执行。语义见模块 docstring。"""
        # 1) 只读模式：物理上不执行任何代码
        if self.mode == SandboxMode.READONLY:
            return ExecResult(
                success=False,
                blocked_reasons=[
                    "沙箱处于只读模式（READONLY），不执行任何代码；用 execution() 进入执行态"
                ],
            )

        # 2) 风险审批
        decision = self.policy.evaluate(code)
        if decision.level == RiskLevel.DENY:
            return ExecResult(success=False, blocked_reasons=decision.reasons)
        if decision.requires_approval:
            approved = await self._approve(decision)
            if not approved:
                return ExecResult(
                    success=False,
                    blocked_reasons=[f"需人工确认但被拒绝/无确认回调: {decision.explain()}"],
                )

        # 3) 经账本包装执行（部分失败隔离）
        run_id = None
        try:
            if self.ledger is not None:
                with self.ledger.session(meta={"op": "run", "mode": self.mode.value}) as run:
                    run_id = run.run_id
                    run.record(RunPhase.TOOL_CALLING, code_len=len(code))
                    result = await self._safe_exec(code, capture_artifacts)
                    if result.success:
                        run.complete()
                    else:
                        run.fail(error=result.error_summary)
                return result
            return await self._safe_exec(code, capture_artifacts)
        except Exception as exc:  # pragma: no cover - 防御性兜底
            if self.ledger is not None and run_id is not None:
                self.ledger.append(_recovery_event(run_id, str(exc)))
            return ExecResult(success=False, stderr=f"沙箱治理层异常: {exc}")

    async def _safe_exec(self, code: str, capture_artifacts: bool) -> ExecResult:
        try:
            return await self._sandbox.run(code, capture_artifacts=capture_artifacts)
        except Exception as exc:  # 部分失败隔离：绝不向上抛
            if self.partial_failure:
                return ExecResult(success=False, stderr=f"执行异常被隔离: {exc}")
            raise

    # -- 便捷透传 -----------------------------------------------------------

    async def list_vars(self) -> list[str]:
        return await self._sandbox.list_vars()

    async def reset(self) -> None:
        await self._sandbox.reset()


class _ExecContext:
    """``with sbx.execution():`` 临时进入执行态。"""

    def __init__(self, guarded: GuardedSandbox) -> None:
        self._g = guarded
        self._prev = guarded.mode

    def __enter__(self) -> GuardedSandbox:
        self._g.mode = SandboxMode.EXECUTE
        return self._g

    def __exit__(self, *exc: Any) -> None:
        self._g.mode = self._prev  # 退出即回退到只读，符合「默认只读」


def _recovery_event(run_id: str, error: str) -> Any:
    from .run_ledger import RunEvent

    return RunEvent(
        run_id,
        RunPhase.FAILED,
        kind="recovery",
        payload={"_recovered": True, "reason": "guard_exception", "error": error},
    )


__all__ = ["SandboxMode", "GuardedSandbox", "ApprovalFn"]
