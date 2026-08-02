"""Skill description helper — maps skill names to bilingual descriptions.

Used by the SkillSystem and CLI to display skill descriptions in the
active locale.  Falls back to the original English description stored
in ``skill_meta`` when no translation key exists.

Usage::

    from gleanchwah.i18n.skill_desc import get_skill_desc
    desc = get_skill_desc("api_call")  # → localized description
"""

from __future__ import annotations

from gleanchwah.i18n.manager import I18nManager

_SKILL_KEY_MAP: dict[str, str] = {
    "api_call": "skill.api_call",
    "browser_automation": "skill.browser_automation",
    "calculator": "skill.calculator",
    "calendar": "skill.calendar",
    "chart_gen": "skill.chart_gen",
    "code_execution": "skill.code_execution",
    "compress_tool": "skill.compress_tool",
    "data_table": "skill.data_table",
    "db_query": "skill.db_query",
    "doc_processing": "skill.doc_processing",
    "email": "skill.email",
    "file_format_convert": "skill.file_format_convert",
    "file_operations": "skill.file_operations",
    "flint_chart": "skill.flint_chart",
    "image_processing": "skill.image_processing",
    "json_yaml_editor": "skill.json_yaml_editor",
    "knowledge_base": "skill.knowledge_base",
    "log_analyzer": "skill.log_analyzer",
    "markdown_render": "skill.markdown_render",
    "network_diag": "skill.network_diag",
    "notes": "skill.notes",
    "password_manager": "skill.password_manager",
    "pdf_processing": "skill.pdf_processing",
    "regex_tool": "skill.regex_tool",
    "scheduled_tasks": "skill.scheduled_tasks",
    "system_info": "skill.system_info",
    "translate": "skill.translate",
    "weather": "skill.weather",
    "web_search": "skill.web_search",
}

_SKILL_CATEGORY_MAP: dict[str, str] = {
    "network": "skill.category.network",
    "automation": "skill.category.automation",
    "tool": "skill.category.tool",
    "calendar": "skill.category.calendar",
    "visualization": "skill.category.visualization",
    "development": "skill.category.development",
    "file": "skill.category.file",
    "data": "skill.category.data",
    "document": "skill.category.document",
    "communication": "skill.category.communication",
    "text": "skill.category.text",
    "knowledge": "skill.category.knowledge",
    "operations": "skill.category.operations",
    "security": "skill.category.security",
    "system": "skill.category.system",
}


def get_skill_desc(skill_name: str, fallback: str = "") -> str:
    """Return the localized description for *skill_name*."""
    i18n_key = _SKILL_KEY_MAP.get(skill_name, "")
    if i18n_key:
        translated = I18nManager().t(i18n_key)
        if translated != i18n_key:  # not a raw-key fallback
            return translated
    return fallback


def get_skill_category(category_en: str) -> str:
    """Return the localized category label for *category_en*."""
    i18n_key = _SKILL_CATEGORY_MAP.get(category_en, "")
    if i18n_key:
        translated = I18nManager().t(i18n_key)
        if translated != i18n_key:
            return translated
    return category_en


__all__ = ["get_skill_desc", "get_skill_category", "_SKILL_KEY_MAP"]
