"""Evaluator — decides whether an execution trace is worth learning from."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from gleanchwah.types import (
    ExecutionTrace,
    LearningSignal,
    LearningSignalKind,
)

logger = logging.getLogger(__name__)

# Type alias for an LLM model factory: callable that takes a system prompt
# and user message and returns a text response.
ModelFactory = Callable[..., Any]


# Default system prompt for the evaluator LLM call.
EVALUATOR_SYSTEM_PROMPT = """You are a skill-learning evaluator for an AI agent.
Analyze the provided execution trace and decide whether it represents a reusable
skill pattern worth learning.

A trace is worth learning from when:
1. It solves a **repetitive or generalizable** task (not a one-off query).
2. It uses a **multi-step tool chain** (≥2 tools in sequence).
3. It demonstrates a **recovery from error** or adaptation.
4. It produces a **structured, repeatable workflow**.

Return a JSON object with exactly these fields:
- "kind": one of "new_skill", "skill_refine", "fact_memory", "ignore"
- "confidence": float between 0.0 and 1.0
- "reason": short explanation of your decision
- "proposed_skill_name": suggested kebab-case name if kind != "ignore", else null
- "proposed_category": one of "general", "development", "data", "writing", "research", "system"
"""


class Evaluator:
    """Evaluates execution traces and produces learning signals.

    The evaluator can use an LLM (via a model factory) for sophisticated
    analysis, or fall back to heuristic rules when no model is available.
    """

    def __init__(self) -> None:
        """Initialize the evaluator."""
        pass

    # ── Single-trace evaluation ────────────────────────────────────────

    def evaluate(
        self,
        trace: ExecutionTrace,
        model_factory: ModelFactory | None = None,
    ) -> LearningSignal:
        """Evaluate a single execution trace and produce a learning signal.

        Args:
            trace: The execution trace to evaluate.
            model_factory: Optional callable ``(system_prompt, user_msg) -> str``
                for LLM-based evaluation. When ``None``, heuristic rules are used.

        Returns:
            A ``LearningSignal`` indicating what to do with this trace.
        """
        if model_factory is not None:
            return self._evaluate_with_llm(trace, model_factory)
        return self._evaluate_heuristic(trace)

    # ── Batch evaluation ───────────────────────────────────────────────

    def evaluate_batch(
        self,
        traces: list[ExecutionTrace],
        model_factory: ModelFactory | None = None,
    ) -> list[LearningSignal]:
        """Evaluate multiple traces in batch.

        Args:
            traces: List of execution traces.
            model_factory: Optional LLM callable.

        Returns:
            A list of ``LearningSignal`` objects, one per trace.
        """
        if model_factory is not None:
            return self._evaluate_batch_with_llm(traces, model_factory)
        return [self._evaluate_heuristic(t) for t in traces]

    # ── Heuristic fallback ─────────────────────────────────────────────

    def _evaluate_heuristic(self, trace: ExecutionTrace) -> LearningSignal:
        """Heuristic-based evaluation without an LLM.

        Rules are evaluated from *most specific* to *most generic*:

        - ``error recovered`` (has errors in tool calls but trace success)
          → confidence 0.6, ``new_skill``.
        - ``repetition_pattern`` detected → confidence 0.7, ``skill_refine``.
        - ``tool_chain_length >= 2 (unique tools) AND success``
          → confidence 0.55, ``new_skill``.
        - single-tool success → ``ignore`` (0.2).
        - Otherwise → ``ignore`` with confidence 0.0.

        .. note::
            Previously the generic multi-tool rule ran *first*, which masked
            the more informative recovery/repetition signals (rule-order
            bug), and counted retried calls of the *same* tool as a
            "multi-step chain", saturating the skill library with trivial
            proposals.
        """
        tool_count = len(trace.tool_calls)
        tool_names = [tc.name for tc in trace.tool_calls]
        unique_tools = set(tool_names)
        has_errors = any(tc.error for tc in trace.tool_calls)
        recovered = has_errors and trace.success
        repeated = len(tool_names) != len(unique_tools)

        if recovered:
            return LearningSignal(
                kind=LearningSignalKind.new_skill,
                confidence=0.6,
                reason="Error was encountered and successfully recovered from.",
                proposed_category="general",
            )

        if repeated:
            return LearningSignal(
                kind=LearningSignalKind.skill_refine,
                confidence=0.7,
                reason="Same tool used repeatedly — pattern may need optimisation.",
                proposed_category="general",
            )

        if tool_count >= 2 and len(unique_tools) >= 2 and trace.success:
            return LearningSignal(
                kind=LearningSignalKind.new_skill,
                confidence=0.55,
                reason=(f"Multi-step tool chain ({tool_count} calls) completed successfully."),
                proposed_category="general",
            )

        if tool_count <= 1 and trace.success:
            return LearningSignal(
                kind=LearningSignalKind.ignore,
                confidence=0.2,
                reason="Single-tool call is too simple to warrant skill extraction.",
            )

        return LearningSignal(
            kind=LearningSignalKind.ignore,
            confidence=0.0,
            reason="Trace is too simple or not reusable.",
        )

    # ── LLM-based evaluation ───────────────────────────────────────────

    def _build_eval_prompt(self, trace: ExecutionTrace) -> str:
        """Build the user prompt for the LLM evaluator."""
        tool_summary = "\n".join(
            f"  - {tc.name}({tc.arguments}){' → error: ' + tc.error if tc.error else ''}"
            for tc in trace.tool_calls
        )

        return f"""Analyze this execution trace for learnability.

