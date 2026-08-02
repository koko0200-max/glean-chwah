"""verification_react — 验证感知 ReAct Agent Harness.

融合 ABot-AgentOS「Agent Harness — Verification-aware ReAct」核心能力：
在 ReAct (推理-执行) 闭环中嵌入多阶段验证，避免幻觉与失败蔓延。

三阶段验证 (摘自论文):
    1. 中途检查: 技能执行过程中定期采样环境证据
    2. 结束检查: 每个技能/Skill Runner 结束时验证产出
    3. 收尾检查: 整轮任务结束时核对最终目标完成度

核心组件:
    - VerificationPhase: StrEnum, 三种验证时机
    - VerificationVerdict: StrEnum, pass / fail / retry / abort
    - ReActStep: dataclass, 单步推理-行动-观察-验证记录
    - VerificationResult: dataclass, 单次验证产出
    - Verifier: 抽象基类, 用户实现 verify() 方法
    - SkillRunner: 抽象基类, 用户实现 run() 方法
    - VerificationReAct: Agent Harness 主类, 串联 plan→act→verify 闭环

设计要点:
    - 无 LLM 依赖, 可注入任何 LLM 的 planner (call_llm: Callable)
    - 失败时可重试, 重试上限可配置
    - 全部步骤可追溯, 支持审计
    - 验证可作为 Skill 接入, 也可独立使用

Usage::

    async def my_planner(messages, tools):
        return {"thought": "...", "action": "search", "args": {"q": "..."}}

    async def my_skill(action, args, context):
        return {"ok": True, "result": "...", "evidence": {...}}

    async def my_verify(action, result, context):
        return VerificationResult(passed=True, reason="ok", evidence={})

    agent = VerificationReAct(
        call_llm=my_planner,
        skill_runner=my_skill,
        verifier=my_verify,
        max_steps=20,
    )
    final = await agent.run("查找 GleanChwah 仓库地址")
    print(final.status, final.steps)
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)


class VerificationPhase(StrEnum):
    MID_SKILL = "mid_skill"
    END_SKILL = "end_skill"
    END_TASK = "end_task"


class VerificationVerdict(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    RETRY = "retry"
    ABORT = "abort"


@dataclass
class VerificationResult:
    """单次验证产出."""
    passed: bool
    reason: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    suggestions: list[str] = field(default_factory=list)
    verdict: VerificationVerdict = VerificationVerdict.PASS

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "reason": self.reason,
            "evidence": self.evidence,
            "confidence": self.confidence,
            "suggestions": self.suggestions,
            "verdict": self.verdict.value,
        }


@dataclass
class ReActStep:
    """单步推理-行动-观察-验证记录."""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    thought: str = ""
    action: str = ""
    action_args: dict[str, Any] = field(default_factory=dict)
    observation: Any = None
    observation_ok: bool = True
    verification: VerificationResult | None = None
    phase: VerificationPhase = VerificationPhase.END_SKILL
    timestamp: float = field(default_factory=time.time)
    duration_ms: float = 0.0
    retry_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "thought": self.thought,
            "action": self.action,
            "action_args": self.action_args,
            "observation": self.observation,
            "observation_ok": self.observation_ok,
            "verification": self.verification.to_dict() if self.verification else None,
            "phase": self.phase.value,
            "timestamp": self.timestamp,
            "duration_ms": self.duration_ms,
            "retry_count": self.retry_count,
        }


@dataclass
class VerificationReActResult:
    """整轮任务最终结果."""
    status: VerificationVerdict
    steps: list[ReActStep] = field(default_factory=list)
    final_answer: str = ""
    total_retries: int = 0
    started_at: float = field(default_factory=time.time)
    finished_at: float = 0.0

    @property
    def duration_seconds(self) -> float:
        if self.finished_at == 0.0:
            return 0.0
        return self.finished_at - self.started_at

    @property
    def passed(self) -> bool:
        return self.status == VerificationVerdict.PASS

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "final_answer": self.final_answer,
            "total_retries": self.total_retries,
            "duration_seconds": self.duration_seconds,
            "step_count": len(self.steps),
            "steps": [s.to_dict() for s in self.steps],
        }


class Verifier(ABC):
    """验证器抽象基类."""
    phase: VerificationPhase = VerificationPhase.END_SKILL

    @abstractmethod
    async def verify(
        self,
        step: ReActStep,
        context: dict[str, Any],
    ) -> VerificationResult: ...


class SkillRunner(ABC):
    """技能执行器抽象基类."""
    name: str = "default"

    @abstractmethod
    async def run(
        self,
        action: str,
        action_args: dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]: ...


@dataclass
class LLMAction:
    """LLM 单次规划输出."""
    thought: str = ""
    action: str = "finish"
    action_args: dict[str, Any] = field(default_factory=dict)
    final_answer: str = ""
    is_final: bool = False


PlanFn = Callable[[list[dict[str, Any]], dict[str, Any]], Awaitable[LLMAction]]
VerifyFn = Callable[[ReActStep, dict[str, Any]], Awaitable[VerificationResult]]
SkillFn = Callable[[str, dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]


class VerificationReAct:
    """验证感知 ReAct Agent Harness.

    主循环 (per step):
        1. call_llm(messages, context) → LLMAction
        2. 如果 is_final: 触发 END_TASK 验证, 收尾
        3. skill_runner(action, args, context) → observation
        4. verifier(step, context) → VerificationResult
        5. 根据 verdict 决定: continue / retry / abort

    中途验证:
        每 step 中可调用 verify_mid_skill(), 触发 MID_SKILL 验证。
    """

    def __init__(
        self,
        call_llm: PlanFn,
        skill_runner: SkillFn,
        verifier: VerifyFn,
        max_steps: int = 30,
        max_retries_per_step: int = 2,
        enable_mid_skill_verify: bool = False,
        mid_skill_interval: int = 3,
    ) -> None:
        if not callable(call_llm):
            raise TypeError("call_llm must be async callable")
        if not callable(skill_runner):
            raise TypeError("skill_runner must be async callable")
        if not callable(verifier):
            raise TypeError("verifier must be async callable")
        if max_steps < 1:
            raise ValueError("max_steps must be >= 1")
        if max_retries_per_step < 0:
            raise ValueError("max_retries_per_step must be >= 0")

        self._call_llm = call_llm
        self._skill_runner = skill_runner
        self._verifier = verifier
        self._max_steps = max_steps
        self._max_retries = max_retries_per_step
        self._enable_mid = enable_mid_skill_verify
        self._mid_interval = max(1, mid_skill_interval)
        self._final_result = VerificationReActResult(status=VerificationVerdict.PASS)

    @property
    def steps(self) -> list[ReActStep]:
        return list(self._final_result.steps)

    async def run(self, goal: str, initial_context: dict[str, Any] | None = None) -> VerificationReActResult:
        """执行完整 ReAct 闭环, 返回最终结果."""
        result = VerificationReActResult(status=VerificationVerdict.PASS)
        context: dict[str, Any] = dict(initial_context or {})
        context["goal"] = goal
        messages: list[dict[str, Any]] = [{"role": "user", "content": goal}]

        for step_idx in range(self._max_steps):
            try:
                llm_action = await self._call_llm(messages, context)
            except Exception as exc:
                logger.exception("planner failed at step %s", step_idx)
                result.status = VerificationVerdict.ABORT
                result.final_answer = f"planner_error: {exc}"
                result.finished_at = time.time()
                self._final_result = result
                return result

            step = ReActStep(
                thought=llm_action.thought,
                action=llm_action.action,
                action_args=dict(llm_action.action_args),
            )
            t0 = time.time()

            if llm_action.is_final or llm_action.action == "finish":
                step.observation = {"final_answer": llm_action.final_answer}
                step.observation_ok = True
                step.phase = VerificationPhase.END_TASK
                step.duration_ms = (time.time() - t0) * 1000.0

                verify_result = await self._verifier(step, context)
                step.verification = verify_result
                result.steps.append(step)
                messages.append({"role": "assistant", "content": llm_action.thought})
                messages.append({"role": "tool", "content": llm_action.final_answer})

                if verify_result.passed:
                    result.status = VerificationVerdict.PASS
                    result.final_answer = llm_action.final_answer
                elif verify_result.confidence > 0.5:
                    result.status = VerificationVerdict.PASS
                    result.final_answer = llm_action.final_answer + (
                        f"\n[verify_warn: {verify_result.reason}]" if verify_result.reason else ""
                    )
                else:
                    result.status = VerificationVerdict.FAIL
                    result.final_answer = f"final_failed: {verify_result.reason}"

                result.finished_at = time.time()
                self._final_result = result
                return result

            step.phase = VerificationPhase.MID_SKILL if (
                self._enable_mid and step_idx > 0 and step_idx % self._mid_interval == 0
            ) else VerificationPhase.END_SKILL

            observation, step.observation_ok = await self._execute_with_retry(
                llm_action, context, step
            )
            step.observation = observation
            step.duration_ms = (time.time() - t0) * 1000.0

            try:
                verify_result = await self._verifier(step, context)
            except Exception as exc:
                logger.exception("verifier failed at step %s", step_idx)
                verify_result = VerificationResult(
                    passed=False, reason=f"verifier_error: {exc}", confidence=0.0
                )
            step.verification = verify_result
            result.steps.append(step)
            result.total_retries += step.retry_count

            messages.append({"role": "assistant", "content": llm_action.thought})
            messages.append({
                "role": "tool",
                "content": str(observation)[:2000],
            })

            if verify_result.passed:
                continue

            if verify_result.verdict == VerificationVerdict.RETRY:
                result.total_retries += 1
                continue
            if verify_result.verdict == VerificationVerdict.ABORT:
                result.status = VerificationVerdict.ABORT
                result.final_answer = f"aborted: {verify_result.reason}"
                result.finished_at = time.time()
                self._final_result = result
                return result

            result.status = VerificationVerdict.FAIL
            result.final_answer = f"step_failed: {verify_result.reason}"
            result.finished_at = time.time()
            self._final_result = result
            return result

        result.status = VerificationVerdict.FAIL
        result.final_answer = f"max_steps_reached: {self._max_steps}"
        result.finished_at = time.time()
        self._final_result = result
        return result

    async def _execute_with_retry(
        self,
        llm_action: LLMAction,
        context: dict[str, Any],
        step: ReActStep,
    ) -> tuple[Any, bool]:
        """带重试地执行技能, 同时累积 retry_count."""
        last_exc: Exception | None = None
        observation: Any = None
        ok = False
        for attempt in range(self._max_retries + 1):
            try:
                observation = await self._skill_runner(
                    llm_action.action, llm_action.action_args, context
                )
                if isinstance(observation, dict):
                    ok = bool(observation.get("ok", True))
                    if observation.get("error"):
                        ok = False
                else:
                    ok = True
                if ok or attempt >= self._max_retries:
                    step.retry_count = attempt
                    return observation, ok
            except Exception as exc:
                last_exc = exc
                logger.warning("skill_runner attempt %s failed: %s", attempt, exc)
                await asyncio.sleep(0.05 * (attempt + 1))
        step.retry_count = self._max_retries
        if last_exc:
            return {"error": str(last_exc), "ok": False}, False
        return observation if observation is not None else {"error": "max_retries", "ok": False}, False


def simple_planner_from_actions(
    actions: list[LLMAction],
) -> PlanFn:
    """用预定义动作序列构造一个最小 planner, 用于测试/回放."""
    state = {"i": 0}

    async def _plan(messages: list[dict[str, Any]], context: dict[str, Any]) -> LLMAction:
        i = state["i"]
        if i >= len(actions):
            return LLMAction(
                thought="done",
                action="finish",
                final_answer="replay_finished",
                is_final=True,
            )
        state["i"] = i + 1
        return actions[i]

    return _plan


__all__ = [
    "VerificationPhase",
    "VerificationVerdict",
    "VerificationResult",
    "ReActStep",
    "VerificationReActResult",
    "Verifier",
    "SkillRunner",
    "LLMAction",
    "PlanFn",
    "VerifyFn",
    "SkillFn",
    "VerificationReAct",
    "simple_planner_from_actions",
]