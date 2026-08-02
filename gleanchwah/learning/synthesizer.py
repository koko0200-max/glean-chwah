"""Synthesizer — merge parallel task results into a coherent response.

When the orchestrator executes multiple sub-tasks in parallel (e.g.
data analysis → anomaly detection → forecasting), the raw results need
to be merged into a single report.  The Synthesizer does this with
optional LLM rewriting for fluency.
"""

from __future__ import annotations

import logging
from typing import Any

from gleanchwah.types import Task

logger = logging.getLogger(__name__)


class Synthesizer:
    """Merge parallel task outputs into a unified response.

    Usage::

        synth = Synthesizer(model_factory)
        result = await synth.merge(
            query="Analyze supply chain",
            tasks=[task1, task2, task3],
            style="report",
        )
    """

    def __init__(self, model_factory: Any = None, max_response_len: int = 3000) -> None:
        self._mf = model_factory
        self._max_len = max_response_len

    async def merge(
        self,
        query: str,
        tasks: list[Task],
        style: str = "report",
        context: dict[str, Any] | None = None,
    ) -> str:
        """Synthesize task results into a coherent response.

        Args:
            query: Original user query.
            tasks: List of completed/failed tasks with results.
            style: "report", "summary", "bullet", or "raw".
            context: Extra context for LLM synthesis.
        """
        completed = [t for t in tasks if t.status.value == "completed" and t.result]
        failed = [t for t in tasks if t.status.value == "failed"]

        if not completed and not failed:
            return f"No results available for: {query}"

        # For simple merges without LLM, concatenate with section headers
        if style == "raw" or self._mf is None:
            return self._simple_merge(query, completed, failed)

        # Structured merge: title + sections
        parts = [f"## {query}\n"]

        for i, task in enumerate(completed, 1):
            agent_label = task.agent_id.replace("-", " ").title()
            parts.append(f"### {i}. {agent_label}")
            parts.append(task.result.strip() if task.result else "_No output_")
            parts.append("")

        if failed:
            parts.append("### ⚠️ Errors")
            for task in failed:
                parts.append(f"- **{task.agent_id}**: {task.error or 'Unknown error'}")
            parts.append("")

        merged = "\n".join(parts)

        # If LLM is available, use it to polish
        if self._mf and len(merged) > 200:
            try:
                polished = await self._polish(merged, style)
                return polished[: self._max_len]
            except Exception as _exc:
                logger.debug("LLM polish failed, returning raw merge")

        return merged[: self._max_len]

    def _simple_merge(self, query: str, completed: list[Task], failed: list[Task]) -> str:
        lines = [
            f"Results for '{query}':\n",
            *[f"[{task.agent_id}] {task.result[:200]}" for task in completed[:5] if task.result],
        ]
        if failed:
            lines.append(f"\n{len(failed)} task(s) failed.")
        return "\n".join(lines)[: self._max_len]

    async def _polish(self, text: str, style: str) -> str:
        """Use LLM to polish the raw merge."""
        prompt = f"""Polish this multi-agent synthesis into a coherent {style}.

Style guidelines:
- report: professional, structured, with data highlights
- summary: concise, bullet-pointable, 3-5 key takeaways
- bullet: markdown bullet list only

Raw synthesis:
{text[:2000]}

Polished {style}:"""

        response = await self._mf.chat(
            provider="mock",
            model="mock-model",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=1024,
        )
        return response
