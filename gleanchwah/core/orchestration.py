"""Orchestration — 多 Agent 编排核心（Agent as Tool）。

为什么需要它
------------
GleanChwah 的 ``planner/speculative.py`` 与 ``plan_gate.py`` 若继续用硬编码的
``switch(intent)`` / 正则解析来分发任务，就会重蹈文章 9（AgentScope 迁移复盘）里
``RouterAgent`` 的覆辙——不可靠、不可测、不可扩展。本文档据此把分发升维为
**「能力声明 + LLM 自主选择」**（文章 9 的 Agent as Tool + SubagentDeclaration）：

* **能力注册表（CapabilityRegistry）** —— 所有能力（函数、子 Agent、技能）注册进来，
  对外只暴露 ``search_capabilities`` / ``execute_capability`` 两个工具（文章 8 的二元门面），
  planner 面对的是可检索索引而非几十个膨胀的 tool schema。
* **声明式子 Agent（AgentDeclaration）** —— 子 Agent 以「名字 + 角色 + 模型画像 +
  工具白名单 + system_prompt」声明，运行时由 LLM 动态选型调用（``agent_spawn``）。
* **结构化事件流（EventStream）** —— 执行过程标准化为
  ``THINKING → TOOL_CALLING → TOOL_CALL_RESULT → FINAL_ANSWER``，
  ``feedback_guard`` 与 GEP 的 ``execution_fitness`` 可直接消费做适应度计算，无需埋点。

设计边界（呼应文章 13「框架不该变平台」）：本模块只做**编排内核**，不做企业级身份/计费/
多租户。模型路由、持久化、UI 由上层按需挂载。

用法::

    reg = CapabilityRegistry()
    reg.declare_agent(AgentDeclaration(
        name="sql_architect", role="数据库架构师",
        model_profile="strong", tools_whitelist=["sql_gen", "self_healing_sql"],
        system_prompt="你是一位资深数据库架构师……"))
    orch = Orchestrator(reg, llm_fn=my_llm)
    result = await orch.run("为订单表设计 RBAC 权限模型")
"""

from __future__ import annotations

import asyncio
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from ..engine.control_signals import ControlChannel, StopRequested
from ..engine.evaluator import optimize
from ..engine.risk_policy import RiskDecision, RiskPolicy
from ..sandbox.run_ledger import DEFAULT_LEDGER_PATH, RunEvent, RunLedger, RunPhase
from ..types import ToolCall
from .governed_executor import (
    GOV_STOPPED,
    GOVERNANCE_ERROR_PREFIX,
    GovernedExecutor,
)

# ── 文本分词（CJK 按字切分，避免「回显任务」整段不匹配「回显/任务」子串） ──────────

_CJK_RE = re.compile(r"[一-龥]")


def _tokenize(text: str) -> set[str]:
    """统一分词：ASCII/数字/下划线按词、CJK 按单字（CJK 无词边界）。

    用于能力检索/路由的关键词重叠打分——CJK 整段作为一个 token 会导致
    查询与描述永不相交，故 CJK 必须拆到字级。
    """
    text = (text or "").lower()
    out: set[str] = set(re.findall(r"[a-z0-9_]+", text))
    out.update(_CJK_RE.findall(text))
    return out


# ── 结构化事件流 ──────────────────────────────────────────────────────────────


class EventType(StrEnum):
    THINKING = "thinking"
    TOOL_CALLING = "tool_calling"
    TOOL_CALL_RESULT = "tool_call_result"
    FINAL_ANSWER = "final_answer"
    ERROR = "error"


@dataclass
class AgentEvent:
    run_id: str
    type: EventType
    ts: float = field(default_factory=time.time)
    payload: dict[str, Any] = field(default_factory=dict)


class EventStream:
    """可被 feedback_guard / GEP 订阅的结构化事件总线（best-effort，失败静默降级）。"""

    def __init__(self) -> None:
        self._subs: list[Callable[[AgentEvent], Any]] = []
        self._log: list[AgentEvent] = []

    def subscribe(self, cb: Callable[[AgentEvent], Any]) -> None:
        self._subs.append(cb)

    def emit(self, etype: EventType, run_id: str, **payload: Any) -> AgentEvent:
        ev = AgentEvent(run_id=run_id, type=etype, payload=payload)
        self._log.append(ev)
        for cb in self._subs:
            try:
                out = cb(ev)
                if asyncio.iscoroutine(out):
                    asyncio.ensure_future(out)
            except Exception as _exc:  # best-effort：可观测性绝不能反噬主流程
                pass
        return ev

    def events_of(self, run_id: str) -> list[AgentEvent]:
        return [e for e in self._log if e.run_id == run_id]


