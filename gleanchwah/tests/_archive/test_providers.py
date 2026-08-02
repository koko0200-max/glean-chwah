"""Tests for gleanchwah.core.providers — BYO Provider Registry."""

import pytest
from gleanchwah.core.providers import (
    DEFAULT_PROVIDERS,
    build_base_url_map,
    get_default_chat_model,
    get_provider,
    list_providers,
)


def test_required_providers_exist():
    """所有 P0 必须 provider 都已注册。"""
    required = {"deepseek", "openai", "ollama", "glm", "kimi", "qwen", "grok", "mistral"}
    assert required.issubset(DEFAULT_PROVIDERS.keys()), (
        f"Missing: {required - DEFAULT_PROVIDERS.keys()}"
    )


def test_get_provider_known():
    glm = get_provider("glm")
    assert glm.base_url == "https://open.bigmodel.cn/api/paas/v4"
    assert glm.default_chat_model == "glm-4.5"


def test_get_provider_unknown_raises_keyerror():
    with pytest.raises(KeyError, match="Unknown provider"):
        get_provider("nonexistent")


def test_get_provider_error_lists_available():
    try:
        get_provider("nope")
    except KeyError as e:
        msg = str(e)
        assert "glm" in msg
        assert "kimi" in msg


def test_provider_metadata_complete():
    for name, spec in DEFAULT_PROVIDERS.items():
        assert spec.name == name, f"{name}: name mismatch"
        # mock 允许 base_url 为空
        assert spec.base_url.startswith(("http://", "https://", "")), (
            f"{name}: bad base_url {spec.base_url!r}"
        )
        assert spec.default_chat_model, f"{name}: missing default_chat_model"
        assert spec.doc_url.startswith("http"), f"{name}: bad doc_url"


def test_ollama_requires_no_api_key():
    ollama = get_provider("ollama")
    assert ollama.requires_api_key is False


def test_kimi_does_not_support_function_calling():
    """Kimi moonshot-v1 系列当前不支持原生 function calling（2026-07）。"""
    kimi = get_provider("kimi")
    assert kimi.supports_function_calling is False


def test_build_base_url_map_matches_factory():
    """DEFAULT_BASE_URLS 在 models.py 中应使用 build_base_url_map()。"""
    urls = build_base_url_map()
    assert len(urls) == len(DEFAULT_PROVIDERS)
    assert urls["glm"] == "https://open.bigmodel.cn/api/paas/v4"
    assert urls["kimi"] == "https://api.moonshot.cn/v1"
    assert urls["qwen"] == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert urls["grok"] == "https://api.x.ai/v1"
    assert urls["mistral"] == "https://api.mistral.ai/v1"


def test_list_providers_sorted():
    providers = list_providers()
    assert providers == sorted(providers)
    assert "deepseek" in providers
    assert "glm" in providers


def test_get_default_chat_model_known():
    assert get_default_chat_model("glm") == "glm-4.5"
    assert get_default_chat_model("deepseek") == "deepseek-v4-flash"


def test_get_default_chat_model_unknown_fallback():
    """未知 provider 返回通用 default（不抛异常）。"""
    assert get_default_chat_model("nonexistent") == "default"
