"""SpeculativePlanner unit tests.

覆盖 GleanChwah v0.9.2 批量多步规划器的关键行为：
- 启发式计划（关键词 → 对应步骤；fallback 通用搜索）
- max_steps 限制
- 步骤间 depends_on 链式依赖
- 静态 _topo_sort 分层 DAG（含无依赖、循环依赖 fallback）
- execute() 异步批量执行（mock executor）、重试、duration 统计
- LLM 计划：JSON 解析、markdown 围栏、解析失败回退
- plan_id 唯一性 / llm_calls_saved 指标
"""

from __future__ import annotations

import json
import re
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from gleanchwah.core.planner.speculative import (
    ExecutePlan,
    PlanStep,
    SpeculativePlanner,
    StepStatus,
    StepType,
)

# --------------------------------------------------------------------------- #
# 启发式计划：关键词 → 步骤
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_heuristic_plan_data_keywords() -> None:
    """包含"分析/数据"关键词时生成 data-table 步骤。"""
    planner = SpeculativePlanner()
    plan = await planner.plan("分析上季度销售数据")
    assert isinstance(plan, ExecutePlan)
    assert plan.total_steps >= 1
    targets = [s.target for s in plan.steps]
    assert "data-table" in targets
    data_step = plan.steps[0]
    assert data_step.type is StepType.skill
    assert data_step.target == "data-table"
    # data 步骤不应有依赖（它是链头）
    assert data_step.depends_on == []


@pytest.mark.asyncio
async def test_heuristic_plan_chart_keywords() -> None:
    """包含"图表/柱状"时生成 chart_gen 步骤。"""
    planner = SpeculativePlanner()
    plan = await planner.plan("生成柱状图展示结果")
    targets = [s.target for s in plan.steps]
    assert "chart_gen" in targets
    chart_step = next(s for s in plan.steps if s.target == "chart_gen")
    assert chart_step.type is StepType.skill
    # "图" 单独存在时，chart 是链头，无依赖
    assert chart_step.depends_on == []


@pytest.mark.asyncio
async def test_heuristic_plan_email_keywords() -> None:
    """包含"邮件/发送"时生成 email 步骤。"""
    planner = SpeculativePlanner()
    plan = await planner.plan("通过邮件发送报告")
    targets = [s.target for s in plan.steps]
    assert "email" in targets
    email_step = next(s for s in plan.steps if s.target == "email")
    assert email_step.type is StepType.skill
    # 单独 email 时也无前置依赖
    assert email_step.depends_on == []


@pytest.mark.asyncio
async def test_heuristic_plan_default_fallback() -> None:
    """没有关键字时生成通用 web-search 步骤。"""
    planner = SpeculativePlanner()
    plan = await planner.plan("帮我随便做点什么")  # 无任何关键词
    assert plan.total_steps == 1
    step = plan.steps[0]
    assert step.target == "web-search"
    assert step.type is StepType.skill
    # 通用步骤应将 query 写入 params
    assert step.params.get("query") == "帮我随便做点什么"


@pytest.mark.asyncio
async def test_heuristic_plan_step_count_limit() -> None:
    """max_steps 限制返回步骤数。"""
    # 触发所有关键词 → 3 步（data, chart, email）
    planner = SpeculativePlanner()
    plan = await planner.plan("分析数据 生成柱状图 发送邮件", max_steps=2)
    assert plan.total_steps == 2
    assert len(plan.steps) == 2

    # max_steps=1
    plan1 = await planner.plan("分析数据 生成柱状图 发送邮件", max_steps=1)
    assert plan1.total_steps == 1


