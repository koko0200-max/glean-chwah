"""Selection Engine — GEP 选择引擎：3 种选择策略。

从带适应度的变异体（ScoredVariant）群体中挑选入选者：
    - elitism:    精英保留（按总分取前 N 名）；
    - tournament: 锦标赛选择（随机分组，组内取最优，可复现）；
    - roulette:   轮盘赌选择（按总分比例随机抽取，可复现）。

选择结果输出 SelectionResult：入选变异体 + 策略 + 说明，
供进化循环决定是否过 NudgeBridge 门控注册。

用法::

    engine = SelectionEngine(seed=42)
    result = engine.elitism(scored, top_k=2)
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from gleanchwah.learning.gep.fitness_evaluator import FitnessScore
from gleanchwah.learning.gep.mutation_engine import Variant

logger = logging.getLogger(__name__)


class SelectionStrategy(StrEnum):
    """选择策略枚举。"""

    elitism = "elitism"
    tournament = "tournament"
    roulette = "roulette"


@dataclass
class ScoredVariant:
    """带适应度的变异体：Variant + FitnessScore 的配对。"""

    variant: Variant
    fitness: FitnessScore


@dataclass
class SelectionResult:
    """选择结果。

    属性：
        strategy: 使用的选择策略。
        selected: 入选的 ScoredVariant 列表（按总分降序）。
        rejected_count: 被淘汰的个体数。
        detail: 选择过程说明。
        created_at: 选择时间（UTC ISO 字符串）。
    """

    strategy: SelectionStrategy
    selected: list[ScoredVariant] = field(default_factory=list)
    rejected_count: int = 0
    detail: str = ""
    created_at: str = ""


class SelectionEngine:
    """选择引擎：3 种策略从带适应度的变异体群体中挑选入选者。

    参数：
        seed: 基础随机种子（tournament / roulette 可复现）。
    """

    def __init__(self, seed: int = 0) -> None:
        self._seed = seed

    # ── 策略 1：精英保留 ─────────────────────────────────────────────────

    def elitism(self, scored: list[ScoredVariant], top_k: int = 1) -> SelectionResult:
        """精英保留：按加权总分排序，取前 top_k 名。"""
        ranked = self._rank(scored)
        selected = ranked[: max(1, top_k)]
        return SelectionResult(
            strategy=SelectionStrategy.elitism,
            selected=selected,
            rejected_count=len(ranked) - len(selected),
            detail=f"取总分前 {len(selected)} 名: "
            + ", ".join(f"{s.variant.variant_id[:24]}({s.fitness.total:.3f})" for s in selected),
            created_at=datetime.now(UTC).isoformat(),
        )

    # ── 策略 2：锦标赛选择 ───────────────────────────────────────────────

    def tournament(
        self,
        scored: list[ScoredVariant],
        winners: int = 1,
        group_size: int = 3,
    ) -> SelectionResult:
        """锦标赛选择：随机抽取 group_size 个个体比赛，胜者为入选者。

        重复直到选出 winners 个入选者（允许同一个体多次参赛，
        但只入选一次）。
        """
        if not scored:
            return SelectionResult(
                strategy=SelectionStrategy.tournament,
                selected=[],
                detail="群体为空",
                created_at=datetime.now(UTC).isoformat(),
            )
        rng = random.Random(f"{self._seed}:tournament:{len(scored)}:{winners}")
        selected: list[ScoredVariant] = []
        picked_ids: set[str] = set()

        while len(selected) < max(1, winners) and len(picked_ids) < len(scored):
            pool = [s for s in scored if s.variant.variant_id not in picked_ids]
            group = rng.sample(pool, min(group_size, len(pool)))
            winner = max(group, key=lambda s: s.fitness.total)
            selected.append(winner)
            picked_ids.add(winner.variant.variant_id)

        selected.sort(key=lambda s: s.fitness.total, reverse=True)
        return SelectionResult(
            strategy=SelectionStrategy.tournament,
            selected=selected,
            rejected_count=len(scored) - len(selected),
            detail=f"锦标赛(组大小={group_size}) 选出 {len(selected)} 名",
            created_at=datetime.now(UTC).isoformat(),
        )

    # ── 策略 3：轮盘赌选择 ───────────────────────────────────────────────

    def roulette(self, scored: list[ScoredVariant], winners: int = 1) -> SelectionResult:
        """轮盘赌选择：按总分比例随机抽取入选者（不放回）。

        若所有个体总分均为 0，则退化为均匀随机抽取。
        """
        if not scored:
            return SelectionResult(
                strategy=SelectionStrategy.roulette,
                selected=[],
                detail="群体为空",
                created_at=datetime.now(UTC).isoformat(),
            )
        rng = random.Random(f"{self._seed}:roulette:{len(scored)}:{winners}")
        pool = list(scored)
        selected: list[ScoredVariant] = []

        for _ in range(min(max(1, winners), len(pool))):
            total = sum(s.fitness.total for s in pool)
            if total <= 0:
                idx = rng.randrange(len(pool))
            else:
                pick = rng.random() * total
                acc = 0.0
                idx = len(pool) - 1
                for i, s in enumerate(pool):
                    acc += s.fitness.total
                    if acc >= pick:
                        idx = i
                        break
            selected.append(pool.pop(idx))

        selected.sort(key=lambda s: s.fitness.total, reverse=True)
        return SelectionResult(
            strategy=SelectionStrategy.roulette,
            selected=selected,
            rejected_count=len(scored) - len(selected),
            detail=f"轮盘赌选出 {len(selected)} 名",
            created_at=datetime.now(UTC).isoformat(),
        )

    # ── 内部 ─────────────────────────────────────────────────────────────

    @staticmethod
    def _rank(scored: list[ScoredVariant]) -> list[ScoredVariant]:
        """按加权总分降序排序（总分相同按 variant_id 保证确定性）。"""
        return sorted(
            scored,
            key=lambda s: (-s.fitness.total, s.variant.variant_id),
        )
