"""LLM Provider Registry v2 — 修正版（单例加锁 + 健康检查区分 provider 类型）.

修正点（v1 → v2）：
  1. 单例模式加锁（v1 缺锁，多线程下可能创建多个实例）
  2. 健康检查区分 provider 类型（v1 所有 provider 都检查 /models，Ollama 没有这个端点）
  3. 精简代码
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from dataclasses import dataclass

from gleanchwah.core.providers import (
    DEFAULT_PROVIDERS,
    ProviderSpec,
)
from gleanchwah.core.providers import (
    get_provider as _get_provider_v1,
)

logger = logging.getLogger(__name__)


@dataclass
class ProviderHealth:
    """单个 provider 的健康状态。"""

    name: str
    is_healthy: bool
    last_checked_at: float
    latency_ms: float = 0.0
    error_message: str = ""
    consecutive_failures: int = 0


@dataclass
class ProviderStats:
    """单个 provider 的使用统计。"""

    name: str
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    total_latency_ms: float = 0.0
    last_used_at: float = 0.0

    @property
    def success_rate(self) -> float:
        return self.successful_calls / self.total_calls if self.total_calls else 0.0

    @property
    def avg_latency_ms(self) -> float:
        return self.total_latency_ms / self.successful_calls if self.successful_calls else 0.0


class ProviderRegistry:
    """Provider 注册中心（修正版）。"""

    HEALTH_CHECK_TTL = 30.0
    HEALTH_CHECK_TIMEOUT = 5.0

    def __init__(self):
        self._providers: dict[str, ProviderSpec] = dict(DEFAULT_PROVIDERS)
        self._health_cache: dict[str, ProviderHealth] = {}
        self._stats: dict[str, ProviderStats] = {
            name: ProviderStats(name=name) for name in self._providers
        }

    # ── 注册 ──────────────────────────────────────────────────────────────

    def register(self, spec: ProviderSpec) -> None:
        """动态注册 provider。"""
        self._providers[spec.name] = spec
        if spec.name not in self._stats:
            self._stats[spec.name] = ProviderStats(name=spec.name)
        logger.info("Registered provider: %s (%s)", spec.name, spec.base_url)

    def unregister(self, name: str) -> bool:
        """注销 provider。"""
        if name not in self._providers:
            return False
        del self._providers[name]
        self._health_cache.pop(name, None)
        self._stats.pop(name, None)
        return True

    def get(self, name: str) -> ProviderSpec:
        """获取 provider spec。"""
        return _get_provider_v1(name)

    def list_all(self) -> list[str]:
        """列出所有 provider 名。"""
        return sorted(self._providers.keys())

    # ── 健康检查（修正：区分 provider 类型） ──────────────────────────────

    async def is_healthy(self, name: str, force_refresh: bool = False) -> bool:
        """检查 provider 是否健康（带 30s 缓存）。"""
        if name not in self._providers:
            return False

        cached = self._health_cache.get(name)
        if cached and not force_refresh:
            age = time.monotonic() - cached.last_checked_at
            if age < self.HEALTH_CHECK_TTL:
                return cached.is_healthy

        spec = self._providers[name]
        health = await self._check_health(spec)
        self._health_cache[name] = health
        return health.is_healthy

    async def _check_health(self, spec: ProviderSpec) -> ProviderHealth:
        """实际执行健康检查（修正：区分 provider 类型）。"""
        start = time.monotonic()
        try:
            import httpx

            # 修正：区分 provider 类型，选择不同的健康检查端点
            if spec.name == "ollama":
                # Ollama 用 /api/tags 检查
                url = f"{spec.base_url.rstrip('/')}/api/tags"
            elif spec.name == "local":
                # 本地 llama.cpp server 用 /v1/models
                url = f"{spec.base_url.rstrip('/')}/models"
            else:
                # OpenAI 兼容协议用 /models
                url = f"{spec.base_url.rstrip('/')}/models"

            headers: dict[str, str] = {}
            async with httpx.AsyncClient(
                timeout=self.HEALTH_CHECK_TIMEOUT,
            ) as client:
                resp = await client.get(url, headers=headers)
                # 200 或 401 都算可达（401 说明端点存在，只是需要 key）
                is_healthy = resp.status_code in (200, 401, 403)
                latency_ms = (time.monotonic() - start) * 1000
                return ProviderHealth(
                    name=spec.name,
                    is_healthy=is_healthy,
                    last_checked_at=time.monotonic(),
                    latency_ms=latency_ms,
                    error_message="" if is_healthy else f"HTTP {resp.status_code}",
                    consecutive_failures=0 if is_healthy else 1,
                )
        except Exception as e:
            latency_ms = (time.monotonic() - start) * 1000
            prev = self._health_cache.get(spec.name)
            failures = (prev.consecutive_failures + 1) if prev else 1
            return ProviderHealth(
                name=spec.name,
                is_healthy=False,
                last_checked_at=time.monotonic(),
                latency_ms=latency_ms,
                error_message=str(e),
                consecutive_failures=failures,
            )

    async def health_check_all(self, force_refresh: bool = False) -> dict[str, bool]:
        """批量健康检查所有 provider。"""
        tasks = [self.is_healthy(name, force_refresh) for name in self._providers]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return {
            name: (r if isinstance(r, bool) else False)
            for name, r in zip(self._providers.keys(), results, strict=False)
        }

    def get_health(self, name: str) -> ProviderHealth | None:
        """获取缓存的健康状态。"""
        return self._health_cache.get(name)

    # ── 故障转移 ──────────────────────────────────────────────────────────

    async def get_healthy_provider(
        self,
        preferred: str,
        fallback_chain: list[str] | None = None,
    ) -> str | None:
        """按优先级返回第一个健康的 provider。"""
        if await self.is_healthy(preferred):
            return preferred

        chain = fallback_chain or [
            n
            for n in ["openai", "deepseek", "glm", "kimi", "qwen", "ollama"]
            if n != preferred and n in self._providers
        ]
        for name in chain:
            if await self.is_healthy(name):
                logger.info("Failover: %s → %s (preferred unhealthy)", preferred, name)
                return name
        return None

    # ── 使用统计 ──────────────────────────────────────────────────────────

    def record_call(self, name: str, success: bool, latency_ms: float) -> None:
        """记录一次 provider 调用。"""
        if name not in self._stats:
            self._stats[name] = ProviderStats(name=name)
        stats = self._stats[name]
        stats.total_calls += 1
        if success:
            stats.successful_calls += 1
            stats.total_latency_ms += latency_ms
        else:
            stats.failed_calls += 1
        stats.last_used_at = time.monotonic()

    def get_stats(self, name: str) -> ProviderStats:
        """获取 provider 的使用统计。"""
        return self._stats.get(name, ProviderStats(name=name))

    def get_all_stats(self) -> dict[str, ProviderStats]:
        """获取所有 provider 的使用统计。"""
        return dict(self._stats)

    def reset_stats(self, name: str | None = None) -> None:
        """重置统计。"""
        if name is None:
            self._stats = {n: ProviderStats(name=n) for n in self._providers}
        elif name in self._stats:
            self._stats[name] = ProviderStats(name=name)


# ── 全局单例（修正：加锁） ─────────────────────────────────────────────

_GLOBAL_REGISTRY: ProviderRegistry | None = None
_GLOBAL_REGISTRY_LOCK = threading.Lock()


def get_global_registry() -> ProviderRegistry:
    """获取全局 ProviderRegistry 单例（修正：加锁保护）。"""
    global _GLOBAL_REGISTRY
    if _GLOBAL_REGISTRY is None:
        with _GLOBAL_REGISTRY_LOCK:
            # Double-check locking
            if _GLOBAL_REGISTRY is None:
                _GLOBAL_REGISTRY = ProviderRegistry()
    return _GLOBAL_REGISTRY