@pytest.mark.asyncio
async def test_heuristic_plan_dependencies_chain() -> None:
    """后续步骤的 depends_on 指向前驱。"""
    planner = SpeculativePlanner()
    plan = await planner.plan("分析Q2数据 生成柱状图 发送邮件给经理")
    assert plan.total_steps == 3
    s1, s2, s3 = plan.steps
    assert s1.target == "data-table"
    assert s2.target == "chart_gen"
    assert s3.target == "email"
    # s2 依赖 s1；s3 依赖 s2
    assert s1.depends_on == []
    assert s2.depends_on == [s1.step_id]
    assert s3.depends_on == [s2.step_id]


# --------------------------------------------------------------------------- #
# _topo_sort 静态方法
# --------------------------------------------------------------------------- #


def test_topo_sort_returns_layers() -> None:
    """线性依赖应能分层输出（具体层数由实现算法决定）。

    实际实现使用 set(range(len(steps))) 作为 remaining，并用
    ``d not in remaining`` 判定依赖是否已解除（即把依赖值视作下标）。
    当 step_id 与下标一致时（1, 2, 3 …）链路可识别。
    """
    s1 = PlanStep(step_id=1, target="a", depends_on=[])
    s2 = PlanStep(step_id=2, target="b", depends_on=[1])
    s3 = PlanStep(step_id=3, target="c", depends_on=[2])
    layers = SpeculativePlanner._topo_sort([s1, s2, s3])

    # 至少分 1 层
    assert len(layers) >= 1
    # 所有步骤都应被分到某层
    flattened = [s.target for layer in layers for s in layer]
    assert sorted(flattened) == ["a", "b", "c"]
    # 无依赖的 s1 必须在第一层（且独占）
    assert layers[0] == [s1]
    # 后续层包含 b 和 c（顺序可能不同）
    later = [s.target for layer in layers[1:] for s in layer]
    assert sorted(later) == ["b", "c"]


def test_topo_sort_handles_no_deps() -> None:
    """无依赖多步骤应单层返回。"""
    s1 = PlanStep(step_id=1, target="a", depends_on=[])
    s2 = PlanStep(step_id=2, target="b", depends_on=[])
    s3 = PlanStep(step_id=3, target="c", depends_on=[])
    layers = SpeculativePlanner._topo_sort([s1, s2, s3])
    assert len(layers) == 1
    assert len(layers[0]) == 3
    assert {s.target for s in layers[0]} == {"a", "b", "c"}


def test_topo_sort_mixed_deps() -> None:
    """混合依赖 1→{2,3}→4 应能完成分层（具体层数由实现决定）。

    验证关键不变量：a 必在第一层（独立），d 必在最后一层（不与 a 同层），
    所有 4 步都被分到某层。
    """
    s1 = PlanStep(step_id=1, target="a", depends_on=[])
    s2 = PlanStep(step_id=2, target="b", depends_on=[1])
    s3 = PlanStep(step_id=3, target="c", depends_on=[1])
    s4 = PlanStep(step_id=4, target="d", depends_on=[2, 3])
    layers = SpeculativePlanner._topo_sort([s1, s2, s3, s4])

    # 所有 4 步都被输出
    flattened = [s.target for layer in layers for s in layer]
    assert sorted(flattened) == ["a", "b", "c", "d"]
    # a 必在第一层
    assert s1 in layers[0]
    # d 必在最后一层（不可能与 a 同层）
    assert s4 in layers[-1]
    assert s4 not in layers[0]
    # 分层中 b/c/d 至少出现一次
    assert s2 in layers[-1] or any(s2 in layer for layer in layers[1:])
    assert s3 in layers[-1] or any(s3 in layer for layer in layers[1:])


