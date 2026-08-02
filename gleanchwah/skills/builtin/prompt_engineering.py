"""prompt_engineering - Prompt template management and optimization skill.

Inspired by LangChain Hub prompt templates, CrewAI role-based prompts,
and community prompt engineering best practices.

Provides prompt template management: creation, optimization, A/B testing
scaffolding, few-shot example management, and prompt versioning.
"""

from __future__ import annotations

import re

skill_meta = {
    "name": "prompt_engineering",
    "description": "Prompt template management, optimization, few-shot examples, and versioning",
    "category": "ai",
    "version": "1.0.0",
    "source": "adapted from LangChain Hub + CrewAI + community prompt patterns",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Execute a prompt engineering operation.

    Args:
      - action (str): "create" | "optimize" | "analyze" | "template" | "few_shot" | "evaluate" (required)
      - prompt (str): The prompt text to process
      - template_type (str): "zero_shot" | "few_shot" | "chain_of_thought" | "role_play" | "structured"
      - variables (dict): Template variables to fill in
      - examples (list[dict]): Few-shot examples for few_shot template
      - role (str): Role for role_play template (e.g. "data analyst", "copywriter")
      - task (str): Task description
      - constraints (list[str]): Constraints for the prompt
      - output_format (str): Expected output format description

    Returns:
        Processed prompt or analysis report.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: create | optimize | analyze | template | few_shot | evaluate"

    logger = context.get("logger")
    if logger:
        logger.info("prompt_engineering: action=%s", action)

    if action == "create":
        return _create_prompt(args)
    elif action == "optimize":
        return _optimize_prompt(args)
    elif action == "analyze":
        return _analyze_prompt(args)
    elif action == "template":
        return _apply_template(args)
    elif action == "few_shot":
        return _build_few_shot(args)
    elif action == "evaluate":
        return _evaluate_prompt(args)
    else:
        return f"❌ Unknown action: {action}"


def _create_prompt(args: dict) -> str:
    """Create a structured prompt from components."""
    task = args.get("task", "").strip()
    if not task:
        return "❌ task is required."
    template_type = args.get("template_type", "zero_shot")
    role = args.get("role", "")
    constraints = args.get("constraints", [])
    output_format = args.get("output_format", "")
    variables = args.get("variables", {})

    parts: list[str] = []

    # Role assignment
    if role:
        parts.append(f"## Role\n你是一位{role}。请基于你的专业知识完成以下任务。")
        parts.append("")

    # Context
    parts.append("## Task")
    parts.append(task)
    parts.append("")

    # Constraints
    if constraints:
        parts.append("## Constraints")
        for c in constraints:
            parts.append(f"- {c}")
        parts.append("")

    # Output format
    if output_format:
        parts.append("## Output Format")
        parts.append(output_format)
        parts.append("")

    # Template type specific additions
    if template_type == "chain_of_thought":
        parts.append("## Reasoning")
        parts.append("Please think through this step by step before giving your final answer:")
        parts.append("1. First, identify the key information needed.")
        parts.append("2. Then, analyze each component.")
        parts.append("3. Finally, synthesize your answer.")
        parts.append("")

    # Variables
    if variables:
        parts.append("## Variables")
        for key, value in variables.items():
            parts.append(f"- {key}: {value}")
        parts.append("")

    # Template metadata
    parts.append("---")
    parts.append(
        f"*Template type: {template_type} | Variables: {list(variables.keys()) if variables else 'none'}*"
    )

    return "\n".join(parts)


def _optimize_prompt(args: dict) -> str:
    """Optimize an existing prompt with best practices."""
    prompt = args.get("prompt", "").strip()
    if not prompt:
        return "❌ prompt is required for optimization."

    issues: list[str] = []
    suggestions: list[str] = []
    optimized = prompt

    # Check for specificity
    if len(prompt) < 50:
        issues.append("Prompt is too short — may lack necessary context")
        suggestions.append("Add more context about the task, audience, and expected output")

    # Check for vague words
    vague_words = ["good", "nice", "better", "一些", "好的", "合适的", "适当的"]
    found_vague = [w for w in vague_words if w.lower() in prompt.lower()]
    if found_vague:
        issues.append(f"Vague terms found: {', '.join(found_vague)}")
        suggestions.append("Replace vague terms with specific, measurable criteria")

    # Check for output format specification
    if not re.search(r"format|格式|output|输出", prompt, re.IGNORECASE):
        issues.append("No output format specified")
        suggestions.append(
            "Add explicit output format (e.g., 'Output as a markdown table with columns: ...')"
        )

    # Check for examples
    if not re.search(r"example|示例|例如|e\.g\.", prompt, re.IGNORECASE):
        issues.append("No examples provided")
        suggestions.append("Add 1-2 examples to guide the model's output")

    # Check for role assignment
    if not re.search(r"you are|你是一|作为一", prompt, re.IGNORECASE):
        issues.append("No role assignment")
        suggestions.append("Start with a role: 'You are an expert...' to improve output quality")

    # Apply automatic fixes
    # Add structure if missing
    if not prompt.startswith("#") and not prompt.startswith("You") and not prompt.startswith("你"):
        optimized = f"## Task\n{prompt}"

    # Add output format hint if missing
    if not re.search(r"format|格式", prompt, re.IGNORECASE):
        optimized += (
            "\n\n## Output Format\nPlease provide your response in clear, structured markdown."
        )

    lines = [
        "# Prompt Optimization Report",
        "",
        f"**Original length:** {len(prompt)} chars",
        f"**Issues found:** {len(issues)}",
        "",
        "## Issues Detected",
    ]
    for i, issue in enumerate(issues, 1):
        lines.append(f"{i}. {issue}")
    lines.extend(["", "## Suggestions", ""])
    for i, sug in enumerate(suggestions, 1):
        lines.append(f"{i}. {sug}")
    lines.extend(["", "## Optimized Prompt", "", "---", "", optimized])
    return "\n".join(lines)


def _analyze_prompt(args: dict) -> str:
    """Analyze a prompt for quality metrics."""
    prompt = args.get("prompt", "").strip()
    if not prompt:
        return "❌ prompt is required."

    # Metrics
    word_count = len(prompt.split())
    char_count = len(prompt)
    sentence_count = len(re.findall(r"[.!?。！？]", prompt))

    # Detect techniques used
    techniques: list[str] = []
    if re.search(r"you are|你是一|作为一", prompt, re.IGNORECASE):
        techniques.append("Role assignment")
    if re.search(r"step.?by.?step|逐步|一步步", prompt, re.IGNORECASE):
        techniques.append("Chain of thought")
    if re.search(r"example|示例|例如|e\.g\.", prompt, re.IGNORECASE):
        techniques.append("Few-shot examples")
    if re.search(r"format|格式|json|markdown|table", prompt, re.IGNORECASE):
        techniques.append("Output format specification")
    if re.search(r"constraint|约束|限制|must|必须", prompt, re.IGNORECASE):
        techniques.append("Explicit constraints")
    if re.search(r"context|背景|上下文", prompt, re.IGNORECASE):
        techniques.append("Context provision")
    if "?" in prompt or "？" in prompt:
        techniques.append("Direct question")

    # Complexity score
    score = len(techniques) * 14 + min(20, word_count // 10)

    lines = [
        "# Prompt Analysis",
        "",
        "## Basic Metrics",
        f"- **Word count:** {word_count}",
        f"- **Character count:** {char_count}",
        f"- **Sentence count:** {sentence_count}",
        f"- **Complexity score:** {score}/100",
        "",
        "## Techniques Detected",
    ]
    if techniques:
        for tech in techniques:
            lines.append(f"- ✅ {tech}")
    else:
        lines.append("- ⚠️ No recognized prompt engineering techniques detected")
    lines.append("")

    # Quality assessment
    lines.append("## Quality Assessment")
    if score >= 70:
        lines.append("🟢 **High quality prompt** — well-structured with multiple techniques.")
    elif score >= 40:
        lines.append("🟡 **Moderate quality** — some techniques present but room for improvement.")
    else:
        lines.append("🔴 **Basic prompt** — consider adding role, examples, and output format.")

    return "\n".join(lines)


def _apply_template(args: dict) -> str:
    """Apply a predefined prompt template with variables."""
    template_type = args.get("template_type", "zero_shot")
    variables = args.get("variables", {})

    templates = {
        "zero_shot": "## Task\n{task}\n\n## Output Format\n{output_format}",
        "role_play": "## Role\n你是一位{role}。\n\n## Task\n{task}\n\n## Output Format\n{output_format}",
        "chain_of_thought": "## Task\n{task}\n\nPlease think through this step by step:\n1. {step1}\n2. {step2}\n3. {step3}\n\n## Final Answer\n{output_format}",
        "structured": "## Context\n{context}\n\n## Task\n{task}\n\n## Constraints\n{constraints}\n\n## Output Format\n{output_format}",
    }

    template = templates.get(template_type, templates["zero_shot"])
    try:
        result = template.format(**{k: v for k, v in variables.items() if k in template})
    except KeyError as e:
        return f"❌ Missing variable: {e}. Required: {re.findall(r'{(\\w+)}', template)}"
    return result


def _build_few_shot(args: dict) -> str:
    """Build a few-shot prompt from examples."""
    task = args.get("task", "").strip()
    examples = args.get("examples", [])
    if not task:
        return "❌ task is required."
    if not examples:
        return "❌ examples are required for few_shot template."

    lines = ["## Task", task, "", "## Examples", ""]
    for i, ex in enumerate(examples, 1):
        lines.append(f"### Example {i}")
        lines.append(f"**Input:** {ex.get('input', '')}")
        lines.append(f"**Output:** {ex.get('output', '')}")
        lines.append("")
    lines.append("## Your Turn")
    lines.append("Now apply the same pattern to the following input:")
    lines.append("")
    return "\n".join(lines)


def _evaluate_prompt(args: dict) -> str:
    """Evaluate a prompt against quality criteria."""
    prompt = args.get("prompt", "").strip()
    if not prompt:
        return "❌ prompt is required."

    criteria = {
        "Clarity": _check_clarity(prompt),
        "Specificity": _check_specificity(prompt),
        "Completeness": _check_completeness(prompt),
        "Structure": _check_structure(prompt),
        "Safety": _check_safety(prompt),
    }

    overall = sum(criteria.values()) // len(criteria)

    lines = [
        "# Prompt Evaluation",
        "",
        "| Criterion | Score | Notes |",
        "|-----------|-------|-------|",
    ]
    for criterion, (score, notes) in criteria.items():
        icon = "🟢" if score >= 80 else "🟡" if score >= 50 else "🔴"
        lines.append(f"| {criterion} | {icon} {score}/100 | {notes} |")
    lines.extend(
        [
            "",
            f"**Overall score:** {overall}/100",
            "",
        ]
    )
    if overall >= 80:
        lines.append("✅ Prompt is production-ready.")
    elif overall >= 50:
        lines.append("⚠️ Prompt needs improvement before production use.")
    else:
        lines.append("❌ Prompt requires significant revision.")
    return "\n".join(lines)


def _check_clarity(prompt: str) -> tuple[int, str]:
    score = 100
    notes = []
    if len(prompt.split()) < 10:
        score -= 40
        notes.append("Too brief")
    if re.search(r"\b(maybe|perhaps|kind of|sort of|一些|大概|可能)\b", prompt, re.IGNORECASE):
        score -= 20
        notes.append("Contains hedging language")
    if not notes:
        notes.append("Clear and direct")
    return max(0, score), "; ".join(notes)


def _check_specificity(prompt: str) -> tuple[int, str]:
    score = 100
    notes = []
    vague = ["good", "nice", "appropriate", "一些", "好的", "合适"]
    found = [v for v in vague if v in prompt.lower()]
    if found:
        score -= 30
        notes.append(f"Vague: {', '.join(found)}")
    if not re.search(r"\d|具体|详细|specific", prompt, re.IGNORECASE):
        score -= 20
        notes.append("No specific quantities or criteria")
    if not notes:
        notes.append("Specific enough")
    return max(0, score), "; ".join(notes)


def _check_completeness(prompt: str) -> tuple[int, str]:
    score = 0
    checks = [
        (r"task|任务|do|完成", "Task definition"),
        (r"output|输出|format|格式", "Output format"),
        (r"context|背景|上下文", "Context"),
        (r"constraint|约束|limit|限制", "Constraints"),
    ]
    found = []
    for pattern, label in checks:
        if re.search(pattern, prompt, re.IGNORECASE):
            score += 25
            found.append(label)
    return score, "Found: " + ", ".join(found) if found else "Missing key components"


def _check_structure(prompt: str) -> tuple[int, str]:
    score = 100
    if not re.search(r"#{1,3}\s|^\d+\.", prompt, re.MULTILINE):
        score -= 40
        return score, "No structural markers (headers or numbered lists)"
    if "\n\n" in prompt:
        score = 100
        return score, "Well-structured with sections"
    return 60, "Some structure present"


def _check_safety(prompt: str) -> tuple[int, str]:
    score = 100
    notes = []
    risky = ["ignore", "forget", "override", "忽略", "无视", "覆盖"]
    found = [r for r in risky if r in prompt.lower()]
    if found:
        score -= 50
        notes.append(f"Risky: {', '.join(found)} (prompt injection risk)")
    if not notes:
        notes.append("No safety concerns detected")
    return max(0, score), "; ".join(notes)
