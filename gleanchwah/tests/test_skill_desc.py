"""skill_desc.py 单元测试 — 技能描述双语映射。"""

from unittest.mock import MagicMock, patch

import pytest

from gleanchwah.i18n.skill_desc import (
    _SKILL_CATEGORY_MAP,
    _SKILL_KEY_MAP,
    get_skill_category,
    get_skill_desc,
)

# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_i18n_manager():
    """模拟 I18nManager 返回翻译后文本。"""
    with patch("gleanchwah.i18n.skill_desc.I18nManager") as mock_cls:
        instance = MagicMock()

        # 默认返回翻译后的值（与 key 不同）
        def t_side_effect(key):
            if key.startswith("skill."):
                return f"[翻译] {key}"
            return key

        instance.t.side_effect = t_side_effect
        mock_cls.return_value = instance
        yield mock_cls


@pytest.fixture
def mock_i18n_no_translation():
    """模拟 I18nManager — 返回原始 key（无翻译）。"""
    with patch("gleanchwah.i18n.skill_desc.I18nManager") as mock_cls:
        instance = MagicMock()
        instance.t.side_effect = lambda key: key  # 原样返回 key
        mock_cls.return_value = instance
        yield mock_cls


# ── _SKILL_KEY_MAP ────────────────────────────────────────────────────


class TestSkillKeyMap:
    """测试技能键映射表。"""

    def test_map_contains_expected_skills(self):
        """映射表应包含常见技能。"""
        assert "api_call" in _SKILL_KEY_MAP
        assert "browser_automation" in _SKILL_KEY_MAP
        assert "calculator" in _SKILL_KEY_MAP
        assert "code_execution" in _SKILL_KEY_MAP
        assert "web_search" in _SKILL_KEY_MAP

    def test_map_keys_match_skill_prefix(self):
        """所有值应以 skill. 开头。"""
        for value in _SKILL_KEY_MAP.values():
            assert value.startswith("skill.")

    def test_map_has_consistent_count(self):
        """映射表应有合理数量。"""
        assert len(_SKILL_KEY_MAP) >= 20


# ── _SKILL_CATEGORY_MAP ──────────────────────────────────────────────


class TestSkillCategoryMap:
    """测试技能分类映射表。"""

    def test_map_contains_categories(self):
        """映射表应包含分类。"""
        assert "network" in _SKILL_CATEGORY_MAP
        assert "automation" in _SKILL_CATEGORY_MAP
        assert "visualization" in _SKILL_CATEGORY_MAP
        assert "development" in _SKILL_CATEGORY_MAP

    def test_map_values_start_with_skill_category(self):
        """所有值应以 skill.category. 开头。"""
        for value in _SKILL_CATEGORY_MAP.values():
            assert value.startswith("skill.category.")


# ── get_skill_desc ────────────────────────────────────────────────────


class TestGetSkillDesc:
    """测试 get_skill_desc 函数。"""

    def test_get_known_skill_returns_translated(self, mock_i18n_manager):
        """已知技能返回翻译后描述。"""
        desc = get_skill_desc("api_call")
        assert desc == "[翻译] skill.api_call"

    def test_get_known_skill_no_fallback_used(self, mock_i18n_manager):
        """有翻译时不使用 fallback。"""
        desc = get_skill_desc("browser_automation", fallback="Fallback text")
        assert desc == "[翻译] skill.browser_automation"

    def test_get_unknown_skill_returns_fallback(self, mock_i18n_manager):
        """未知技能返回 fallback。"""
        desc = get_skill_desc("unknown_skill_xyz", fallback="默认描述")
        assert desc == "默认描述"

    def test_get_unknown_skill_empty_fallback(self, mock_i18n_manager):
        """未知技能无 fallback 时返回空字符串。"""
        desc = get_skill_desc("unknown")
        assert desc == ""

    def test_get_skill_translation_missing(self, mock_i18n_no_translation):
        """I18nManager 无此键的翻译时返回 fallback。"""
        desc = get_skill_desc("api_call", fallback="API 调用")
        assert desc == "API 调用"

    def test_get_skill_all_known_skills_return_non_empty(self, mock_i18n_manager):
        """所有已知技能都应返回非空翻译。"""
        for skill_name in _SKILL_KEY_MAP:
            desc = get_skill_desc(skill_name)
            assert isinstance(desc, str)
            assert len(desc) > 0


# ── get_skill_category ─────────────────────────────────────────────────


class TestGetSkillCategory:
    """测试 get_skill_category 函数。"""

    def test_get_known_category_returns_translated(self, mock_i18n_manager):
        """已知分类返回翻译后标签。"""
        label = get_skill_category("network")
        assert label == "[翻译] skill.category.network"

    def test_get_known_category_no_fallback_in_function(self, mock_i18n_manager):
        """已知分类返回翻译值。"""
        label = get_skill_category("automation")
        assert "[翻译]" in label

    def test_get_unknown_category_returns_original(self, mock_i18n_manager):
        """未知分类返回原始英文字符串。"""
        label = get_skill_category("unknown_category")
        assert label == "unknown_category"

    def test_get_category_translation_missing_returns_original(self, mock_i18n_no_translation):
        """无翻译时返回原始 category_en。"""
        label = get_skill_category("development")
        assert label == "development"


# ── 边界条件 ──────────────────────────────────────────────────────────


class TestEdgeCases:
    """边界条件测试。"""

    def test_get_skill_desc_empty_skill_name(self, mock_i18n_manager):
        """空技能名返回 fallback。"""
        desc = get_skill_desc("", fallback="N/A")
        assert desc == "N/A"

    def test_get_skill_category_empty_string(self, mock_i18n_manager):
        """空分类名返回空��符串。"""
        label = get_skill_category("")
        assert label == ""

    def test_skill_key_map_values_unique(self):
        """映射表中的 i18n key 应唯一。"""
        values = list(_SKILL_KEY_MAP.values())
        assert len(values) == len(set(values))

    def test_category_map_values_unique(self):
        """分类映射表中的 i18n key 应唯一。"""
        values = list(_SKILL_CATEGORY_MAP.values())
        assert len(values) == len(set(values))
