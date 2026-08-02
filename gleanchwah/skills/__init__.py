"""GleanChwah - builtin skills package.

All builtin skills are registered here for discovery.
Each skill is imported independently; a missing optional dependency
in one skill does not prevent the others from loading.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

_skill_names = [
    "api_call",
    "browser_automation",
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
    # --- Community-ported skills (2026-07-31) ---
    "code_review",
    "content_creation",
    "data_analysis",
    "data_cleanser",
    "deep_research",
    "git_workflow",
    "infographic_gen",
    "prompt_engineering",
    "text_humanizer",
    "web_inspector",
    "workflow_builder",
    # --- Batch 2: Community-ported skills (2026-07-31) ---
    "compliance_checker",
    "continuous_learner",
    "knowledge_distiller",
    "marketing_analyzer",
    "meeting_summarizer",
    "report_generator",
    "security_audit",
    "system_debugger",
    "test_runner",
    "tdd_workflow",
    # --- P0 competitive improvements (2026-08-02) ---
    "instant_viz",
    # --- P1 competitive improvements (2026-08-02) ---
    "ui_design",
    # --- P2 competitive improvements (2026-08-02) ---
    "agent_installer",
    "free_api_hub",
    # --- P3 competitive improvements (2026-08-02) ---
    "office_suite",
    # --- P0-1 competitive improvement (2026-08-02): 技能自动沉淀 (抄WorkBuddy) ---
    "skill_auto_extractor",
    # --- P0-2 competitive improvement (2026-08-02): 可视化执行时间轴 (抄OpenWork) ---
    "execution_timeline",
    # --- P0-3 competitive improvement (2026-08-02): 三态权限审批 (抄OpenWork) ---
    "permission_gate",
]

_loaded: dict[str, object] = {}

for _name in _skill_names:
    try:
        _loaded[_name] = __import__(
            f"gleanchwah.skills.builtin.{_name}",
            fromlist=[_name],
        )
        globals()[_name] = _loaded[_name]
    except Exception as _exc:
        logger.warning("Failed to import skill '%s': %s", _name, _exc)

# Export only successfully loaded skills
__all__ = list(_loaded.keys())

# BUILTIN_SKILLS metadata list (only for loaded skills)
BUILTIN_SKILLS: list[dict[str, Any]] = [
    getattr(_loaded[_name], "skill_meta")  # noqa: B009
    for _name in _skill_names
    if _name in _loaded and hasattr(_loaded[_name], "skill_meta")
]

# External skill pack importer (P1 feature B)
from gleanchwah.skills.importer import (  # noqa: E402
    ImportReport,
    RiskFinding,
    SkillPackImporter,
    parse_frontmatter,
)

__all__ = list(_loaded.keys()) + [
    "SkillPackImporter",
    "parse_frontmatter",
    "RiskFinding",
    "ImportReport",
]
