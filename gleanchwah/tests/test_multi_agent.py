"""MultiAgentOrchestrator 测试 — B2 多智能体编排。"""

from __future__ import annotations

from gleanchwah.core.multi_agent import (
    AgentMessage,
    AgentRole,
    AgentSpec,
    MultiAgentOrchestrator,
)


class TestMultiAgentOrchestrator:
    def test_disabled_by_default(self):
        orch = MultiAgentOrchestrator()
        assert not orch.enabled

    def test_enable(self):
        orch = MultiAgentOrchestrator()
        orch.enable()
        assert orch.enabled

    def test_add_agent(self):
        orch = MultiAgentOrchestrator()
        orch.add_agent(AgentSpec(name="a1", role=AgentRole.PLANNER))
        assert orch.agent_count == 1

    def test_remove_agent(self):
        orch = MultiAgentOrchestrator()
        orch.add_agent(AgentSpec(name="a1", role=AgentRole.PLANNER))
        orch.remove_agent("a1")
        assert orch.agent_count == 0

    def test_orchestrate_disabled(self):
        orch = MultiAgentOrchestrator()
        result = orch.orchestrate(task="test")
        assert result["status"] == "disabled"

    def test_orchestrate_no_agents(self):
        orch = MultiAgentOrchestrator()
        orch.enable()
        result = orch.orchestrate(task="test")
        assert result["status"] == "no_agents"

    def test_orchestrate_basic(self):
        orch = MultiAgentOrchestrator()
        orch.enable()
        orch.add_agent(AgentSpec(name="planner", role=AgentRole.PLANNER))
        orch.add_agent(AgentSpec(name="executor", role=AgentRole.EXECUTOR))
        result = orch.orchestrate(task="do something")
        assert result["status"] == "completed"
        assert result["rounds"] > 0

    def test_orchestrate_full_chain(self):
        orch = MultiAgentOrchestrator()
        orch.enable()
        orch.add_agent(AgentSpec(name="planner", role=AgentRole.PLANNER))
        orch.add_agent(AgentSpec(name="executor", role=AgentRole.EXECUTOR))
        orch.add_agent(AgentSpec(name="reviewer", role=AgentRole.REVIEWER))
        orch.add_agent(AgentSpec(name="synth", role=AgentRole.SYNTHESIZER))
        result = orch.orchestrate(task="complex task")
        assert result["status"] == "completed"

    def test_message_count(self):
        orch = MultiAgentOrchestrator()
        orch.enable()
        orch.add_agent(AgentSpec(name="p", role=AgentRole.PLANNER))
        orch.orchestrate(task="test")
        assert orch.message_count > 0

    def test_agent_spec_defaults(self):
        spec = AgentSpec(name="x", role=AgentRole.EXECUTOR)
        assert spec.system_prompt == ""
        assert spec.max_turns == 5

    def test_agent_message_defaults(self):
        msg = AgentMessage(from_agent="a", to_agent="b", content="hi")
        assert msg.role == AgentRole.EXECUTOR
        assert msg.metadata == {}
