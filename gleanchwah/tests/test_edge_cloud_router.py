"""EdgeCloudRouter 测试 — A5 边云路由。"""

from __future__ import annotations

from gleanchwah.core.edge_cloud_router import EdgeCloudRouter


class TestEdgeCloudRouter:
    def test_assess_complexity_low(self):
        router = EdgeCloudRouter()
        messages = [{"role": "user", "content": "hi"}]
        assert router.assess_complexity(messages) == "low"

    def test_assess_complexity_high_long(self):
        router = EdgeCloudRouter()
        messages = [{"role": "user", "content": "x" * 1200}]
        assert router.assess_complexity(messages) == "high"

    def test_assess_complexity_high_tools(self):
        router = EdgeCloudRouter()
        messages = [
            {"role": "user", "content": "do something"},
            {"role": "tool", "content": "result1"},
            {"role": "tool", "content": "result2"},
            {"role": "tool", "content": "result3"},
            {"role": "tool", "content": "result4"},
        ]
        assert router.assess_complexity(messages) == "high"

    def test_assess_complexity_medium(self):
        router = EdgeCloudRouter()
        messages = [{"role": "user", "content": "x" * 200}]
        assert router.assess_complexity(messages) == "medium"

    def test_select_route_low(self):
        router = EdgeCloudRouter(edge_provider="ollama", edge_model="qwen2.5:7b")
        provider, model = router.select_route("low")
        assert provider == "ollama"
        assert model == "qwen2.5:7b"

    def test_select_route_high(self):
        router = EdgeCloudRouter(cloud_provider="deepseek", cloud_model="deepseek-chat")
        provider, model = router.select_route("high")
        assert provider == "deepseek"
        assert model == "deepseek-chat"

    def test_route_chat_auto_complexity(self):
        router = EdgeCloudRouter()
        result = router.route_chat(messages=[{"role": "user", "content": "hi"}])
        assert result["complexity"] == "low"
        assert result["provider"] == "ollama"

    def test_route_chat_explicit_complexity(self):
        router = EdgeCloudRouter()
        result = router.route_chat(
            messages=[{"role": "user", "content": "complex query"}],
            complexity="high",
        )
        assert result["complexity"] == "high"
        assert result["provider"] == "deepseek"
