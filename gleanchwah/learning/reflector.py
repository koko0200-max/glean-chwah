"""Reflector — generates skill instructions from execution traces."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from gleanchwah.types import ExecutionTrace, LearningSignal, LearningSignalKind

logger = logging.getLogger(__name__)

ModelFactory = Callable[..., Any]

REFLECTOR_SYSTEM_PROMPT = """You are a skill-reflection engine for an AI agent.
Given an execution trace and an evaluation signal, extract a repeatable,
reusable skill pattern.

Your output must be a JSON object with exactly these fields:
- "skill_name": short kebab-case name (e.g. "git-branch-cleanup")
- "description": one-line summary of what this skill does
- "instructions": step-by-step guide describing how to reproduce this pattern
- "category": one of "general", "development", "data", "writing", "research", "system"
- "related_tools": list of tool names used (e.g. ["git", "read", "write"])

Focus on extracting the **generalizable pattern**, not the specific details
of this particular execution. The instructions should be clear enough that
another agent could follow them to accomplish similar tasks."""


class Reflector:
    """Generates structured skill definitions from execution traces.

    Uses an LLM (via model factory) to extract repeatable patterns, with
    a heuristic fallback that produces basic skills from trace content.
    """

    def __init__(self) -> None:
        """Initialize the reflector."""
        pass

    # ── Single reflection ──────────────────────────────────────────────

    def reflect(
        self,
        trace: ExecutionTrace,
        signal: LearningSignal,
        model_factory: ModelFactory | None = None,
    ) -> dict[str, Any]:
        """Generate a skill reflection from a trace and evaluation signal.

        Args:
            trace: The execution trace to learn from.
            signal: The evaluation signal (must not be ``ignore``).
            model_factory: Optional LLM callable. Falls back to heuristics
                when ``None``.

        Returns:
            A dictionary with keys ``skill_name``, ``description``,
            ``instructions``, ``category``, and ``related_tools``.

        Raises:
            ValueError: If the signal kind is ``ignore``.
        """
        if signal.kind == LearningSignalKind.ignore:
            raise ValueError("Cannot reflect on a trace marked as 'ignore'.")

        if model_factory is not None:
            return self._reflect_with_llm(trace, signal, model_factory)

        return self._reflect_heuristic(trace, signal)

    # ── Batch reflection ───────────────────────────────────────────────

    def reflect_batch(
        self,
        traces: list[ExecutionTrace],
        signals: list[LearningSignal],
        model_factory: ModelFactory | None = None,
    ) -> list[dict[str, Any]]:
        """Generate reflections for multiple traces.

        Args:
            traces: List of execution traces.
            signals: Corresponding learning signals (same length).
            model_factory: Optional LLM callable.

        Returns:
            A list of reflection dictionaries.
        """
        if len(traces) != len(signals):
            raise ValueError("traces and signals must have the same length")

        if model_factory is not None and traces:
            return self._reflect_batch_with_llm(traces, signals, model_factory)

        return [
            self._reflect_heuristic(t, s)
            for t, s in zip(traces, signals)  # noqa: B905
            if s.kind != LearningSignalKind.ignore
        ]

    # ── Heuristic fallback ─────────────────────────────────────────────

    def _reflect_heuristic(
        self,
        trace: ExecutionTrace,
        signal: LearningSignal,
    ) -> dict[str, Any]:
        """Generate a basic skill reflection from trace content without LLM.

        Builds instructions from the tool calls present in the trace.
        """
        tool_names = list(dict.fromkeys(tc.name for tc in trace.tool_calls))

        # Build skill name from the query
        skill_name = signal.proposed_skill_name or self._make_skill_name(trace.query)

        instructions_lines = [
            f"# {skill_name}",
            "",
            "## Overview",
            f"{signal.reason}",
            "",
            "## Steps",
        ]
        for i, tc in enumerate(trace.tool_calls, 1):
            args_str = ", ".join(f"{k}={v}" for k, v in tc.arguments.items())
            instructions_lines.append(f"{i}. Call `{tc.name}({args_str})`")
            if tc.result:
                # Include a trimmed result as guidance
                result_preview = tc.result[:200]
                instructions_lines.append(f"   → Expect result: {result_preview}")

        if trace.response:
            instructions_lines.append("")
            instructions_lines.append("## Expected Output")
            instructions_lines.append(trace.response[:300])

        return {
            "skill_name": skill_name,
            "description": f"Auto-generated from: {trace.query[:100]}",
            "instructions": "\n".join(instructions_lines),
            "category": signal.proposed_category or "general",
            "related_tools": tool_names,
        }

    # ── LLM-based reflection ───────────────────────────────────────────

    def _reflect_with_llm(
        self,
        trace: ExecutionTrace,
        signal: LearningSignal,
        model_factory: ModelFactory,
    ) -> dict[str, Any]:
        """Use an LLM to generate a skill reflection."""
        try:
            user_prompt = self._build_reflect_prompt(trace, signal)
            result = model_factory(REFLECTOR_SYSTEM_PROMPT, user_prompt)
            return self._parse_llm_response(result)
        except Exception as _exc:
            logger.exception("LLM reflection failed, falling back to heuristics")
            return self._reflect_heuristic(trace, signal)

    def _reflect_batch_with_llm(
        self,
        traces: list[ExecutionTrace],
        signals: list[LearningSignal],
        model_factory: ModelFactory,
    ) -> list[dict[str, Any]]:
        """Reflect on multiple traces via the LLM."""
        results: list[dict[str, Any]] = []
        for t, s in zip(traces, signals):  # noqa: B905
            if s.kind == LearningSignalKind.ignore:
                continue
            results.append(self._reflect_with_llm(t, s, model_factory))
        return results

    # ── Prompt building ────────────────────────────────────────────────

    @staticmethod
    def _build_reflect_prompt(
        trace: ExecutionTrace,
        signal: LearningSignal,
    ) -> str:
        """Build the user prompt for the LLM reflector."""
        tool_calls_str = "\n".join(
            f"  - {tc.name}({json.dumps(tc.arguments, ensure_ascii=False)})"
            for tc in trace.tool_calls
        )

        return f"""Extract a reusable skill pattern from this execution trace.