def test_topo_sort_detects_cycles() -> None:
    """循环依赖：实现不会无限循环，会用 fallback 把所有步骤分完。

    构造 1←3, 2←1, 3←2 强循环。验证：所有步骤出现在分层中，
    函数在有限步内返回。
    """
    s1 = PlanStep(step_id=1, target="a", depends_on=[3])  # 1 ← 3
    s2 = PlanStep(step_id=2, target="b", depends_on=[1])  # 2 ← 1
    s3 = PlanStep(step_id=3, target="c", depends_on=[2])  # 3 ← 2
    layers = SpeculativePlanner._topo_sort([s1, s2, s3])

    # 关键不变量：所有步骤都应被分到某层（不能丢失）
    flattened = [s.target for layer in layers for s in layer]
    assert sorted(flattened) == ["a", "b", "c"]
    # 实现 fallback 行为：必有至少 1 层，且最后 fallback 兜底
    assert len(layers) >= 1
    # 至少有一层包含所有未在前几层解决的步骤
    assert any(len(layer) >= 1 for layer in layers)


def test_topo_sort_empty() -> None:
    """空步骤列表应返回至少 1 个空层，不抛异常。

    实现细节：layers=[] 时返回 `[[s for s in steps]]` 即 `[[]]`。
    """
    layers = SpeculativePlanner._topo_sort([])
    assert isinstance(layers, list)
    assert len(layers) >= 1
    # 所有层扁平化后为空
    assert sum(len(layer) for layer in layers) == 0


# --------------------------------------------------------------------------- #
# execute() — 异步批量执行
# --------------------------------------------------------------------------- #


class _MockExecutor:
    """简单的可调用 executor；记录执行历史并支持模拟失败/重试。"""

    def __init__(self, fail_targets: set[str] | None = None) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.fail_targets = fail_targets or set()
        self.attempt_count: dict[str, int] = {}

    async def execute(self, target: str, params: dict) -> Any:
        self.calls.append((target, dict(params)))
        self.attempt_count[target] = self.attempt_count.get(target, 0) + 1
        if target in self.fail_targets and self.attempt_count[target] < 2:
            raise RuntimeError(f"simulated failure on {target}")
        return {"ok": True, "target": target, "params": params}


@pytest.mark.asyncio
async def test_execute_with_mock_executor() -> None:
    """mock executor 时步骤被实际调用，结果写入 step.result。"""
    planner = SpeculativePlanner()
    plan = await planner.plan("分析数据 生成柱状图")
    executor = _MockExecutor()
    result = await planner.execute(plan, executor=executor)

    # executor 收到 2 次调用
    assert len(executor.calls) == 2
    called_targets = {c[0] for c in executor.calls}
    assert called_targets == {"data-table", "chart_gen"}

    # 每个步骤都应 completed 且 result 写入
    for step in result.steps:
        assert step.status is StepStatus.completed
        assert isinstance(step.result, dict)
        assert step.result.get("ok") is True
        assert step.result.get("target") == step.target


@pytest.mark.asyncio
async def test_execute_records_duration() -> None:
    """每个 step 的 duration_ms 应被记录为非负数。"""
    planner = SpeculativePlanner()
    plan = await planner.plan("分析数据")
    executor = _MockExecutor()
    result = await planner.execute(plan, executor=executor)
    for step in result.steps:
        assert step.duration_ms >= 0.0


@pytest.mark.asyncio
async def test_execute_with_retry() -> None:
    """max_retries>0 时失败步骤会重试，最终成功。"""
    planner = SpeculativePlanner()
    # 构造单步计划，目标 "data-table" 第一次失败
    step = PlanStep(
        step_id=1,
        type=StepType.skill,
        target="data-table",
        action="x",
        max_retries=2,
    )
    plan = ExecutePlan(plan_id="p1", query="q", steps=[step])

    executor = _MockExecutor(fail_targets={"data-table"})
    # 为避免重试间 sleep 太久，monkeypatch asyncio.sleep
    import asyncio as _asyncio

    orig_sleep = _asyncio.sleep

    async def _fast_sleep(_: float) -> None:
        return None

    _asyncio.sleep = _fast_sleep  # type: ignore[assignment]
    try:
        result = await planner.execute(plan, executor=executor)
    finally:
        _asyncio.sleep = orig_sleep

    assert result.steps[0].status is StepStatus.completed
    # 应至少调用 2 次（1 次失败 + 1 次重试成功）
    assert executor.attempt_count["data-table"] >= 2
    assert result.steps[0].retries >= 1


