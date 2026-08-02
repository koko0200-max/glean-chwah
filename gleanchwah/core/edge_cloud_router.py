"""Edge3CloudRouter — A5 边云路由。

借鉴 ABot-AgentOS §5.1 的 edge-cloud routing：
简单任务走边缘模型，复杂任务走云端模型。
"""

from __future__ import annotations

import logging
from typing import Any

from ..core.llm_fallback import LLMRouter

logger = logging.getLogger(__name__)


class EdgeCloudRouter(LLMRouter):
    """边云协同路由器：按任务复杂度路由到边缘或云端模型。

    Usage::

        router = EdgeCloudRouter(
            edge_model="qwen2.5:7b",
            cloud_model="deepseek-chat",
        )
        response = await router.chat(messages=[...], complexity="high")
    """

    def __init__(
        self,
        edge_provider: str = "ollama",
        edge_model: str = "qwen2.5:7b",
        cloud_provider: str = "deepseek",
        cloud_model: str = "deepseek-chat",
        complexity_threshold: int = 100,
    ) -> None:
        super().__init__()
        self.edge_provider = edge_provider
        self.edge_model = edge_model
        self.cloud_provider = cloud_provider
        self.cloud_model = cloud_model
        self.complexity_threshold = complexity_threshold

    def assess_complexity(self, messages: list[dict[str, Any]]) -> str:
        """评估任务复杂度：low / medium / high。"""
        total_len = sum(len(m.get("content", "")) for m in messages)
        tool_count = sum(1 for m in messages if "tool" in m.get("role", ""))
        if total_len < self.complexity_threshold and tool_count == 0:
            return "low"
        if total_len > 1000 or tool_count > 3:
            return "high"
        return "medium"

    def select_route(self, complexity: str) -> tuple[str, str]:
        """根据复杂度选择路由。"""
        if complexity == "low":
            return self.edge_provider, self.edge_model
        return self.cloud_provider, self.cloud_model

    def route_chat(
        self,
        messages: list[dict[str, Any]],
        complexity: str | None = None,
    ) -> dict[str, Any]:
        """路由聊天请求。"""
        if complexity is None:
            complexity = self.assess_complexity(messages)
        provider, model = self.select_route(complexity)
        logger.info("Routed to %s/%s (complexity=%s)", provider, model, complexity)
        return {"provider": provider, "model": model, "complexity": complexity}


__all__ = ["EdgeCloudRouter"]
