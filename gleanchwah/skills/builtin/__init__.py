"""GleanChwah built-in skills package — 29 skills.

Each skill is imported independently; a missing optional dependency
in one skill does not prevent the others from loading.
"""

import logging

logger = logging.getLogger(__name__)

_skill_names = [
    "api_call",
    "browser_automation",
    "browser_cdp",
    "calculator",
    "calendar",
    "chart_gen",
    "code_execution",
    "compress_tool",
    "data_table",
    "db_query",
    "doc_processing",
    "email",
    "file_format_convert",
    "file_operations",
    "flint_chart",
    "image_processing",
    "json_yaml_editor",
    "knowledge_base",
    "log_analyzer",
    "markdown_render",
    "network_diag",
    "notes",
    "password_manager",
    "pdf_processing",
    "regex_tool",
    "scheduled_tasks",
    "system_info",
    "translate",
    "weather",
    "web_search",
]

_loaded: dict[str, object] = {}

for _name in _skill_names:
    try:
        _loaded[_name] = __import__(f"gleanchwah.skills.builtin.{_name}", fromlist=[_name])
        globals()[_name] = _loaded[_name]
    except Exception as _exc:
        logger.warning("Failed to import skill '%s': %s", _name, _exc)

# Export only successfully loaded skills
__all__ = list(_loaded.keys())
