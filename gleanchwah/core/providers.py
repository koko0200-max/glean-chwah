"""LLM Provider Registry — extensible BYO-model configuration.

All providers follow OpenAI-compatible chat/completions + embeddings protocol.
This registry centralizes provider metadata (base URL, default models, docs)
so new providers can be added without touching ModelFactory internals.

P0 2026-07-28: 新增 glm/kimi/qwen/grok/mistral 5 个 BYO Provider.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderSpec:
    """Metadata for an LLM provider.

    Attributes:
        name: Provider key used in config (e.g. ``"glm"``, ``"kimi"``).
        base_url: API root URL. No trailing slash. Empty string for ``mock``.
        default_chat_model: Default chat model identifier.
        default_embed_model: Default embedding model identifier, or None.
        doc_url: Official API documentation URL.
        requires_api_key: Whether API key is required for this provider.
        supports_function_calling: Whether native tool/function calling works.
    """

    name: str
    base_url: str
    default_chat_model: str
    default_embed_model: str | None
    doc_url: str
    requires_api_key: bool = True
    supports_function_calling: bool = True


# All providers follow OpenAI-compatible chat/completions + embeddings protocol.
DEFAULT_PROVIDERS: dict[str, ProviderSpec] = {
    # ── 既有 provider ────────────────────────────────────────────────────
    "deepseek": ProviderSpec(
        name="deepseek",
        base_url="https://api.deepseek.com",
        default_chat_model="deepseek-v4-flash",
        default_embed_model=None,
        doc_url="https://platform.deepseek.com/docs",
    ),
    "openai": ProviderSpec(
        name="openai",
        base_url="https://api.openai.com/v1",
        default_chat_model="gpt-4o",
        default_embed_model="text-embedding-3-small",
        doc_url="https://platform.openai.com/docs",
    ),
    "ollama": ProviderSpec(
        name="ollama",
        base_url="http://localhost:11434",
        default_chat_model="llama3",
        default_embed_model=None,
        doc_url="https://ollama.com",
        requires_api_key=False,
    ),
    "local": ProviderSpec(
        name="local",
        base_url="http://127.0.0.1:8399/v1",
        default_chat_model="Qwen3-4B-Q4_K_M",
        default_embed_model=None,
        doc_url="http://localhost",
        requires_api_key=False,
    ),
    # ── P0 新增 BYO Provider ─────────────────────────────────────────────
    "glm": ProviderSpec(
        name="glm",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        default_chat_model="glm-4.5",
        default_embed_model="embedding-2",
        doc_url="https://bigmodel.cn/dev/api",
    ),
    "kimi": ProviderSpec(
        name="kimi",
        base_url="https://api.moonshot.cn/v1",
        default_chat_model="moonshot-v1-128k",
        default_embed_model=None,
        doc_url="https://platform.moonshot.cn/docs",
        # moonshot-v1 系列当前不支持原生 function calling（2026-07）
        supports_function_calling=False,
    ),
    "qwen": ProviderSpec(
        name="qwen",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        default_chat_model="qwen-plus",
        default_embed_model="text-embedding-v3",
        doc_url="https://help.aliyun.com/zh/model-studio",
    ),
    "grok": ProviderSpec(
        name="grok",
        base_url="https://api.x.ai/v1",
        default_chat_model="grok-3",
        default_embed_model=None,
        doc_url="https://docs.x.ai/docs",
    ),
    "mistral": ProviderSpec(
        name="mistral",
        base_url="https://api.mistral.ai/v1",
        default_chat_model="mistral-large-latest",
        default_embed_model="mistral-embed",
        doc_url="https://docs.mistral.ai",
    ),
    # ── P3-2: 原生扩展 (Anthropic / Google OpenAI 兼容端点) ──────────────
    "claude": ProviderSpec(
        name="claude",
        base_url="https://api.anthropic.com/v1",
        default_chat_model="claude-sonnet-4-20250514",
        default_embed_model=None,
        doc_url="https://docs.anthropic.com/en/api/openai-sdk",
        requires_api_key=True,
        supports_function_calling=True,
    ),
    "gemini": ProviderSpec(
        name="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        default_chat_model="gemini-2.5-pro",
        default_embed_model="text-embedding-004",
        doc_url="https://ai.google.dev/gemini-api/docs/openai",
        requires_api_key=True,
        supports_function_calling=True,
    ),
    "mock": ProviderSpec(
        name="mock",
        base_url="",
        default_chat_model="mock-model",
        default_embed_model="mock-model",
        doc_url="http://localhost",
        requires_api_key=False,
        supports_function_calling=True,
    ),
}


def get_provider(name: str) -> ProviderSpec:
    """Look up provider spec by name.

    Raises:
        KeyError: If the provider is unknown. Message lists available names.
    """
    if name not in DEFAULT_PROVIDERS:
        available = ", ".join(sorted(DEFAULT_PROVIDERS.keys()))
        raise KeyError(f"Unknown provider: {name!r}. Available: {available}")
    return DEFAULT_PROVIDERS[name]


def list_providers() -> list[str]:
    """Return all registered provider names (sorted)."""
    return sorted(DEFAULT_PROVIDERS.keys())


def build_base_url_map() -> dict[str, str]:
    """Build the ``{name: base_url}`` dict expected by ModelFactory.base_urls."""
    return {name: spec.base_url for name, spec in DEFAULT_PROVIDERS.items()}


def get_default_chat_model(provider_name: str) -> str:
    """Return the default chat model for a provider. Falls back to ``"default"``."""
    spec = DEFAULT_PROVIDERS.get(provider_name)
    return spec.default_chat_model if spec else "default"


def register_provider(spec: ProviderSpec) -> None:
    """动态注册新的 Provider（用于插件或本地扩展）。

    Args:
        spec: Provider 元数据
    """
    DEFAULT_PROVIDERS[spec.name] = spec


def unregister_provider(name: str) -> bool:
    """动态注销 Provider，内置 Provider 不可注销。

    Args:
        name: Provider 名称

    Returns:
        是否成功注销
    """
    if name in DEFAULT_PROVIDERS and name in ("mock", "local"):
        return False
    return DEFAULT_PROVIDERS.pop(name, None) is not None


if __name__ == "__main__":  # pragma: no cover
    # 命令行诊断：python -m gleanchwah.core.providers
    from gleanchwah import __version__

    print(f"GleanChwah v{__version__} — Registered LLM Providers ({len(DEFAULT_PROVIDERS)}):\n")
    for name in list_providers():
        spec = DEFAULT_PROVIDERS[name]
        fc = "✓" if spec.supports_function_calling else "✗"
        key = "✓" if spec.requires_api_key else "✗"
        print(f"  {name:12s} {spec.default_chat_model:32s} fn_call={fc} api_key={key}")