# ── 声明式能力 / 子 Agent ─────────────────────────────────────────────────────


@dataclass
class AgentDeclaration:
    """一个子 Agent 的能力声明。把它注册进 CapabilityRegistry 即成为可被 LLM 选中的工具。"""

    name: str
    role: str
    model_profile: str = "default"  # default | light | strong —— 对应模型路由档位
    tools_whitelist: list[str] = field(default_factory=list)
    system_prompt: str = ""
    description: str = ""


@dataclass
class Capability:
    name: str
    description: str
    kind: str = "function"  # function | agent
    handler: Callable[..., Any] | None = None
    agent: AgentDeclaration | None = None

    async def invoke(self, args: dict[str, Any], llm_fn: Callable[..., Any] | None = None) -> Any:
        if self.kind == "agent" and self.agent is not None:
            if llm_fn is None:
                raise RuntimeError("agent 能力需要 llm_fn")
            prompt = f"{self.agent.system_prompt}\n\n# 任务\n{args.get('task', '')}"
            out = llm_fn(prompt)
            if asyncio.iscoroutine(out):
                out = await out
            return out
        if self.handler is None:
            raise RuntimeError(f"能力 {self.name} 无可执行 handler")
        out = self.handler(**args)
        if asyncio.iscoroutine(out):
            out = await out
        return out


class CapabilityRegistry:
    """能力注册表 + search/execute 二元门面（文章 8）。

    所有内部能力（函数、子 Agent、外部技能）统一注册进来；对外只暴露两个工具：
    ``search_capabilities(query)`` 与 ``execute_capability(name, args)``，
    让 planner 面对可检索索引而非膨胀的 tool schema。
    """

    def __init__(self) -> None:
        self._caps: dict[str, Capability] = {}

    # -- 注册 ---------------------------------------------------------------

    def register_function(
        self, name: str, handler: Callable[..., Any], description: str = ""
    ) -> None:
        self._caps[name] = Capability(
            name=name, description=description, kind="function", handler=handler
        )

    def declare_agent(self, decl: AgentDeclaration, description: str = "") -> None:
        self._caps[decl.name] = Capability(
            name=decl.name,
            description=description or decl.description or decl.role,
            kind="agent",
            agent=decl,
        )

    def get(self, name: str) -> Capability | None:
        return self._caps.get(name)

    def names(self) -> list[str]:
        return list(self._caps.keys())

    # -- 二元门面（供 LLM 调用） ----------------------------------------------

    def search_capabilities(self, query: str, top_k: int = 8) -> list[dict[str, Any]]:
        """能力检索：返回与 query 相关的能力描述（供 LLM 选择）。"""
        q = _tokenize(query)
        scored = []
        for cap in self._caps.values():
            score = len(q & _tokenize(cap.name + " " + cap.description))
            if score > 0:
                scored.append((score, cap))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "name": c.name,
                "kind": c.kind,
                "description": c.description,
                "tools": c.agent.tools_whitelist if c.agent else [],
            }
            for _, c in scored[:top_k]
        ]

    async def execute_capability(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        llm_fn: Callable[..., Any] | None = None,
    ) -> Any:
        cap = self._caps.get(name)
        if cap is None:
            raise KeyError(f"未注册的能力: {name}")
        return await cap.invoke(args or {}, llm_fn)

    async def execute_many(
        self,
        calls: list[tuple[str, dict[str, Any]]],
        llm_fn: Callable[..., Any] | None = None,
        max_concurrency: int = 4,
        control: ControlChannel | None = None,
    ) -> list[dict[str, Any]]:
        """并发批量执行多个能力（Parallelization 模式）。

        * **子任务级失败隔离**：任一能力异常只影响它自己那条结果，不拖垮整批。
        * **并发上限**：``max_concurrency`` 用信号量约束，避免瞬时打爆下游。
        * **可中断**：每个子任务启动前查一次 ``control``，STOPPED 则该子任务标记为被取消。

        返回与 ``calls`` 等长、按序对齐的结果列表，每项形如
        ``{"name", "ok", "result"|"error"}``。
        """
        sem = asyncio.Semaphore(max(1, int(max_concurrency)))

        async def _one(idx: int, name: str, args: dict[str, Any]) -> dict[str, Any]:
            async with sem:
                if control is not None and control.is_stopped():
                    return {"index": idx, "name": name, "ok": False, "error": "stopped"}
                try:
                    res = await self.execute_capability(name, args, llm_fn)
                    return {"index": idx, "name": name, "ok": True, "result": res}
                except Exception as exc:  # 单点失败隔离
                    return {"index": idx, "name": name, "ok": False, "error": str(exc)}

        tasks = [_one(i, n, a or {}) for i, (n, a) in enumerate(calls)]
        results = await asyncio.gather(*tasks)
        return sorted(results, key=lambda r: r["index"])

    def tool_descriptions(self) -> str:
        """导出给 LLM 的极简工具清单（search/execute 二元），避免暴露全部 schema。"""
        lines = ["可用能力（用 search_capabilities 检索、execute_capability 执行）："]
        for cap in self._caps.values():
            lines.append(f"- {cap.name} [{cap.kind}]: {cap.description}")
        return "\n".join(lines)