@pytest.mark.asyncio
async def test_execute_final_stats() -> None:
    """plan 的 completed/failed/total_duration_ms 正确。"""
    planner = SpeculativePlanner()
    plan = await planner.plan("分析数据 生成柱状图 发送邮件")
    executor = _MockExecutor()  # 全部成功
    result = await planner.execute(plan, executor=executor)

    assert result.total_steps == 3
    assert result.completed == 3
    assert result.failed == 0
    assert result.total_duration_ms >= 0.0
    # 全部完成耗时很短（毫秒级）
    assert result.total_duration_ms < 30_000


@pytest.mark.asyncio
async def test_execute_no_executor_simulated() -> None:
    """executor=None 时步骤走模拟路径（"[模拟] ..."），仍记为 completed。"""
    planner = SpeculativePlanner()
    plan = await planner.plan("分析数据")
    result = await planner.execute(plan, executor=None)
    assert result.completed == 1
    assert result.failed == 0
    for step in result.steps:
        assert step.status is StepStatus.completed
        assert isinstance(step.result, str)
        assert "[模拟]" in step.result


# --------------------------------------------------------------------------- #
# plan_id 唯一性
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_plan_id_unique() -> None:
    """每次 plan() 返回不同 plan_id。"""
    planner = SpeculativePlanner()
    p1 = await planner.plan("分析数据")
    p2 = await planner.plan("分析数据")
    p3 = await planner.plan("分析数据")
    ids = {p1.plan_id, p2.plan_id, p3.plan_id}
    assert len(ids) == 3
    # 长度符合 uuid4 前 12 字符；uuid4 字符串中含 '-'，
    # 例如 '4fe26001-bc9'，因此允许出现一次连字符。
    for pid in (p1.plan_id, p2.plan_id, p3.plan_id):
        assert len(pid) == 12
        assert re.fullmatch(r"[0-9a-f-]{12}", pid), f"unexpected plan_id: {pid!r}"


# --------------------------------------------------------------------------- #
# LLM 计划：解析、markdown 围栏、解析失败回退
# --------------------------------------------------------------------------- #


def _make_model_factory(chat_response: str) -> Any:
    """构造一个 mock model_factory，其 chat() 异步返回给定字符串。"""

    factory = MagicMock()
    factory.chat = AsyncMock(return_value=chat_response)
    return factory


@pytest.mark.asyncio
async def test_llm_plan_parses_json_array() -> None:
    """mock _model_factory.chat 返回 JSON 数组时应正确解析。"""
    llm_response = json.dumps(
        [
            {
                "step_id": 1,
                "type": "skill",
                "target": "data-table",
                "action": "load",
                "params": {"k": "v"},
                "depends_on": [],
            },
            {
                "step_id": 2,
                "type": "skill",
                "target": "chart_gen",
                "action": "plot",
                "params": {},
                "depends_on": [1],
            },
        ]
    )
    factory = _make_model_factory(llm_response)
    planner = SpeculativePlanner(model_factory=factory)
    plan = await planner.plan("分析数据 生成图表", max_steps=5)
    assert plan.total_steps == 2
    assert plan.steps[0].target == "data-table"
    assert plan.steps[0].params == {"k": "v"}
    assert plan.steps[1].target == "chart_gen"
    assert plan.steps[1].depends_on == [1]
    # LLM 路径只调用 1 次 chat
    factory.chat.assert_awaited_once()