## Trace Query
{trace.query}

## Plan
{_fmt_plan(trace.plan)}

## Tool Calls
{tool_calls_str if tool_calls_str else "  (none)"}

## Evaluation Signal
- Kind: {signal.kind.value}
- Confidence: {signal.confidence}
- Reason: {signal.reason}

## Output Format (JSON)
{{
    "skill_name": "kebab-case-name",
    "description": "Short description",
    "instructions": "Step-by-step guide...",
    "category": "general",
    "related_tools": ["tool1", "tool2"]
}}

Return only valid JSON."""

    # ── Parsing ────────────────────────────────────────────────────────

    @staticmethod
    def _parse_llm_response(raw: str) -> dict[str, Any]:
        """Parse a JSON reflection from the LLM response."""
        text = raw.strip()
        if text.startswith("```"):
            start = text.find("\n") + 1
            end = text.rfind("```")
            if end > start:
                text = text[start:end].strip()

        try:
            parsed = json.loads(text)
            # Ensure required fields
            return {
                "skill_name": parsed.get("skill_name", "auto-skill"),
                "description": parsed.get("description", ""),
                "instructions": parsed.get("instructions", ""),
                "category": parsed.get("category", "general"),
                "related_tools": parsed.get("related_tools", []),
            }
        except json.JSONDecodeError:
            logger.warning("Could not parse LLM reflector response: %.120s", raw)
            return {
                "skill_name": "auto-skill",
                "description": "Failed to parse LLM reflection",
                "instructions": raw[:500],
                "category": "general",
                "related_tools": [],
            }

    # ── Utilities ──────────────────────────────────────────────────────

    @staticmethod
    def _make_skill_name(query: str) -> str:
        """Convert a query string into a kebab-case skill name."""
        # Take first few meaningful words
        words = query.lower().split()[:5]
        cleaned = [w.strip(",.!?;:()[]{}") for w in words if w.strip(",.!?;:()[]{}")]
        if not cleaned:
            return "auto-skill"
        return "-".join(cleaned)


def _fmt_plan(plan: list[dict[str, Any]]) -> str:
    """Format a plan list for prompt display."""
    if not plan:
        return "  (empty)"
    lines = []
    for i, step in enumerate(plan, 1):
        lines.append(f"  {i}. {step.get('step', step.get('action', str(step)))}")
    return "\n".join(lines)
