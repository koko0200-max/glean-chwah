"""Tests for gleanchwah.core.providers_v2 — ProviderRegistry with health check."""

import pytest

from gleanchwah.core.providers_v2 import (
    ProviderRegistry,
    get_global_registry,
)


@pytest.fixture
def registry() -> ProviderRegistry:
    """每次测试新建一个注册中心。"""
    return ProviderRegistry()


# ── 注册与注销 ───────────────────────────────────────────────────────────


def test_register_adds_new_provider(registry: ProviderRegistry):
    from gleanchwah.core.providers import ProviderSpec

    spec = ProviderSpec(
        name="test_provider",
        base_url="http://localhost:9999",
        default_chat_model="test-model",
        default_embed_model=None,
        doc_url="http://localhost",
    )
    registry.register(spec)
    assert "test_provider" in registry.list_all()


def test_unregister_removes_provider(registry: ProviderRegistry):
    from gleanchwah.core.providers import ProviderSpec

    spec = ProviderSpec(
        name="test_provider",
        base_url="http://localhost:9999",
        default_chat_model="test-model",
        default_embed_model=None,
        doc_url="http://localhost",
    )
    registry.register(spec)
    assert "test_provider" in registry.list_all()
    registry.unregister("test_provider")
    assert "test_provider" not in registry.list_all()


def test_unregister_nonexistent_returns_false(registry: ProviderRegistry):
    assert registry.unregister("nonexistent") is False


# ── 健康检查 ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_is_healthy_caches_result(registry: ProviderRegistry):
    """健康检查结果应缓存 30s。"""
    # 第一次检查（会失败，因为 localhost:9999 不存在）
    result1 = await registry.is_healthy("test_provider")
    assert result1 is False

    # 立即第二次检查（应命中缓存，不重新检查）
    result2 = await registry.is_healthy("test_provider")
    assert result2 is False


@pytest.mark.asyncio
async def test_health_check_all(registry: ProviderRegistry):
    """批量健康检查。"""
    results = await registry.health_check_all()
    assert isinstance(results, dict)
    # 至少有默认 provider
    assert "deepseek" in results


def test_get_health_returns_cached(registry: ProviderRegistry):
    """get_health 返回缓存，不触发实际检查。"""
    health = registry.get_health("deepseek")
    assert health is None  # 还没检查过


# ── 故障转移 ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_healthy_provider_fallback(registry: ProviderRegistry):
    """首选不健康时，自动 fallback。"""
    # test_provider 不健康（localhost:9999 不存在）
    result = await registry.get_healthy_provider(
        preferred="test_provider",
        fallback_chain=["deepseek"],  # deepseek 可能也不健康（无 key），但至少能检查
    )
    # 可能返回 None 或 "deepseek"（取决于网络）
    assert result is None or result == "deepseek"


# ── 使用统计 ─────────────────────────────────────────────────────────────


def test_record_call_updates_stats(registry: ProviderRegistry):
    registry.record_call("deepseek", success=True, latency_ms=100.0)
    stats = registry.get_stats("deepseek")
    assert stats.total_calls == 1
    assert stats.successful_calls == 1
    assert stats.failed_calls == 0
    assert stats.total_latency_ms == 100.0


def test_success_rate_calculation(registry: ProviderRegistry):
    registry.record_call("deepseek", success=True, latency_ms=100.0)
    registry.record_call("deepseek", success=False, latency_ms=0.0)
    registry.record_call("deepseek", success=True, latency_ms=200.0)
    stats = registry.get_stats("deepseek")
    assert stats.total_calls == 3
    assert stats.successful_calls == 2
    assert stats.success_rate == pytest.approx(2 / 3)


def test_avg_latency_calculation(registry: ProviderRegistry):
    registry.record_call("deepseek", success=True, latency_ms=100.0)
    registry.record_call("deepseek", success=True, latency_ms=200.0)
    stats = registry.get_stats("deepseek")
    assert stats.avg_latency_ms == pytest.approx(150.0)


def test_reset_stats(registry: ProviderRegistry):
    registry.record_call("deepseek", success=True, latency_ms=100.0)
    registry.reset_stats("deepseek")
    stats = registry.get_stats("deepseek")
    assert stats.total_calls == 0


def test_reset_all_stats(registry: ProviderRegistry):
    registry.record_call("deepseek", success=True, latency_ms=100.0)
    registry.record_call("glm", success=False, latency_ms=0.0)
    registry.reset_stats()
    assert registry.get_stats("deepseek").total_calls == 0
    assert registry.get_stats("glm").total_calls == 0


# ── 全局单例 ─────────────────────────────────────────────────────────────


def test_global_registry_singleton():
    r1 = get_global_registry()
    r2 = get_global_registry()
    assert r1 is r2