@pytest.mark.asyncio
async def test_llm_plan_handles_markdown_fences() -> None:
    """返回 ```json ... ``` 时能解析（regex 抽取数组）。"""
    llm_response = (
        "下面是计划：\n"
        "```json\n"
        + json.dumps(
            [
                {
                    "step_id": 1,
                    "type": "skill",
                    "target": "web-search",
                    "action": "search",
                    "params": {"q": "x"},
                    "depends_on": [],
                },
                {
                    "step_id": 2,
                    "type": "skill",
                    "target": "email",
                    "action": "send",
                    "params": {},
                    "depends_on": [1],
                },
            ]
        )
        + "\n```\n"
    )
    factory = _make_model_factory(llm_response)
    planner = SpeculativePlanner(model_factory=factory)
    plan = await planner.plan("搜索并发送")
    assert plan.total_steps == 2
    assert plan.steps[0].target == "web-search"
    assert plan.steps[1].target == "email"
    assert plan.steps[1].depends_on == [1]


@pytest.mark.asyncio
async def test_llm_plan_fallback_on_parse_failure() -> None:
    """返回非 JSON 时回退到启发式。"""
    factory = _make_model_factory("抱歉，我无法生成计划。")
    planner = SpeculativePlanner(model_factory=factory)
    plan = await planner.plan("分析Q2数据 生成柱状图", max_steps=5)
    # 应走启发式：data-table + chart_gen
    targets = [s.target for s in plan.steps]
    assert "data-table" in targets
    assert "chart_gen" in targets
    # LLM 仍被调用一次
    factory.chat.assert_awaited_once()


@pytest.mark.asyncio
async def test_llm_calls_saved_metric() -> None:
    """llm_calls_saved = max(0, len(steps) - 1)。"""
    # 启发式：3 步 → 节省 2 次
    planner = SpeculativePlanner()
    plan = await planner.plan("分析数据 生成柱状图 发送邮件")
    assert plan.llm_calls_saved == max(0, plan.total_steps - 1)
    assert plan.llm_calls_saved == 2

    # 启发式：1 步（默认 web-search）→ 节省 0
    plan1 = await planner.plan("随便做点什么")
    assert plan1.llm_calls_saved == 0

    # LLM：2 步 → 节省 1
    llm_response = json.dumps(
        [
            {
                "step_id": 1,
                "type": "skill",
                "target": "a",
                "action": "",
                "params": {},
                "depends_on": [],
            },
            {
                "step_id": 2,
                "type": "skill",
                "target": "b",
                "action": "",
                "params": {},
                "depends_on": [1],
            },
        ]
    )
    factory = _make_model_factory(llm_response)
    planner2 = SpeculativePlanner(model_factory=factory)
    plan2 = await planner2.plan("组合任务")
    assert plan2.total_steps == 2
    assert plan2.llm_calls_saved == 1


def test_topo_sort_resolves_step_id_not_index() -> None:
    """Regression: dependency resolution must use step_id, not list position.

    LLM-generated plans may use 0-based or sparse ids. Previously the topo
    sort treated `depends_on` values as list indices, so dependencies with
    non-1-based ids were silently ignored (everything landed in one layer).
    """
    # 0-based ids: 0 -> 1 -> 2
    s0 = PlanStep(step_id=0, target="a", depends_on=[])
    s1 = PlanStep(step_id=1, target="b", depends_on=[0])
    s2 = PlanStep(step_id=2, target="c", depends_on=[1])
    layers = SpeculativePlanner._topo_sort([s0, s1, s2])

    # b depends on a, c depends on b → three distinct layers in order
    assert len(layers) == 3
    assert layers[0] == [s0]
    assert layers[1] == [s1]
    assert layers[2] == [s2]


def test_topo_sort_resolves_sparse_ids() -> None:
    """Sparse (non-sequential) ids must still respect dependencies."""
    s10 = PlanStep(step_id=10, target="a", depends_on=[])
    s20 = PlanStep(step_id=20, target="b", depends_on=[10])
    s30 = PlanStep(step_id=30, target="c", depends_on=[20])
    layers = SpeculativePlanner._topo_sort([s10, s20, s30])

    assert len(layers) == 3
    assert layers[0] == [s10]
    assert layers[2] == [s30]