## Query
{trace.query}

## Plan Steps
{_fmt_plan(trace.plan)}

## Tool Calls
{tool_summary if tool_summary else "  (none)"}

## Response (preview)
{trace.response[:500] if trace.response else "(no response)"}

## Outcome
Success: {trace.success}
Error: {trace.error or "(none)"}
Tokens used: {trace.tokens_used}

Return a JSON object with: kind, confidence, reason, proposed_skill_name, proposed_category."""

    def _evaluate_with_llm(
        self,
        trace: ExecutionTrace,
        model_factory: ModelFactory,
    ) -> LearningSignal:
        """Evaluate a trace using an LLM."""
        try:
            user_prompt = self._build_eval_prompt(trace)
            result = model_factory(EVALUATOR_SYSTEM_PROMPT, user_prompt)

            parsed = self._parse_llm_response(result)
            return LearningSignal(
                kind=LearningSignalKind(parsed.get("kind", "ignore")),
                confidence=float(parsed.get("confidence", 0.0)),
                reason=parsed.get("reason", ""),
                proposed_skill_name=parsed.get("proposed_skill_name"),
                proposed_category=parsed.get("proposed_category", "general"),
            )
        except Exception as _exc:
            logger.exception("LLM evaluation failed, falling back to heuristics")
            return self._evaluate_heuristic(trace)

    def _evaluate_batch_with_llm(
        self,
        traces: list[ExecutionTrace],
        model_factory: ModelFactory,
    ) -> list[LearningSignal]:
        """Evaluate multiple traces with one LLM call (inline batch)."""
        if not traces:
            return []

        # For now, evaluate each independently via LLM
        return [self._evaluate_with_llm(t, model_factory) for t in traces]

    # ── Parsing helpers ────────────────────────────────────────────────

    @staticmethod
    def _parse_llm_response(raw: str) -> dict[str, Any]:
        """Parse a JSON response from the LLM evaluator.

        Tries to extract a JSON object from the response, handling
        possible markdown code fences.
        """
        text = raw.strip()
        # Strip markdown code fences if present
        if text.startswith("```"):
            # Find the first and last ```
            start = text.find("\n") + 1
            end = text.rfind("```")
            if end > start:
                text = text[start:end].strip()

        import json

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            logger.warning("Could not parse LLM evaluator response as JSON: %.120s", raw)
            return {"kind": "ignore", "confidence": 0.0, "reason": "Parse failed"}


def _fmt_plan(plan: list[dict[str, Any]]) -> str:
    """Format a plan list for display in prompts."""
    if not plan:
        return "  (empty)"
    lines = []
    for i, step in enumerate(plan, 1):
        lines.append(f"  {i}. {step.get('step', step.get('action', str(step)))}")
    return "\n".join(lines)
