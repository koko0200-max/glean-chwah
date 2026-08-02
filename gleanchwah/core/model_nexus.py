"""Model Nexus — 统一模型配置中心。

融合 EchoBird Model Nexus 设计理念：
1. 配置中心 — 集中管理所有 Provider/模型配置，支持 JSON 导入/导出
2. 模型路由 — 按任务类型 (chat/embed/code/vision) 自动选择最佳模型
3. 健康检查 — 批量检查 Provider 可用性
4. 成本追踪 — 记录各 Provider 使用统计

与现有系统的关系：
- providers.py — Provider 元数据注册表（12 个内置）
- ModelFactory — 运行时调用引擎
- ModelNexus — 配置/路由/监控层（本模块）
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gleanchwah.core.providers import (
    DEFAULT_PROVIDERS,
    ProviderSpec,
    get_provider,
    list_providers,
)

logger = logging.getLogger(__name__)


# ── 任务类型 → 能力偏好 ────────────────────────────────────────────────────

TASK_TYPES = {"chat", "embed", "code", "vision", "reasoning", "fast"}


@dataclass
class ModelRoute:
    """模型路由规则：任务类型 → Provider + 模型。"""

    task_type: str
    provider: str
    model: str
    priority: int = 0  # 越高越优先


@dataclass
class ProviderHealth:
    """Provider 健康状态。"""

    name: str
    available: bool = False
    latency_ms: float = 0.0
    last_check: float = 0.0
    error: str = ""


@dataclass
class UsageRecord:
    """单个 Provider 使用统计。"""

    provider: str
    total_calls: int = 0
    total_tokens: int = 0
    total_errors: int = 0
    last_used: float = 0.0


@dataclass
class NexusConfig:
    """Model Nexus 配置（可序列化为 JSON）。"""

    default_provider: str = "deepseek"
    routes: list[ModelRoute] = field(default_factory=list)
    fallback_chain: list[str] = field(default_factory=lambda: ["deepseek", "openai"])
    provider_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "default_provider": self.default_provider,
            "routes": [
                {
                    "task_type": r.task_type,
                    "provider": r.provider,
                    "model": r.model,
                    "priority": r.priority,
                }
                for r in self.routes
            ],
            "fallback_chain": self.fallback_chain,
            "provider_overrides": self.provider_overrides,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NexusConfig:
        routes = [
            ModelRoute(
                task_type=r.get("task_type", "chat"),
                provider=r.get("provider", "deepseek"),
                model=r.get("model", ""),
                priority=r.get("priority", 0),
            )
            for r in data.get("routes", [])
        ]
        return cls(
            default_provider=data.get("default_provider", "deepseek"),
            routes=routes,
            fallback_chain=data.get("fallback_chain", ["deepseek", "openai"]),
            provider_overrides=data.get("provider_overrides", {}),
        )


# ── ModelNexus ──────────────────────────────────────────────────────────────


class ModelNexus:
    """统一模型配置中心。

    用法::

        nexus = ModelNexus()
        nexus.load("~/.gleanchwah/model_nexus.json")

        # 按任务类型路由
        provider, model = nexus.resolve("code")

        # 批量健康检查
        health = nexus.check_all_health(model_factory)

        # 导出配置
        nexus.save("~/.gleanchwah/model_nexus.json")
    """

    def __init__(self, config: NexusConfig | None = None) -> None:
        self.config = config or self._default_config()
        self._health: dict[str, ProviderHealth] = {}
        self._usage: dict[str, UsageRecord] = {}
        # P1 修复：保护 _usage/_health 并发读写
        self._lock = threading.RLock()

    # ── 路由 ───────────────────────────────────────────────────────────────

    def resolve(self, task_type: str = "chat") -> tuple[str, str]:
        """按任务类型解析最佳 Provider + 模型。

        Args:
            task_type: 任务类型 (chat/embed/code/vision/reasoning/fast)

        Returns:
            (provider_name, model_name)
        """
        # 1) 查找显式路由规则
        matching = [r for r in self.config.routes if r.task_type == task_type]
        if matching:
            best = max(matching, key=lambda r: r.priority)
            return best.provider, best.model

        # 2) 按任务类型启发式选择
        provider = self._heuristic_provider(task_type)
        spec = DEFAULT_PROVIDERS.get(provider)
        if spec is None:
            provider = self.config.default_provider
            spec = DEFAULT_PROVIDERS.get(provider)
        if spec is None:
            return "deepseek", "deepseek-v4-flash"

        # 3) 确定模型
        if task_type == "embed":
            model = spec.default_embed_model or "text-embedding-3-small"
        else:
            model = spec.default_chat_model

        return provider, model

    def add_route(self, task_type: str, provider: str, model: str, priority: int = 0) -> None:
        """添加路由规则。"""
        self.config.routes.append(
            ModelRoute(task_type=task_type, provider=provider, model=model, priority=priority)
        )

    def remove_routes(self, task_type: str) -> int:
        """移除指定任务类型的所有路由规则，返回移除数量。"""
        before = len(self.config.routes)
        self.config.routes = [r for r in self.config.routes if r.task_type != task_type]
        return before - len(self.config.routes)

    # ── 健康检查 ───────────────────────────────────────────────────────────

    def check_health(self, provider: str, model_factory: Any | None = None) -> ProviderHealth:
        """检查单个 Provider 健康状态。"""
        if model_factory is None:
            spec = DEFAULT_PROVIDERS.get(provider)
            available = spec is not None
            return ProviderHealth(
                name=provider,
                available=available,
                last_check=time.time(),
                error="" if available else f"Unknown provider: {provider}",
            )

        start = time.time()
        try:
            available = model_factory.is_available(provider)
            latency = (time.time() - start) * 1000
            health = ProviderHealth(
                name=provider,
                available=available,
                latency_ms=latency,
                last_check=time.time(),
            )
        except Exception as e:
            health = ProviderHealth(
                name=provider,
                available=False,
                latency_ms=(time.time() - start) * 1000,
                last_check=time.time(),
                error=str(e),
            )
        with self._lock:
            self._health[provider] = health
        return health

    def check_all_health(self, model_factory: Any | None = None) -> dict[str, ProviderHealth]:
        """批量检查所有已注册 Provider。"""
        results = {}
        for name in list_providers():
            results[name] = self.check_health(name, model_factory)
        return results

    async def check_all_health_async(
        self, model_factory: Any | None = None
    ) -> dict[str, ProviderHealth]:
        """P2 修复：异步并发批量健康检查。

        对于有异步 is_available 方法的 model_factory，并发执行显著提速。
        """
        providers = list_providers()

        async def _check_one(name: str) -> tuple[str, ProviderHealth]:
            if model_factory is None or not hasattr(model_factory, "ais_available"):
                return name, self.check_health(name, model_factory)
            start = time.time()
            try:
                available = await model_factory.ais_available(name)
                latency = (time.time() - start) * 1000
                health = ProviderHealth(
                    name=name,
                    available=available,
                    latency_ms=latency,
                    last_check=time.time(),
                )
            except Exception as e:
                health = ProviderHealth(
                    name=name,
                    available=False,
                    latency_ms=(time.time() - start) * 1000,
                    last_check=time.time(),
                    error=str(e),
                )
            with self._lock:
                self._health[name] = health
            return name, health

        pairs = await asyncio.gather(*[_check_one(n) for n in providers])
        return dict(pairs)

    # ── 使用统计 ───────────────────────────────────────────────────────────

    def record_usage(self, provider: str, tokens: int = 0, error: bool = False) -> None:
        """记录一次模型调用。"""
        with self._lock:
            rec = self._usage.setdefault(provider, UsageRecord(provider=provider))
            rec.total_calls += 1
            rec.total_tokens += tokens
            if error:
                rec.total_errors += 1
            rec.last_used = time.time()

    def usage_stats(self) -> dict[str, UsageRecord]:
        """返回所有 Provider 使用统计。"""
        with self._lock:
            return dict(self._usage)

    # ── 配置导入/导出 ─────────────────────────────────────────────────────

    def save(self, path: str | Path) -> None:
        """保存配置到 JSON 文件。"""
        p = Path(path)
        p.expanduser().parent.mkdir(parents=True, exist_ok=True)
        data = self.config.to_dict()
        with self._lock:
            data["_usage"] = {
                k: {
                    "total_calls": v.total_calls,
                    "total_tokens": v.total_tokens,
                    "total_errors": v.total_errors,
                }
                for k, v in self._usage.items()
            }
        # P2 修复：原子写入
        tmp = p.with_suffix(p.suffix + ".tmp")
        try:
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            import os

            os.replace(tmp, p)
        except Exception as _exc:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
            raise

    def load(self, path: str | Path) -> None:
        """从 JSON 文件加载配置。

        P1 修复：区分错误类型
        - FileNotFoundError：静默（首次运行常见）
        - json.JSONDecodeError：警告（格式损坏）
        - OSError：警告（权限/磁盘）
        - 其他：警告（未知错误）
        """
        p = Path(path).expanduser()
        if not p.exists():
            logger.debug("Model Nexus 配置文件不存在: %s", p)
            return
        try:
            text = p.read_text(encoding="utf-8")
        except OSError as e:
            logger.warning("读取 Model Nexus 配置失败 %s: %s", p, e)
            return
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            logger.warning("Model Nexus 配置 JSON 解析失败 %s: %s", p, e)
            return
        try:
            self.config = NexusConfig.from_dict(data)
            # 加载使用统计
            with self._lock:
                for name, stats in data.get("_usage", {}).items():
                    rec = UsageRecord(provider=name)
                    rec.total_calls = stats.get("total_calls", 0)
                    rec.total_tokens = stats.get("total_tokens", 0)
                    rec.total_errors = stats.get("total_errors", 0)
                    self._usage[name] = rec
        except Exception as e:
            logger.warning("Model Nexus 配置解析失败 %s: %s", p, e)

    # ── Provider 信息 ─────────────────────────────────────────────────────

    def list_available_providers(self, available_only: bool = False) -> list[dict[str, Any]]:
        """列出所有可用 Provider 及其元数据。

        Args:
            available_only: 仅返回健康检查通过的 Provider。
        """
        result = []
        with self._lock:
            health_snapshot = dict(self._health)
        for name in list_providers():
            spec = DEFAULT_PROVIDERS[name]
            health = health_snapshot.get(name)
            available = health.available if health else None
            if available_only and available is not True:
                continue
            result.append(
                {
                    "name": name,
                    "base_url": spec.base_url,
                    "default_chat_model": spec.default_chat_model,
                    "default_embed_model": spec.default_embed_model,
                    "supports_fc": spec.supports_function_calling,
                    "requires_api_key": spec.requires_api_key,
                    "available": available,
                    "latency_ms": health.latency_ms if health else None,
                }
            )
        return result

    def get_provider_spec(self, name: str) -> ProviderSpec:
        """获取 Provider 元数据。"""
        return get_provider(name)

    # ── 内部 ───────────────────────────────────────────────────────────────

    def _heuristic_provider(self, task_type: str) -> str:
        """Pick a provider heuristically by task type.

        P1 修复：注释英文化，与项目英文代码风格保持一致。
        """
        preferences = {
            "embed": "openai",  # OpenAI embedding: best quality
            "code": "deepseek",  # DeepSeek: strong code generation
            "vision": "openai",  # GPT-4o: native vision support
            "reasoning": "deepseek",  # DeepSeek: strong reasoning
            "fast": "deepseek",  # DeepSeek: low latency
            "chat": self.config.default_provider,
        }
        provider = preferences.get(task_type, self.config.default_provider)

        # 检查是否有 override
        override = self.config.provider_overrides.get(provider, {})
        if override.get("disabled"):
            # 回退到 fallback chain
            for fb in self.config.fallback_chain:
                if not self.config.provider_overrides.get(fb, {}).get("disabled"):
                    return fb
        return provider

    @staticmethod
    def _default_config() -> NexusConfig:
        """生成默认配置（含常见任务路由）。"""
        return NexusConfig(
            default_provider="deepseek",
            routes=[],
            fallback_chain=["deepseek", "openai", "glm", "ollama"],
        )
