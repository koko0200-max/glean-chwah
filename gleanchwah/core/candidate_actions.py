"""CandidateActions — D4 候选动作。

借鉴 D3D-VLP §3.4 的 candidate actions：
推理时生成多个候选动作，评估后选最优，而非贪心执行单一动作。
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class CandidateAction:
    """一个候选动作。"""

    name: str
    args: dict[str, Any] = field(default_factory=dict)
    expected_utility: float = 0.0
    rationale: str = ""
    source: str = "generated"  # generated / retrieved / learned


class CandidateActionGenerator:
    """候选动作生成器：多策略生成 + 评估 + 选择。

    Usage::

        gen = CandidateActionGenerator()
        candidates = gen.generate(context="user query", available_tools=["search", "calc"])
        best = gen.select_best(candidates)
    """

    def __init__(
        self,
        max_candidates: int = 5,
        exploration_rate: float = 0.1,
        rng: random.Random | None = None,
    ) -> None:
        self._max_candidates = max_candidates
        self._exploration_rate = exploration_rate
        self._rng = rng or random.Random()

    def generate(
        self,
        context: str,
        available_tools: list[str] | None = None,
        history: list[dict[str, Any]] | None = None,
    ) -> list[CandidateAction]:
        """生成候选动作集。"""
        candidates: list[CandidateAction] = []
        available_tools = available_tools or []

        for tool in available_tools[: self._max_candidates]:
            candidates.append(
                CandidateAction(
                    name=tool,
                    args={"context": context},
                    source="generated",
                )
            )

        if history:
            for h in history[-3:]:
                if "action" in h:
                    candidates.append(
                        CandidateAction(
                            name=h["action"],
                            args=h.get("args", {}),
                            source="retrieved",
                        )
                    )

        return candidates[: self._max_candidates]

    def evaluate(
        self,
        candidates: list[CandidateAction],
        context: str,
        scorer: Any = None,
    ) -> list[CandidateAction]:
        """评估每个候选动作的期望效用。"""
        for cand in candidates:
            if scorer:
                try:
                    cand.expected_utility = float(scorer(cand, context))
                except Exception as e:
                    logger.warning("Scorer failed for %s: %s", cand.name, e)
                    cand.expected_utility = self._heuristic_score(cand, context)
            else:
                cand.expected_utility = self._heuristic_score(cand, context)
        return candidates

    def select_best(
        self,
        candidates: list[CandidateAction],
        exploit_only: bool = False,
    ) -> CandidateAction | None:
        """选择最优动作，支持 epsilon-greedy 探索。"""
        if not candidates:
            return None
        sorted_cands = sorted(candidates, key=lambda c: c.expected_utility, reverse=True)
        if not exploit_only and self._rng.random() < self._exploration_rate:
            return self._rng.choice(candidates)
        return sorted_cands[0]

    @staticmethod
    def _heuristic_score(action: CandidateAction, context: str) -> float:
        """启发式评分：名称匹配度 + 来源权重。"""
        score = 0.0
        ctx_lower = context.lower()
        name_lower = action.name.lower()
        for word in ctx_lower.split():
            if word in name_lower:
                score += 0.1
        source_weights = {"learned": 0.3, "retrieved": 0.2, "generated": 0.1}
        score += source_weights.get(action.source, 0.0)
        return min(score, 1.0)


__all__ = ["CandidateAction", "CandidateActionGenerator"]
