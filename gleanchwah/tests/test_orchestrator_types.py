"""测试 gleanchwah.core.orchestrator_types — 编排器数据模型。"""

from __future__ import annotations

from gleanchwah.core.orchestrator_types import (
    DEFAULT_CAPABILITIES,
    HandoffResult,
    OrchestrationResult,
    TaskGraph,
)
from gleanchwah.types import HandoffReason, Task

# ── TaskGraph ──────────────────────────────────────────────────────────────


def test_task_graph_creation():
    """测试创建 TaskGraph。"""
    graph = TaskGraph(root_id="root-task")
    assert graph.root_id == "root-task"
    assert len(graph.nodes) == 0
    assert len(graph.edges) == 0


def test_task_graph_add_task():
    """测试向 TaskGraph 添加节点。"""
    graph = TaskGraph(root_id="root-task")
    task = Task(id="t1", agent_id="general", query="hello")
    graph.add_task(task)
    assert "t1" in graph.nodes
    assert graph.nodes["t1"].query == "hello"


def test_task_graph_add_child_task():
    """测试添加子任务并建立依赖边。"""
    graph = TaskGraph(root_id="root-task")
    parent = Task(id="parent", agent_id="general", query="parent")
    child = Task(id="child", agent_id="coder", query="child")
    graph.add_task(parent)
    graph.add_task(child, parent_id="parent")
    assert len(graph.nodes) == 2
    assert ("parent", "child") in graph.edges


# ── HandoffResult ──────────────────────────────────────────────────────────


def test_handoff_result_defaults():
    """测试 HandoffResult 默认值。"""
    result = HandoffResult(
        from_agent="agent-a",
        to_agent="agent-b",
        reason=HandoffReason.capability,
        task_id="task-1",
    )
    assert result.from_agent == "agent-a"
    assert result.to_agent == "agent-b"
    assert result.reason == HandoffReason.capability
    assert result.success is True
    assert result.message == ""


def test_handoff_result_with_context():
    """测试 HandoffResult 携带上下文。"""
    result = HandoffResult(
        from_agent="agent-a",
        to_agent="agent-b",
        reason=HandoffReason.recovery,
        task_id="task-2",
        context={"previous_error": "timeout"},
        success=False,
        message="Handoff failed",
    )
    assert result.success is False
    assert result.message == "Handoff failed"
    assert result.context["previous_error"] == "timeout"


# ── OrchestrationResult ────────────────────────────────────────────────────


def test_orchestration_result():
    """测试 OrchestrationResult 基本字段。"""
    result = OrchestrationResult(
        response="最终回复",
        tasks=[],
        total_tokens=150,
        duration_ms=250.5,
        parallel_count=3,
    )
    assert result.response == "最终回复"
    assert result.tasks == []
    assert result.total_tokens == 150
    assert result.duration_ms == 250.5
    assert result.parallel_count == 3


def test_orchestration_result_with_handoffs():
    """测试 OrchestrationResult 包含交接记录。"""
    handoff = HandoffResult(
        from_agent="a",
        to_agent="b",
        reason=HandoffReason.capability,
        task_id="t1",
    )
    result = OrchestrationResult(
        response="done",
        tasks=[],
        handoffs=[handoff],
    )
    assert len(result.handoffs) == 1


# ── DEFAULT_CAPABILITIES ───────────────────────────────────────────────────


def test_default_capabilities_has_required_roles():
    """测试默认能力包含必要角色。"""
    required = {"general", "coder", "analyst", "writer", "researcher"}
    assert required.issubset(set(DEFAULT_CAPABILITIES.keys()))


def test_default_capabilities_general_priority():
    """测试 general 角色的优先级最低。"""
    general = DEFAULT_CAPABILITIES["general"]
    assert general.priority == 0


def test_default_capabilities_higher_priority_roles():
    """测试专家角色的优先级高于 general。"""
    for role in ["coder", "analyst"]:
        assert DEFAULT_CAPABILITIES[role].priority > DEFAULT_CAPABILITIES["general"].priority


def test_each_capability_has_keywords():
    """测试每个能力都有关键词列表。"""
    for agent_id, cap in DEFAULT_CAPABILITIES.items():
        assert len(cap.keywords) > 0, f"{agent_id} 缺少关键词"


def test_each_capability_has_skills():
    """测试每个能力都有技能列表。"""
    for agent_id, cap in DEFAULT_CAPABILITIES.items():
        assert len(cap.skills) > 0, f"{agent_id} 缺少技能"
