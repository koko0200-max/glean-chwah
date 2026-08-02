"""Speculative Planner — 批量多步规划器。

借鉴 UFO² 的 Speculative Planner 设计，将 LLM 调用从"逐步询问"改为
"一次生成 3-5 步计划再批量执行"，减少 LLM 调用频率 ≥30%。

核心思路：
1. 接收用户复杂任务
2. 一次 LLM 调用生成多步候选计划（speculation）
3. 批量执行（并行或串行，依赖自动解析）
4. 逐步验证结果，失败时局部回退+重规划

用法::

    planner = SpeculativePlanner(model_factory=ctx.model_factory)
    plan = await planner.plan("分析Q2销售数据，生成图表，发邮件给经理")
    results = await planner.execute(plan)
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from gleanchwah.types import TaskStatus

logger = logging.getLogger(__name__)

# Backward-compatible alias (was StepStatus before A-02 unification)
StepStatus = TaskStatus


class StepType(StrEnum):
    skill = "skill"
    agent = "agent"
    wait = "wait"
    conditional = "conditional"
    parallel = "parallel"


@dataclass
class PlanStep:
    step_id: int
    type: StepType = StepType.skill
    target: str = ""
    action: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    depends_on: list[int] = field(default_factory=list)
    status: TaskStatus = TaskStatus.pending
    result: Any = None
    error: str | None = None
    duration_ms: float = 0.0
    retries: int = 0
    max_retries: int = 1


@dataclass
class ExecutePlan:
    plan_id: str
    query: str
    steps: list[PlanStep]
    total_steps: int = 0
    completed: int = 0
    failed: int = 0
    total_duration_ms: float = 0.0
    llm_calls_saved: int = 0


class SpeculativePlanner:
    """批量多步规划器。"""

    def __init__(
        self, model_factory: Any = None, skill_system: Any = None, max_steps: int = 5
    ) -> None:
        self._model_factory = model_factory
        self._skill_system = skill_system
        self._max_steps = max_steps

    async def plan(self, query: str, max_steps: int | None = None) -> ExecutePlan:
        import uuid

        limit = max_steps or self._max_steps
        plan_id = str(uuid.uuid4())[:12]
        if self._model_factory:
            try:
                steps = await self._llm_generate_plan(query, limit)
            except Exception as _exc:
                logger.warning("LLM plan generation failed, using heuristic")
                steps = self._heuristic_plan(query, limit)
        else:
            steps = self._heuristic_plan(query, limit)
        return ExecutePlan(
            plan_id=plan_id,
            query=query,
            steps=steps,
            total_steps=len(steps),
            llm_calls_saved=max(len(steps) - 1, 0),
        )

    async def _llm_generate_plan(self, query: str, limit: int) -> list[PlanStep]:
        skills = "data-table, chart_gen, email, calculator, web-search"
        if self._skill_system:
            try:
                slist = self._skill_system.list()
                names = [
                    s.get("name", s) if isinstance(s, dict) else getattr(s, "name", "?")
                    for s in slist
                ]
                skills = ", ".join(names[:15])
            except Exception as _exc:
                logger.debug("Non-critical error in speculative", exc_info=True)
        prompt = (
            f"你是任务规划器。将以下请求拆解为不超过{limit}步。"
            f"每步: skill/agent/conditional/wait/parallel。"
            f"请求: {query}\n可用技能: {skills}\n"
            f'输出JSON数组: [{{"step_id":1,"type":"skill","target":"...",'
            f'"action":"...","params":{{}},"depends_on":[]}}]'
        )
        response = await self._model_factory.chat(prompt, temperature=0.3)
        try:
            m = re.search(r"\[[\s\S]*\]", response)
            raw = json.loads(m.group(0) if m else response)
            steps: list[PlanStep] = []
            for item in raw[:limit]:
                steps.append(
                    PlanStep(
                        step_id=item.get("step_id", len(steps) + 1),
                        type=StepType(item.get("type", "skill")),
                        target=item.get("target", ""),
                        action=item.get("action", ""),
                        params=item.get("params", {}),
                        depends_on=item.get("depends_on", []),
                    )
                )
            return steps
        except (json.JSONDecodeError, KeyError):
            return self._heuristic_plan(query, limit)

    def _heuristic_plan(self, query: str, limit: int) -> list[PlanStep]:
        steps: list[PlanStep] = []
        sid = 1
        if any(kw in query for kw in ["分析", "数据", "data"]):
            steps.append(
                PlanStep(
                    step_id=sid,
                    type=StepType.skill,
                    target="data-table",
                    action="加载并分析数据",
                    params={"query": query},
                )
            )
            sid += 1
        if any(kw in query for kw in ["图表", "chart", "图", "柱状"]):
            steps.append(
                PlanStep(
                    step_id=sid,
                    type=StepType.skill,
                    target="chart_gen",
                    action="生成图表",
                    depends_on=[sid - 1] if sid > 1 else [],
                )
            )
            sid += 1
        if any(kw in query for kw in ["邮件", "email", "发送"]):
            steps.append(
                PlanStep(
                    step_id=sid,
                    type=StepType.skill,
                    target="email",
                    action="发送结果邮件",
                    depends_on=[sid - 1] if sid > 1 else [],
                )
            )
            sid += 1
        if not steps:
            steps.append(
                PlanStep(
                    step_id=1,
                    type=StepType.skill,
                    target="web-search",
                    action="通用搜索",
                    params={"query": query},
                )
            )
        return steps[:limit]

    async def execute(self, plan: ExecutePlan, executor: Any = None) -> ExecutePlan:
        t0 = time.monotonic()
        layers = self._topo_sort(plan.steps)
        for layer in layers:
            tasks = [self._execute_step(s, executor) for s in layer]
            await asyncio.gather(*tasks)
        plan.total_duration_ms = (time.monotonic() - t0) * 1000
        plan.completed = sum(1 for s in plan.steps if s.status == StepStatus.completed)
        plan.failed = sum(1 for s in plan.steps if s.status == StepStatus.failed)
        plan.llm_calls_saved = max(len(plan.steps) - 1, 0)
        return plan

    async def _execute_step(self, step: PlanStep, executor: Any) -> None:
        step.status = StepStatus.running
        t0 = time.monotonic()
        for attempt in range(step.max_retries + 1):
            try:
                step.result = (
                    await executor.execute(step.target, step.params)
                    if executor
                    else f"[模拟] {step.action}"
                )
                step.status = StepStatus.completed
                break
            except Exception as e:
                step.retries = attempt + 1
                if attempt >= step.max_retries:
                    step.status, step.error = StepStatus.failed, str(e)
                else:
                    await asyncio.sleep(1.0)
        step.duration_ms = (time.monotonic() - t0) * 1000

    @staticmethod
    def _topo_sort(steps: list[PlanStep]) -> list[list[PlanStep]]:
        """Layer steps by their declared ``depends_on`` (resolved via step_id).

        ``depends_on`` holds *step ids*, not list positions. The previous
        implementation treated those ids as list indices, which only worked by
        coincidence when ids were sequential starting at 1. LLM-generated plans
        with 0-based, non-sequential, or sparse ids had their dependencies
        silently ignored. We now map step_id -> index and require a dependency
        to have been placed in an *earlier* layer (not merely "not pending"),
        preserving correct sequential layering for parallel execution.
        """
        id_to_index = {s.step_id: i for i, s in enumerate(steps)}
        layers: list[list[PlanStep]] = []
        placed: set[int] = set()  # indices already emitted in earlier layers
        remaining = set(range(len(steps)))
        while remaining:
            current: list[PlanStep] = []
            for i in sorted(remaining):
                deps = steps[i].depends_on
                satisfied = all(
                    (id_to_index.get(d) is None) or (id_to_index[d] in placed) for d in deps
                )
                if satisfied:
                    current.append(steps[i])
            if current:
                for s in current:
                    idx = id_to_index[s.step_id]
                    placed.add(idx)
                    remaining.discard(idx)
                layers.append(current)
            elif remaining:
                # Cyclic or unsatisfiable deps → emit remainder as fallback.
                layers.append([steps[i] for i in remaining])
                break
        return layers if layers else [[s for s in steps]]  # noqa: C416,UP038
