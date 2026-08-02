"""MultiAgentOrchestrator — B2 多智能体编排。

借鉴 AutoGen / CrewAI 的多 Agent 协作模式：
多个 Agent 按角色分工，通过消息传递协作完成任务。

**默认不激活** — opt-in 启用，不影响 UnifiedAgent 单 Agent 模式。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class AgentRole(Enum):
    """Agent 角色。"""

    PLANNER = "planner"
    EXECUTOR = "executor"
    REVIEWER = "reviewer"
    CRITIC = "critic"
    SYNTHESIZER = "synthesizer"


@dataclass
class AgentMessage:
    """Agent 间消息。"""

    from_agent: str
    to_agent: str
    content: str
    role: AgentRole = AgentRole.EXECUTOR
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentSpec:
    """Agent 规格。"""

    name: str
    role: AgentRole
    system_prompt: str = ""
    max_turns: int = 5


class MultiAgentOrchestrator:
    """多智能体编排器。

    Usage::

        orch = MultiAgentOrchestrator()
        orch.add_agent(AgentSpec(name="planner", role=AgentRole.PLANNER))
        orch.add_agent(AgentSpec(name="executor", role=AgentRole.EXECUTOR))
        result = orch.orchestrate(task="analyze data")
    """

    def __init__(self, max_rounds: int = 10) -> None:
        self._agents: dict[str, AgentSpec] = {}
        self._messages: list[AgentMessage] = []
        self._max_rounds = max_rounds
        self._enabled = False

    def enable(self) -> None:
        self._enabled = True

    @property
    def enabled(self) -> bool:
        return self._enabled

    def add_agent(self, spec: AgentSpec) -> None:
        self._agents[spec.name] = spec

    def remove_agent(self, name: str) -> None:
        self._agents.pop(name, None)

    def orchestrate(
        self,
        task: str,
        initiator: str | None = None,
    ) -> dict[str, Any]:
        """编排多 Agent 协作完成任务。"""
        if not self._enabled:
            return {"status": "disabled", "result": None}
        if not self._agents:
            return {"status": "no_agents", "result": None}

        self._messages.clear()
        init_name = initiator or self._find_by_role(AgentRole.PLANNER) or list(self._agents)[0]

        self._messages.append(
            AgentMessage(
                from_agent="_system",
                to_agent=init_name,
                content=task,
                role=AgentRole.PLANNER,
            )
        )

        for round_num in range(self._max_rounds):
            current = self._messages[-1]
            if current.content.startswith("__done__"):
                break
            next_agent = self._route(current)
            if not next_agent:
                break
            self._messages.append(
                AgentMessage(
                    from_agent=current.to_agent,
                    to_agent=next_agent,
                    content=f"Round {round_num + 1}: processing",
                    role=self._agents[next_agent].role,
                )
            )

        return {
            "status": "completed",
            "rounds": len(self._messages),
            "messages": [m.__dict__ for m in self._messages],
            "result": self._messages[-1].content if self._messages else None,
        }

    def _find_by_role(self, role: AgentRole) -> str | None:
        for name, spec in self._agents.items():
            if spec.role == role:
                return name
        return None

    def _route(self, message: AgentMessage) -> str | None:
        """简单路由：按角色链 planner → executor → reviewer → synthesizer。"""
        chain = [
            AgentRole.PLANNER,
            AgentRole.EXECUTOR,
            AgentRole.REVIEWER,
            AgentRole.SYNTHESIZER,
        ]
        try:
            current_idx = chain.index(message.role)
        except ValueError:
            return None
        for role in chain[current_idx + 1 :]:
            name = self._find_by_role(role)
            if name:
                return name
        return None

    @property
    def agent_count(self) -> int:
        return len(self._agents)

    @property
    def message_count(self) -> int:
        return len(self._messages)


__all__ = ["AgentRole", "AgentSpec", "AgentMessage", "MultiAgentOrchestrator"]
