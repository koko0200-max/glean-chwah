"""workflow_builder - Multi-step workflow orchestration skill.

Ported and adapted from CrewAI (crew orchestration patterns),
Dify Marketplace (workflow templates), and LangChain Hub (chain patterns).

Provides declarative workflow definition: step sequencing, conditional
branching, parallel execution, and data passing between steps.
"""

from __future__ import annotations

import json
from typing import Any

skill_meta = {
    "name": "workflow_builder",
    "description": "Multi-step workflow orchestration: sequencing, branching, parallel steps, data passing",
    "category": "automation",
    "version": "1.0.0",
    "source": "adapted from CrewAI + Dify Marketplace + LangChain Hub patterns",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Execute or validate a workflow.

    Args:
      - action (str): "create" | "validate" | "run" | "template" | "list_templates" (required)
      - workflow (dict): Workflow definition (steps, connections, variables)
      - template_name (str): Name of predefined template to use
      - variables (dict): Input variables for workflow execution
      - output_format (str): "markdown" | "json" (default "markdown")

    Returns:
        Workflow definition, validation report, or execution result.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: create | validate | run | template | list_templates"

    logger = context.get("logger")
    if logger:
        logger.info("workflow_builder: action=%s", action)

    if action == "list_templates":
        return _list_templates()
    elif action == "template":
        return _get_template(args)
    elif action == "create":
        return _create_workflow(args)
    elif action == "validate":
        return _validate_workflow(args.get("workflow", {}))
    elif action == "run":
        return await _run_workflow(args, context)
    else:
        return f"❌ Unknown action: {action}"


# Predefined workflow templates
_TEMPLATES: dict[str, dict[str, Any]] = {
    "data_pipeline": {
        "name": "data_pipeline",
        "description": "ETL pipeline: extract → transform → load → report",
        "steps": [
            {
                "id": "extract",
                "skill": "data_analysis",
                "action": "profile",
                "inputs": ["file_path"],
            },
            {
                "id": "transform",
                "skill": "data_table",
                "action": "filter",
                "depends_on": ["extract"],
            },
            {
                "id": "analyze",
                "skill": "data_analysis",
                "action": "full",
                "depends_on": ["transform"],
            },
            {
                "id": "report",
                "skill": "infographic_gen",
                "action": "summary",
                "depends_on": ["analyze"],
            },
        ],
        "variables": ["file_path"],
    },
    "research_workflow": {
        "name": "research_workflow",
        "description": "Deep research: search → gather → analyze → report",
        "steps": [
            {"id": "search", "skill": "web_search", "inputs": ["query"]},
            {
                "id": "inspect",
                "skill": "web_inspector",
                "action": "check",
                "depends_on": ["search"],
            },
            {
                "id": "research",
                "skill": "deep_research",
                "action": "standard",
                "depends_on": ["search"],
            },
            {"id": "humanize", "skill": "text_humanizer", "depends_on": ["research"]},
        ],
        "variables": ["query", "topic"],
    },
    "content_pipeline": {
        "name": "content_pipeline",
        "description": "Content creation: ideate → draft → adapt → schedule",
        "steps": [
            {"id": "ideate", "skill": "content_creation", "action": "ideate", "inputs": ["topic"]},
            {
                "id": "draft",
                "skill": "content_creation",
                "action": "draft",
                "depends_on": ["ideate"],
            },
            {
                "id": "adapt",
                "skill": "content_creation",
                "action": "adapt",
                "depends_on": ["draft"],
            },
            {
                "id": "schedule",
                "skill": "content_creation",
                "action": "schedule",
                "depends_on": ["adapt"],
            },
        ],
        "variables": ["topic", "platform"],
    },
    "code_quality": {
        "name": "code_quality",
        "description": "Code quality: review → fix → commit → push",
        "steps": [
            {"id": "review", "skill": "code_review", "action": "full", "inputs": ["file_path"]},
            {"id": "fix", "skill": "code_execution", "depends_on": ["review"]},
            {"id": "commit", "skill": "git_workflow", "action": "commit", "depends_on": ["fix"]},
        ],
        "variables": ["file_path"],
    },
    "office_report": {
        "name": "office_report",
        "description": "Office report: gather data → analyze → chart → format → export",
        "steps": [
            {"id": "gather", "skill": "db_query", "depends_on": []},
            {"id": "analyze", "skill": "data_analysis", "action": "full", "depends_on": ["gather"]},
            {"id": "chart", "skill": "chart_gen", "depends_on": ["analyze"]},
            {"id": "infographic", "skill": "infographic_gen", "depends_on": ["analyze"]},
            {
                "id": "export",
                "skill": "file_format_convert",
                "depends_on": ["chart", "infographic"],
            },
        ],
        "variables": ["query", "output_format"],
    },
}


def _list_templates() -> str:
    lines = ["# Available Workflow Templates", ""]
    lines.append("| Template | Description | Steps | Variables |")
    lines.append("|----------|-------------|-------|-----------|")
    for name, tmpl in _TEMPLATES.items():
        lines.append(
            f"| {name} | {tmpl['description']} | {len(tmpl['steps'])} | {', '.join(tmpl['variables'])} |"
        )
    lines.extend(["", "Use `action=template` with `template_name` to get a specific template."])
    return "\n".join(lines)


def _get_template(args: dict) -> str:
    name = args.get("template_name", "").strip()
    if not name:
        return "❌ template_name is required."
    tmpl = _TEMPLATES.get(name)
    if not tmpl:
        return f"❌ Template not found: {name}. Available: {', '.join(_TEMPLATES.keys())}"
    return json.dumps(tmpl, ensure_ascii=False, indent=2)


def _create_workflow(args: dict) -> str:
    """Create a custom workflow definition."""
    name = args.get("name", "custom_workflow")
    description = args.get("description", "")
    steps = args.get("steps", [])
    variables = args.get("variables", [])

    if not steps:
        return "❌ steps are required. Each step needs: id, skill, and optionally depends_on, action, inputs."

    workflow = {
        "name": name,
        "description": description,
        "steps": steps,
        "variables": variables,
        "version": "1.0.0",
    }

    # Validate the workflow
    validation = _validate_workflow_internal(workflow)

    output = json.dumps(workflow, ensure_ascii=False, indent=2)
    if validation["issues"]:
        return (
            f"⚠️ Workflow created with validation issues:\n\n{output}\n\n## Validation Issues\n"
            + "\n".join(f"- {i}" for i in validation["issues"])
        )
    return f"✅ Workflow created successfully:\n\n{output}"


def _validate_workflow(workflow: dict) -> str:
    """Validate a workflow definition."""
    result = _validate_workflow_internal(workflow)
    lines = ["# Workflow Validation Report", ""]
    if not result["issues"]:
        lines.append("✅ Workflow is valid!")
    else:
        lines.append(f"❌ Found {len(result['issues'])} issue(s):")
        for i, issue in enumerate(result["issues"], 1):
            lines.append(f"{i}. {issue}")
    lines.extend(
        [
            "",
            "## Workflow Structure",
            f"- Steps: {result['step_count']}",
            f"- Dependencies: {result['dep_count']}",
            f"- Has entry point: {'✅' if result['has_entry'] else '❌'}",
            f"- No cycles: {'✅' if result['no_cycles'] else '❌'}",
        ]
    )
    return "\n".join(lines)


def _validate_workflow_internal(workflow: dict) -> dict[str, Any]:
    """Internal validation logic."""
    steps = workflow.get("steps", [])
    issues: list[str] = []
    step_ids = {s.get("id", "") for s in steps}

    # Check for required fields
    for step in steps:
        if not step.get("id"):
            issues.append(f"Step missing 'id': {step}")
        if not step.get("skill"):
            issues.append(f"Step '{step.get('id', '?')}' missing 'skill'")
        # Check dependencies exist
        for dep in step.get("depends_on", []):
            if dep not in step_ids:
                issues.append(f"Step '{step.get('id', '?')}' depends on unknown step: {dep}")

    # Check for entry point (step with no dependencies)
    has_entry = any(not s.get("depends_on") for s in steps)

    # Check for cycles
    no_cycles = _check_no_cycles(steps)

    return {
        "issues": issues,
        "step_count": len(steps),
        "dep_count": sum(len(s.get("depends_on", [])) for s in steps),
        "has_entry": has_entry,
        "no_cycles": no_cycles,
    }


def _check_no_cycles(steps: list[dict]) -> bool:
    """Detect cycles in dependency graph using DFS."""
    graph: dict[str, list[str]] = {}
    for s in steps:
        graph[s.get("id", "")] = s.get("depends_on", [])

    visited: set[str] = set()
    rec_stack: set[str] = set()

    def has_cycle(node: str) -> bool:
        visited.add(node)
        rec_stack.add(node)
        for neighbor in graph.get(node, []):
            if neighbor not in visited:
                if has_cycle(neighbor):
                    return True
            elif neighbor in rec_stack:
                return True
        rec_stack.discard(node)
        return False

    return all(not (node not in visited and has_cycle(node)) for node in graph)


async def _run_workflow(args: dict, context: dict) -> str:
    """Simulate workflow execution and return execution plan."""
    workflow = args.get("workflow", {})
    if not workflow:
        # Use template
        template_name = args.get("template_name", "")
        workflow = _TEMPLATES.get(template_name, {}).copy()
        if not workflow:
            return "❌ No workflow or valid template_name provided."

    variables = args.get("variables", {})
    steps = workflow.get("steps", [])

    # Build execution plan
    lines = [
        f"# Workflow Execution Plan: {workflow.get('name', 'unknown')}",
        "",
        f"**Steps:** {len(steps)} | **Variables:** {list(variables.keys())}",
        "",
        "## Execution Order",
        "",
    ]

    # Topological sort
    executed: set[str] = set()
    remaining = list(steps)
    order: list[dict] = []

    while remaining:
        ready = [s for s in remaining if all(d in executed for d in s.get("depends_on", []))]
        if not ready:
            lines.append("⚠️ Cannot resolve execution order — possible cycle detected.")
            break
        for step in ready:
            order.append(step)
            executed.add(step.get("id", ""))
            remaining.remove(step)

    for i, step in enumerate(order, 1):
        deps = step.get("depends_on", [])
        dep_str = f" (after: {', '.join(deps)})" if deps else " (entry point)"
        lines.append(
            f"{i}. `{step.get('id', '?')}` → skill: **{step.get('skill', '?')}**, action: {step.get('action', 'default')}{dep_str}"
        )

    lines.extend(
        [
            "",
            "## Variable Mapping",
            "",
        ]
    )
    for k, v in variables.items():
        lines.append(f"- `{k}`: {v}")

    lines.extend(
        [
            "",
            "## Execution Status",
            "",
            "| Step | Status | Duration |",
            "|------|--------|----------|",
        ]
    )
    for step in order:
        lines.append(f"| {step.get('id', '?')} | ⏳ Pending | — |")

    lines.extend(
        [
            "",
            "💡 This is a simulation. In production, each step would invoke the corresponding skill.",
        ]
    )
    return "\n".join(lines)
