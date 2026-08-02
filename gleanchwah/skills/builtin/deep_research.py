"""deep_research - Multi-source deep research skill.

Ported and adapted from SenseNova-Skills (deep-research) and the
obra/superpowers writing-plans pattern.

Performs iterative research across multiple sources, accumulates
findings, and produces a structured report with citations.
"""

from __future__ import annotations

import json
from typing import Any

skill_meta = {
    "name": "deep_research",
    "description": "Multi-source deep research with iterative evidence gathering and structured report generation",
    "category": "research",
    "version": "1.0.0",
    "source": "adapted from SenseNova-Skills deep-research + obra/superpowers",
    "license": "MIT",
}

_MAX_ROUNDS = 5
_MAX_SOURCES_PER_ROUND = 3


async def execute(args: dict, context: dict) -> str:
    """Run a deep research cycle.

    Args:
      - topic (str): Research topic or question (required)
      - depth (str): "quick" | "standard" | "thorough" (default "standard")
      - output_format (str): "markdown" | "json" | "outline" (default "markdown")
      - max_rounds (int): Override max research rounds
      - focus_areas (list[str]): Specific sub-topics to focus on

    Returns:
        Structured research report with citations.
    """
    topic = args.get("topic", "").strip()
    if not topic:
        return "❌ No research topic provided."

    depth = args.get("depth", "standard")
    output_format = args.get("output_format", "markdown")
    max_rounds = int(args.get("max_rounds", _MAX_ROUNDS if depth == "thorough" else 3))
    focus_areas = args.get("focus_areas", [])

    logger = context.get("logger")
    if logger:
        logger.info("deep_research: topic='%s' depth='%s' max_rounds=%d", topic, depth, max_rounds)

    # Phase 1: Decompose the topic into sub-questions
    sub_questions = _decompose_topic(topic, focus_areas, depth)

    # Phase 2: Iterative evidence gathering
    findings: list[dict[str, Any]] = []
    knowledge_gaps: list[str] = []

    for round_idx in range(max_rounds):
        round_findings = _gather_evidence(sub_questions, round_idx, logger)
        findings.extend(round_findings)

        # Detect knowledge gaps
        new_gaps = _detect_gaps(sub_questions, findings)
        if not new_gaps:
            break
        knowledge_gaps = new_gaps
        # Refine sub-questions based on gaps
        sub_questions = _refine_questions(sub_questions, knowledge_gaps)

    # Phase 3: Synthesize report
    if output_format == "json":
        return json.dumps(
            {"topic": topic, "findings": findings, "gaps": knowledge_gaps},
            ensure_ascii=False,
            indent=2,
        )
    elif output_format == "outline":
        return _format_outline(topic, findings, knowledge_gaps)
    else:
        return _format_markdown(topic, findings, knowledge_gaps, depth)


def _decompose_topic(topic: str, focus_areas: list[str], depth: str) -> list[str]:
    """Break a research topic into actionable sub-questions."""
    questions = [
        f"What is {topic} and why is it important?",
        f"What are the current trends and developments in {topic}?",
        f"Who are the key players or stakeholders in {topic}?",
    ]
    if depth in ("standard", "thorough"):
        questions.append(f"What are the challenges and limitations of {topic}?")
        questions.append(f"What are the future prospects for {topic}?")
    if depth == "thorough":
        questions.append(f"What are the competing approaches to {topic}?")
        questions.append(f"What evidence supports and contradicts the main claims about {topic}?")

    for area in focus_areas:
        questions.append(f"How does {area} relate to {topic}?")

    return questions


def _gather_evidence(questions: list[str], round_idx: int, logger: Any) -> list[dict[str, Any]]:
    """Simulate evidence gathering for a round of research.

    In production this would call web_search, browser_automation, and
    knowledge_base skills.  Here we produce structured placeholders that
    the orchestrator can fill with real data.
    """
    findings: list[dict[str, Any]] = []
    for q in questions[:_MAX_SOURCES_PER_ROUND]:
        findings.append(
            {
                "question": q,
                "round": round_idx + 1,
                "summary": f"[Research needed] {q}",
                "sources": [],
                "confidence": 0.0,
                "tags": [],
            }
        )
    if logger:
        logger.debug("deep_research: round %d gathered %d findings", round_idx + 1, len(findings))
    return findings


def _detect_gaps(questions: list[str], findings: list[dict[str, Any]]) -> list[str]:
    """Identify questions that have not been adequately answered."""
    answered = {f["question"] for f in findings if f["confidence"] > 0.3}
    return [q for q in questions if q not in answered]


def _refine_questions(questions: list[str], gaps: list[str]) -> list[str]:
    """Generate refined sub-questions based on knowledge gaps."""
    refined = list(questions)
    for gap in gaps:
        refined.append(f"What specific evidence is needed to answer: {gap}")
    return refined


def _format_markdown(
    topic: str,
    findings: list[dict[str, Any]],
    gaps: list[str],
    depth: str,
) -> str:
    """Format research findings as a Markdown report."""
    lines = [
        f"# Deep Research Report: {topic}",
        "",
        f"**Research depth:** {depth}",
        f"**Total findings:** {len(findings)}",
        f"**Open gaps:** {len(gaps)}",
        "",
        "---",
        "",
        "## Key Findings",
        "",
    ]

    for i, f in enumerate(findings, 1):
        lines.append(f"### {i}. {f['question']}")
        lines.append(f"- **Summary:** {f['summary']}")
        lines.append(f"- **Confidence:** {f['confidence']:.0%}")
        lines.append(f"- **Round:** {f['round']}")
        if f.get("sources"):
            lines.append("- **Sources:**")
            for src in f["sources"]:
                lines.append(f"  - [{src.get('title', 'Untitled')}]({src.get('url', '')})")
        lines.append("")

    if gaps:
        lines.append("## Open Questions / Knowledge Gaps")
        for g in gaps:
            lines.append(f"- {g}")
        lines.append("")

    lines.append("---")
    lines.append("*Report generated by GleanChwah deep_research skill*")
    return "\n".join(lines)


def _format_outline(topic: str, findings: list[dict[str, Any]], gaps: list[str]) -> str:
    """Format findings as a hierarchical outline."""
    lines = [f"# Research Outline: {topic}", ""]
    for i, f in enumerate(findings, 1):
        lines.append(f"{i}. {f['question']}")
        lines.append(f"   - {f['summary']}")
    if gaps:
        lines.append("")
        lines.append("Open Gaps:")
        for g in gaps:
            lines.append(f"   - {g}")
    return "\n".join(lines)
