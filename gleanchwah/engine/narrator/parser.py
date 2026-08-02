"""Parser: convert planner JSON plans into structured narratives (P3.2)."""

from __future__ import annotations

from typing import Any

from .contract import Insight


def parse_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Normalise a planner/DSL plan dict into a narrative outline.

    Accepts either a ``{"steps": [...]}`` plan or a ``{"intent":..., "plan":...}``
    envelope and returns ``{title, intent, sections:[{heading, body}]}``.
    """
    inner = plan["plan"] if "plan" in plan and isinstance(plan["plan"], dict) else plan
    steps = inner.get("steps", inner.get("operations", []))
    sections = []
    for i, step in enumerate(steps, 1):
        if isinstance(step, dict):
            heading = step.get("name") or step.get("op") or step.get("action") or f"步骤 {i}"
            body = step.get("description") or step.get("detail") or ""
        else:
            heading = f"步骤 {i}"
            body = str(step)
        sections.append({"heading": heading, "body": body})
    title = inner.get("title") or plan.get("intent") or "分析计划"
    return {
        "title": title,
        "intent": plan.get("intent", inner.get("intent", "")),
        "sections": sections,
    }


def narrate_insight(insight: Insight) -> str:
    """Alias for :meth:`Insight.to_narrative` (single entry point)."""
    return insight.to_narrative()


def insights_to_report(insights: list[Insight]) -> str:
    """Concatenate several insights into a markdown report."""
    return "\n\n".join(i.to_narrative() for i in insights)
