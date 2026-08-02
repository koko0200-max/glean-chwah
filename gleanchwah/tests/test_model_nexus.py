"""test_model_nexus — Model Nexus 统一模型配置中心测试。"""

from __future__ import annotations

from pathlib import Path

from gleanchwah.core.model_nexus import (
    TASK_TYPES,
    ModelNexus,
)


class TestResolve:
    def test_default_chat(self) -> None:
        nexus = ModelNexus()
        provider, model = nexus.resolve("chat")
        assert provider == "deepseek"
        assert "deepseek" in model

    def test_embed_routes_to_openai(self) -> None:
        nexus = ModelNexus()
        provider, model = nexus.resolve("embed")
        assert provider == "openai"
        assert "embedding" in model

    def test_code_routes_to_deepseek(self) -> None:
        nexus = ModelNexus()
        provider, model = nexus.resolve("code")
        assert provider == "deepseek"

    def test_explicit_route_override(self) -> None:
        nexus = ModelNexus()
        nexus.add_route("code", "openai", "gpt-4o", priority=10)
        provider, model = nexus.resolve("code")
        assert provider == "openai"
        assert model == "gpt-4o"

    def test_remove_routes(self) -> None:
        nexus = ModelNexus()
        nexus.add_route("code", "openai", "gpt-4o")
        assert nexus.remove_routes("code") == 1
        provider, _ = nexus.resolve("code")
        assert provider == "deepseek"


class TestHealth:
    def test_check_health_no_factory(self) -> None:
        nexus = ModelNexus()
        health = nexus.check_health("deepseek")
        assert health.name == "deepseek"
        assert health.available is True

    def test_check_health_unknown_provider(self) -> None:
        nexus = ModelNexus()
        health = nexus.check_health("no-such-provider")
        assert health.available is False

    def test_check_all_health(self) -> None:
        nexus = ModelNexus()
        results = nexus.check_all_health()
        assert "deepseek" in results
        assert "openai" in results
        assert len(results) >= 10


class TestUsage:
    def test_record_and_stats(self) -> None:
        nexus = ModelNexus()
        nexus.record_usage("deepseek", tokens=100)
        nexus.record_usage("deepseek", tokens=200, error=True)
        nexus.record_usage("openai", tokens=50)

        stats = nexus.usage_stats()
        assert stats["deepseek"].total_calls == 2
        assert stats["deepseek"].total_tokens == 300
        assert stats["deepseek"].total_errors == 1
        assert stats["openai"].total_calls == 1


class TestConfig:
    def test_config_roundtrip(self, tmp_path: Path) -> None:
        nexus = ModelNexus()
        nexus.add_route("code", "openai", "gpt-4o", priority=5)
        nexus.record_usage("deepseek", tokens=42)

        config_file = tmp_path / "nexus.json"
        nexus.save(config_file)

        nexus2 = ModelNexus()
        nexus2.load(config_file)

        provider, model = nexus2.resolve("code")
        assert provider == "openai"
        assert model == "gpt-4o"

        stats = nexus2.usage_stats()
        assert stats["deepseek"].total_tokens == 42

    def test_load_nonexistent(self, tmp_path: Path) -> None:
        nexus = ModelNexus()
        nexus.load(tmp_path / "no-such.json")
        provider, _ = nexus.resolve("chat")
        assert provider == "deepseek"


class TestProviderInfo:
    def test_list_available_providers(self) -> None:
        nexus = ModelNexus()
        providers = nexus.list_available_providers()
        assert len(providers) >= 10
        names = [p["name"] for p in providers]
        assert "deepseek" in names
        assert "openai" in names
        assert "glm" in names

    def test_get_provider_spec(self) -> None:
        nexus = ModelNexus()
        spec = nexus.get_provider_spec("deepseek")
        assert spec.name == "deepseek"
        assert "deepseek" in spec.default_chat_model


class TestTaskTypes:
    def test_all_task_types_resolvable(self) -> None:
        nexus = ModelNexus()
        for task_type in TASK_TYPES:
            provider, model = nexus.resolve(task_type)
            assert provider != ""
            assert model != ""