# ── 编排器 ────────────────────────────────────────────────────────────────────


class Orchestrator:
    """LLM 驱动的多 Agent 编排器（Agent as Tool）。

    若提供 ``llm_fn``，则交给 LLM 自主选择子 Agent；否则用确定性关键词路由兜底，
    保证无模型也能跑通（测试/离线场景）。
    """

    def __init__(
        self,
        registry: CapabilityRegistry,
        llm_fn: Callable[..., Any] | None = None,
        policy: RiskPolicy | None = None,
        event_stream: EventStream | None = None,
        control: ControlChannel | None = None,
        approval_fn: Callable[[RiskDecision], Any] | None = None,
        evaluator: Any | None = None,
        eval_threshold: float | None = None,
        max_eval_rounds: int = 1,
        ledger: RunLedger | None = None,
        ledger_path: str | Path | None = None,
        self_tuner: Any | None = None,
        auto_rotate: bool = False,
        rotate_every: int = 1,
        rotate_cooldown_runs: int = 5,
        skill_resolver: Any | None = None,
    ) -> None:
        self.registry = registry
        self.llm_fn = llm_fn
        self.policy = policy or RiskPolicy.default()
        self.events = event_stream or EventStream()
        # ── 新增的三块行为闭环能力（全部可选，不挂载则行为与旧版一致） ──
        self.control = control  # 协作式中断：run 的每个检查点会查它
        self.approval_fn = approval_fn  # 交还控制权：ASK/REVIEW 时请人拍板
        self.evaluator = evaluator  # 自检重试：对产出打分，不达标带反馈重跑
        # 治理中间件（与 UnifiedAgent 同源）：policy/approval/control 三层壳复用，消除
        # 本类 run() 内联的重复治理逻辑（策略 B 消除双执行器分叉）。raise_on_stop=True
        # 恢复 Orchestrator 原有「抛 StopRequested」中断语义。
        self._governor = GovernedExecutor(
            policy=self.policy,
            approval_fn=self.approval_fn,
            control=self.control,
            raise_on_stop=True,
        )
        self.eval_threshold = eval_threshold
        self.max_eval_rounds = max(1, int(max_eval_rounds))
        # ── 运行账本（可选）：挂载后每次 run 会记录相位，stop 收敛为 CANCELLED、
        #    失败收敛为 FAILED、成功收敛为 COMPLETED，形成可恢复、可审计、可学习的闭环 ──
        self.ledger = ledger
        # ── 真实账本路径对齐 + 自转准备 ──
        # 未显式传 ledger，但给了 ledger_path / 要求自转 / 注入了 self_tuner 时，落到
        # 规范账本路径（DEFAULT_LEDGER_PATH ≡ CLI/看板默认账本），使真实运行自动进入
        # 看板可见的账本。账本不可写也绝不阻断编排主流程（best-effort 降级）。
        if self.ledger is None and (
            ledger_path is not None or auto_rotate or self_tuner is not None
        ):
            try:
                self.ledger = RunLedger(ledger_path or DEFAULT_LEDGER_PATH)
            except Exception as _exc:
                self.ledger = None
        self.self_tuner = self_tuner
        self.auto_rotate = bool(auto_rotate)
        self.rotate_every = max(1, int(rotate_every))
        self.rotate_cooldown_runs = max(1, int(rotate_cooldown_runs))
        self._skill_resolver = skill_resolver
        self._run_count = 0
        self._last_rotate = 0
        self._recently_rotated: dict[str, int] = {}

    def _ledger_record(self, run_id: str, phase: RunPhase, **payload: Any) -> None:
        """账本打点（best-effort）：账本异常绝不反噬编排主流程。"""
        if self.ledger is None:
            return
        try:
            self.ledger.append(RunEvent(run_id, phase, payload=payload))
        except Exception as _exc:  # 可观测/可恢复设施失败不得中断业务
            pass

    def _ledger_cancel(self, run_id: str, reason: str) -> None:
        if self.ledger is None:
            return
        try:
            self.ledger.cancel(run_id, reason)
        except Exception as _exc:
            pass

    def _maybe_rotate(self) -> None:
        """运行结束后的自转变速器。

        仅当开启 ``auto_rotate`` 且注入了 ``self_tuner`` + ``ledger`` 时生效。
        按 ``rotate_every`` 节流（默认每轮一次）；同一不健康的技能在
        ``rotate_cooldown_runs`` 内不重复进化，避免每次运行都重跑进化搜索。
        全部 best-effort，失败静默降级，绝不反噬主流程。
        """
        if not self.auto_rotate or self.self_tuner is None or self.ledger is None:
            return
        self._run_count += 1
        if self._run_count - self._last_rotate < self.rotate_every:
            return
        self._last_rotate = self._run_count
        try:
            cur = self._run_count
            cool = self.rotate_cooldown_runs
            base = self._skill_resolver

            def _resolver(name: str):
                # 冷却中：返回 None → run_once 记为「跳过进化」，不重复重跑
                if name in self._recently_rotated and (cur - self._recently_rotated[name]) < cool:
                    return None
                return base(name) if base is not None else None

            plan = self.self_tuner.run_once(
                self.ledger,
                skill_resolver=_resolver,
                auto_evolve=base is not None,
            )
            for d in plan.evolved():
                self._recently_rotated[d.skill] = cur
        except Exception as _exc:
            pass

    def _finish(self, run_id: str, out: dict[str, Any]) -> dict[str, Any]:
        """运行收尾：触发自转（若开启）后返回结果。"""
        self._maybe_rotate()
        return out

    def _handle_governance_error(
        self, run_id: str, selected: str, err: str
    ) -> dict[str, Any] | None:
        if not err.startswith(GOVERNANCE_ERROR_PREFIX):
            return None
        kind = err[len(GOVERNANCE_ERROR_PREFIX) :].split(":", 1)[0]
        if kind == GOV_STOPPED:
            self.events.emit(EventType.ERROR, run_id, error="stopped", reason=err)
            self._ledger_cancel(run_id, "stop_requested")
            return self._finish(
                run_id,
                {"run_id": run_id, "ok": False, "error": "stopped", "reason": "stop_requested"},
            )
        self.events.emit(EventType.ERROR, run_id, error=kind, reason=err)
        self._ledger_record(run_id, RunPhase.FAILED, error=kind)
        return self._finish(
            run_id, {"run_id": run_id, "ok": False, "error": kind, "capability": selected}
        )

    async def run(self, task: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        run_id = uuid.uuid4().hex[:12]
        self.events.emit(EventType.THINKING, run_id, task=task)
        self._ledger_record(run_id, RunPhase.RUNNING, task=task)
        if self.control is not None and self.control.is_stopped():
            self.events.emit(EventType.ERROR, run_id, error="stopped", reason="stop_requested")
            self._ledger_cancel(run_id, "stop_requested")
            return self._finish(
                run_id,
                {"run_id": run_id, "ok": False, "error": "stopped", "reason": "stop_requested"},
            )
        try:
            selected = await self._select(task)
            if selected is None:
                self.events.emit(EventType.ERROR, run_id, error="no_capability_matched")
                self._ledger_record(run_id, RunPhase.FAILED, error="no_capability_matched")
                return self._finish(
                    run_id, {"run_id": run_id, "ok": False, "error": "no_capability_matched"}
                )
            self.events.emit(EventType.TOOL_CALLING, run_id, capability=selected)
            self._ledger_record(run_id, RunPhase.TOOL_CALLING, skill=selected)

            base_args = {"task": task, **(context or {})}
            eval_holder: dict[str, Any] = {}

            async def _exec() -> ToolCall:
                if self.evaluator is not None:
                    result, eval_info = await self._execute_with_eval(
                        run_id, selected, base_args, task
                    )
                    eval_holder["info"] = eval_info
                    return ToolCall(
                        id=run_id, name=selected, arguments=base_args, result=str(result)
                    )
                result = await self.registry.execute_capability(selected, base_args, self.llm_fn)
                return ToolCall(id=run_id, name=selected, arguments=base_args, result=str(result))

            gate = await self._governor.execute(selected, _exec, run_id=run_id)
            handled = self._handle_governance_error(run_id, selected, gate.error or "")
            if handled is not None:
                return handled

            result = gate.result
            self.events.emit(EventType.TOOL_CALL_RESULT, run_id, capability=selected, ok=True)
            self.events.emit(EventType.FINAL_ANSWER, run_id, result=result)
            self._ledger_record(run_id, RunPhase.COMPLETED, skill=selected)
            out = {"run_id": run_id, "ok": True, "capability": selected, "result": result}
            if eval_holder.get("info") is not None:
                out["eval"] = eval_holder["info"]
            return self._finish(run_id, out)
        except StopRequested as stop:
            self.events.emit(EventType.ERROR, run_id, error="stopped", reason=stop.reason)
            self._ledger_cancel(run_id, stop.reason or "stop_requested")
            return self._finish(
                run_id, {"run_id": run_id, "ok": False, "error": "stopped", "reason": stop.reason}
            )
        except Exception as exc:
            self.events.emit(EventType.ERROR, run_id, error=str(exc))
            self._ledger_record(run_id, RunPhase.FAILED, error=str(exc))
            return self._finish(run_id, {"run_id": run_id, "ok": False, "error": str(exc)})

    async def _execute_with_eval(
        self, run_id: str, selected: str, base_args: dict[str, Any], task: str
    ) -> tuple[Any, dict[str, Any]]:
        """用 Evaluator-Optimizer 包裹能力执行：不达标带反馈重跑（改进要求追加进 task）。"""

        async def _produce(t: str, feedback: str | None = None) -> Any:
            args = dict(base_args)
            args["task"] = t if not feedback else f"{t}\n\n[改进要求] {feedback}"
            return await self.registry.execute_capability(selected, args, self.llm_fn)

        opt = await optimize(
            task,
            _produce,
            self.evaluator,
            max_rounds=self.max_eval_rounds,
            threshold=self.eval_threshold,
            on_round=lambda r: self.events.emit(
                EventType.TOOL_CALL_RESULT,
                run_id,
                capability=selected,
                round=r.index,
                score=r.result.score,
            ),
        )
        return opt.best_output, {
            "score": opt.best_score,
            "converged": opt.converged,
            "rounds": opt.rounds,
        }

    async def run_many(
        self,
        tasks: list[str],
        max_concurrency: int = 4,
        context: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """并发执行多个独立任务（各自走完整 run 闭环），子任务级失败隔离。"""
        sem = asyncio.Semaphore(max(1, int(max_concurrency)))

        async def _one(t: str) -> dict[str, Any]:
            async with sem:
                return await self.run(t, context)

        return await asyncio.gather(*[_one(t) for t in tasks])

    async def _select(self, task: str) -> str | None:
        """能力选择：优先 LLM，无 LLM 时用确定性关键词路由。"""
        if self.llm_fn is not None:
            prompt = (
                "从下列能力中选择最合适的一个来完成任务，只返回能力名称：\n"
                f"{self.registry.tool_descriptions()}\n\n任务：{task}"
            )
            out = self.llm_fn(prompt)
            if asyncio.iscoroutine(out):
                out = await out
            name = self._extract_name(str(out))
            if name in self.registry._caps:
                return name
        # 兜底：关键词打分选最高分能力
        best, best_score = None, 0
        q = _tokenize(task)
        for cap in self.registry._caps.values():
            score = len(q & _tokenize(cap.name + " " + cap.description))
            if score > best_score:
                best, best_score = cap.name, score
        return best

    @staticmethod
    def _extract_name(text: str) -> str:
        m = re.search(r"([A-Za-z_][A-Za-z0-9_]+)", text)
        return m.group(1) if m else text.strip()


__all__ = [
    "EventType",
    "AgentEvent",
    "EventStream",
    "AgentDeclaration",
    "Capability",
    "CapabilityRegistry",
    "Orchestrator",
]
