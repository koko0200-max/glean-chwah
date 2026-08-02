"""测试 gleanchwah.i18n.manager — 国际化翻译引擎。"""

from __future__ import annotations

import pytest

from gleanchwah.i18n.manager import (
    I18nManager,
    _,
    _detect_lang,
    _normalise,
    get_lang,
    set_lang,
)


@pytest.fixture
def i18n():
    """创建 I18nManager 实例（单例，但每次重置状态）。"""
    mgr = I18nManager()
    mgr.set_lang("zh_CN")
    mgr._bundles.clear()
    return mgr


# ── 初始化 ────────────────────────────────────────────────────────────────


def test_i18n_manager_is_singleton():
    """测试 I18nManager 是单例。"""
    m1 = I18nManager()
    m2 = I18nManager()
    assert m1 is m2


def test_default_lang_is_en_us(i18n):
    """测试默认语言。"""
    mgr = I18nManager()
    assert mgr.lang == "zh_CN"  # 最后一次 set_lang 结果
    mgr.set_lang("en_US")
    assert mgr.lang == "en_US"


# ── 语言切换 ──────────────────────────────────────────────────────────────


def test_set_lang_zh_cn(i18n):
    """测试切换到中文。"""
    i18n.set_lang("zh_CN")
    assert i18n.lang == "zh_CN"


def test_set_lang_en_us(i18n):
    """测试切换到英文。"""
    i18n.set_lang("en_US")
    assert i18n.lang == "en_US"


def test_set_lang_unsupported_falls_back(i18n):
    """测试不支持的 locale 回退。"""
    i18n.set_lang("ja_JP")
    assert i18n.lang == "en_US"


# ── 翻译 ──────────────────────────────────────────────────────────────────


def test_t_returns_key_when_not_found(i18n):
    """测试翻译 key 不存在时返回 key 本身。"""
    result = i18n.t("nonexistent.key")
    assert result == "nonexistent.key"


def test_t_with_interpolation(i18n):
    """测试带插值的翻译。"""
    # 手动设置测试 bundle
    i18n._bundles["zh_CN"] = {"greeting": "你好，{name}！"}
    result = i18n.t("greeting", name="世界")
    assert result == "你好，世界！"


def test_t_falls_back_to_en(i18n):
    """测试中文缺失时回退到英文。"""
    i18n.set_lang("zh_CN")
    i18n._bundles["zh_CN"] = {}
    i18n._bundles["en_US"] = {"hello": "Hello, {name}!"}
    result = i18n.t("hello", name="World")
    assert result == "Hello, World!"


def test_t_missing_interpolation_key(i18n):
    """测试插值 key 缺失时返回原始模板。"""
    i18n._bundles["zh_CN"] = {"msg": "你好 {name}"}
    result = i18n.t("msg")  # 缺少 name
    assert "name" in result  # 返回原始模板


# ── reload ────────────────────────────────────────────────────────────────


def test_reload_clears_cache(i18n):
    """测试 reload 清除缓存。"""
    i18n._bundles["zh_CN"] = {"key": "value"}
    assert len(i18n._bundles) > 0
    i18n.reload()
    assert len(i18n._bundles) == 0


# ── 模块级快捷方式 ────────────────────────────────────────────────────────


def test_module_level_t():
    """测试模块级 _ 和 t 快捷方式。"""
    # 重置状态
    I18nManager._instance = None
    mgr = I18nManager()
    mgr._bundles.clear()
    mgr.set_lang("zh_CN")
    mgr._bundles["zh_CN"] = {"welcome": "欢迎使用 GleanChwah"}

    result = _("welcome")
    assert result == "欢迎使用 GleanChwah"


def test_module_level_set_lang():
    """测试模块级 set_lang。"""
    I18nManager._instance = None
    set_lang("en_US")
    assert get_lang() == "en_US"


def test_module_level_get_lang():
    """测试模块级 get_lang。"""
    I18nManager._instance = None
    mgr = I18nManager()
    mgr.set_lang("zh_CN")
    assert get_lang() == "zh_CN"


# ── _normalise ────────────────────────────────────────────────────────────


def test_normalise_zh_variants():
    """测试中文变体标准化。"""
    assert _normalise("zh") == "zh_CN"
    assert _normalise("zh_CN") == "zh_CN"
    assert _normalise("zh-Hans") == "zh_CN"
    assert _normalise("chinese") == "zh_CN"
    assert _normalise("cn") == "zh_CN"


def test_normalise_en_variants():
    """测试英文变体标准化。"""
    assert _normalise("en") == "en_US"
    assert _normalise("en_US") == "en_US"
    assert _normalise("english") == "en_US"


def test_normalise_unknown():
    """测试未知语言标准化。"""
    assert _normalise("fr_FR") == "en_US"


# ── _detect_lang ──────────────────────────────────────────────────────────


def test_detect_lang_from_env(monkeypatch):
    """测试从环境变量检测语言。"""
    monkeypatch.setenv("GLEANCHWAH_LANG", "zh_CN")
    assert _detect_lang() == "zh_CN"


def test_detect_lang_default():
    """测试默认检测语言。"""
    import os

    if "GLEANCHWAH_LANG" in os.environ:
        del os.environ["GLEANCHWAH_LANG"]
    lang = _detect_lang()
    assert lang in ("zh_CN", "en_US")


# ── 重新创建单例测试 ──────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def reset_i18n_singleton():
    """每个测试前重置单例状态。"""
    I18nManager._instance = None
    I18nManager._bundles.clear()
    yield
    I18nManager._instance = None
    I18nManager._bundles.clear()
