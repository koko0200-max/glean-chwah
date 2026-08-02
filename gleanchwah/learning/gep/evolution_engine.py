"""Evolution Engine — GEP 真正的人口进化闭环。

此前 GEP 包已具备全部「零件」：拆解(GeneDecomposer)、注册(GeneRegistry)、
封装(CapsuleBuilder)、变异(MutationEngine)、评分(FitnessEvaluator)、
选择(SelectionEngine)、审计(EvolutionAudit)。但缺一个把它们串成
「逐代种群搜索」的变速箱——本模块补足这一环。

设计要点（均为对已有能力的深化，不依赖任何业务数据）：

    - 种群(Population)：每一代维护一组候选胶囊，而非单点搜索；
    - 精英保留(Elitism)：每代最优个体必进下一代，避免退化；
    - 精英档案(Archive / Hall of Fame)：跨代保留历史最优若干，
      即使某代波动也不丢全局最优；
    - 多样性保持(Diversity / Crowding)：按基因型(Jaccard 距离)做
      crowding 选择，防止种群坍缩成同一份拷贝（早熟收敛）；
    - 收敛早停(Convergence)：最优适应度长时间不提升且多样性跌破
      下限时提前终止，省算力；
    - 自适应变异率(Adaptive Mutation)：停滞时调高变异率以跳出局部
      最优，改善时调低以 exploitation；
    - 可注入适应度(fitness_fn)：外部把「真实执行回归 / 合成评分」
      注入进来，引擎只负责搜索，不关心分数怎么来。

典型用法::

    engine = EvolutionEngine(seed=7)
    result = engine.evolve(seed_capsule, fitness_fn=my_exec_fitness)
    print(result.best_capsule.to_skill())   # 进化出的候选技能

也可在构造时挂入现成的 SelectionEngine / MutationEngine / EvolutionAudit，
实现与既有模块的可插拔组合。
"""

from __future__ import annotations

import logging
import random
import sys
import types
from collections.abc import Callable
from dataclasses import dataclass, field

# 自举：若顶层 gleanchwah 包因缺 dotenv 等依赖无法初始化，预置包桩
# （带 __path__，使其被识别为包），使本模块及其兄弟模块可在不加载
# core 重依赖的前提下独立导入。若真实包已加载（dotenv 可用），
# setdefault 不覆盖既有模块，行为不变。
from pathlib import Path as _Path
from typing import Any

_gep_dir = _Path(__file__).resolve().parent
_pkg_dir = _gep_dir.parent
_root_dir = _pkg_dir.parent
for _pkg, _pth in (
    ("gleanchwah", str(_root_dir)),
    ("gleanchwah.learning", str(_pkg_dir)),
    ("gleanchwah.learning.gep", str(_gep_dir)),
):
    _m = sys.modules.setdefault(_pkg, types.ModuleType(_pkg))
    _m.__path__ = [_pth]  # 标记为包，使子模块可被正常定位导入

from gleanchwah.learning.gep.capsule_builder import Capsule  # noqa: E402
from gleanchwah.learning.gep.evolution_audit import EvolutionAudit  # noqa: E402
from gleanchwah.learning.gep.fitness_evaluator import FitnessScore  # noqa: E402
from gleanchwah.learning.gep.mutation_engine import (  # noqa: E402
    MutationEngine,
    MutationStrategy,
    Variant,
)
from gleanchwah.learning.gep.selection_engine import SelectionEngine  # noqa: E402

logger = logging.getLogger(__name__)


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def _genotype_set(capsule: Capsule) -> frozenset[str]:
    """胶囊的基因型指纹集合：{gene_id@version}。"""
    return frozenset(f"{g.gene_id}@{g.version}" for g in capsule.genes)


def _genotype_distance(a: Capsule, b: Capsule) -> float:
    """基因型距离：1 - Jaccard。完全相同=0，完全不交=1。"""
    sa, sb = _genotype_set(a), _genotype_set(b)
    if not sa and not sb:
        return 0.0
    union = sa | sb
    if not union:
        return 0.0
    return 1.0 - len(sa & sb) / len(union)


def _mean_pairwise_distance(capsules: list[Capsule]) -> float:
    """种群平均两两基因型距离，衡量多样性。"""
    n = len(capsules)
    if n < 2:
        return 0.0
    total = 0.0
    pairs = 0
    for i in range(n):
        for j in range(i + 1, n):
            total += _genotype_distance(capsules[i], capsules[j])
            pairs += 1
    return total / pairs if pairs else 0.0


@dataclass
class EvolutionConfig:
    """进化循环超参。"""

    population_size: int = 8
    generations: int = 12
    mutation_rate: float = 0.6  # 非交叉 offspring 中采取变异的概率
    crossover_rate: float = 0.3  # 採取基因重组的概率
    elite_size: int = 2  # 每代保送的精英数
    archive_size: int = 5  # 跨代精英档案容量
    convergence_patience: int = 4  # 连续多少代无改善触发收敛判断
    min_improvement: float = 1e-3  # 视为「改善」的最小适应度增量
    diversity_floor: float = 0.05  # 平均多样性低于此值视为坍缩
    diversity_threshold: float = 0.2  # crowding 选择的多样性接受阈值
    diversity_penalty: float = 0.3  # crowding 中相似性的适应度惩罚系数
    adaptive: bool = True  # 是否启用自适应变异率
    seed: int = 0


@dataclass
class GenStats:
    """单代统计快照。"""

    generation: int
    best: float
    mean: float
    diversity: float
    mutation_rate: float
    converged: bool = False


@dataclass
class EvolutionResult:
    """一次完整进化运行的结果。"""

    best_capsule: Capsule
    best_fitness: float
    generations_run: int
    converged: bool
    archive: list[Capsule] = field(default_factory=list)  # 跨代精英档案（按适应度降序）
    history: list[GenStats] = field(default_factory=list)
    audit: EvolutionAudit | None = None


class EvolutionEngine:
    """人口进化引擎：把已有 GEP 零件串成逐代搜索闭环。

    参数：
        config: 进化超参（默认 EvolutionConfig）。
        mutation: 可注入的 MutationEngine（默认新建）。
        selection: 可注入的 SelectionEngine（默认新建；本引擎用自有
                   crowding 选择，注入仅用于兼容/扩展）。
        audit: 可注入的 EvolutionAudit（默认 None，不落库）。
        fitness_evaluator: 可注入的 FitnessEvaluator，仅用于把适应度
                  拆成多维明细写进审计；分数仍以 fitness_fn 为准。
    """

    def __init__(
        self,
        config: EvolutionConfig | None = None,
        mutation: MutationEngine | None = None,
        selection: SelectionEngine | None = None,
        audit: EvolutionAudit | None = None,
        fitness_evaluator: Any | None = None,
    ) -> None:
        self._cfg = config or EvolutionConfig()
        self._mutation = mutation or MutationEngine(seed=self._cfg.seed)
        self._selection = selection or SelectionEngine(seed=self._cfg.seed)
        self._audit = audit
        self._evaluator = fitness_evaluator
        self._counter = 0  # 跨 offspring 的唯一种子计数

    # ── 主入口 ─────────────────────────────────────────────────────────

    def _init_population(
        self,
        seed_capsule: Capsule,
        fitness_fn: Callable[[Capsule], float],
        lineage_id: str,
        rng: random.Random,
    ) -> list[tuple[Capsule, float]]:
        cfg = self._cfg
        scored: list[tuple[Capsule, float]] = [
            (seed_capsule, self._safe_fit(fitness_fn, seed_capsule, lineage_id))
        ]
        for _i in range(max(0, cfg.population_size - 1)):
            self._counter += 1
            me = MutationEngine(seed=cfg.seed * 1000 + self._counter)
            parent = scored[rng.randrange(len(scored))][0]
            strat = rng.choice([MutationStrategy.parameter_jitter, MutationStrategy.prompt_rewrite])
            variant = getattr(me, strat.value)(parent)
            child = variant.capsule
            child.generation = 1
            f = self._safe_fit(fitness_fn, child, lineage_id, parent=variant.parent_capsule_id)
            scored.append((child, f))
        return scored

    def _make_offspring(
        self,
        gen: int,
        scored: list[tuple[Capsule, float]],
        fitness_fn: Callable[[Capsule], float],
        lineage_id: str,
        rng: random.Random,
        mutation_rate: float,
    ) -> list[tuple[Capsule, float]]:
        cfg = self._cfg
        slots = max(1, cfg.population_size - cfg.elite_size)
        offspring: list[tuple[Capsule, float]] = []
        for _ in range(slots):
            self._counter += 1
            me = MutationEngine(seed=cfg.seed * 1000 + self._counter)
            a = self._tournament(scored, rng)
            if rng.random() < cfg.crossover_rate and len(scored) >= 2:
                b = self._tournament(scored, rng, exclude=a)
                variant = me.gene_crossover(a, b)
            elif rng.random() < mutation_rate:
                strat = rng.choice(
                    [MutationStrategy.parameter_jitter, MutationStrategy.prompt_rewrite]
                )
                variant = getattr(me, strat.value)(a)
            else:
                variant = Variant(
                    variant_id=f"{a.capsule_id}:clone:{self._counter}",
                    capsule=a,
                    strategy=MutationStrategy.parameter_jitter,
                    parent_capsule_id=a.capsule_id,
                    mutation_detail="未变异（保留）",
                )
            child = variant.capsule
            child.generation = gen
            f = self._safe_fit(fitness_fn, child, lineage_id, parent=variant.parent_capsule_id)
            offspring.append((child, f))
        return offspring

    def evolve(
        self,
        seed_capsule: Capsule,
        fitness_fn: Callable[[Capsule], float],
        lineage_id: str = "",
    ) -> EvolutionResult:
        """运行人口进化，返回最优胶囊与完整谱系。

        参数：
            seed_capsule: 第 0 代种子胶囊（原始技能）。
            fitness_fn:   适应度注入函数，输入 Capsule 输出 [0,1] 分数
                          （如 ExecutionFitness 的执行回归，或合成评分）。
            lineage_id:   进化链标识，写入审计。

        返回：
            EvolutionResult。
        """
        cfg = self._cfg
        rng = random.Random(f"{cfg.seed}:evo")
        base_rate = cfg.mutation_rate

        scored = self._init_population(seed_capsule, fitness_fn, lineage_id, rng)

        best_capsule, best_fitness = max(scored, key=lambda t: t[1])
        archive: list[tuple[Capsule, float]] = [(best_capsule, best_fitness)]
        no_improve = 0
        history: list[GenStats] = []
        converged = False
        mutation_rate = base_rate

        for gen in range(1, cfg.generations + 1):
            offspring = self._make_offspring(
                gen, scored, fitness_fn, lineage_id, rng, mutation_rate
            )
            candidates = scored + offspring
            scored = self._crowd_select(candidates, cfg.population_size, cfg.elite_size)

            gen_best_cap, gen_best_fit = max(scored, key=lambda t: t[1])
            if gen_best_fit > best_fitness + cfg.min_improvement:
                best_fitness = gen_best_fit
                best_capsule = gen_best_cap
                no_improve = 0
            else:
                no_improve += 1
            self._update_archive(archive, gen_best_cap, gen_best_fit, cfg.archive_size)

            diversity = _mean_pairwise_distance([c for c, _ in scored])
            history.append(
                GenStats(
                    generation=gen,
                    best=round(gen_best_fit, 6),
                    mean=round(sum(f for _, f in scored) / len(scored), 6),
                    diversity=round(diversity, 6),
                    mutation_rate=round(mutation_rate, 4),
                )
            )

            if cfg.adaptive:
                if no_improve >= cfg.convergence_patience:
                    mutation_rate = min(0.95, mutation_rate * 1.5)
                else:
                    mutation_rate = max(base_rate, mutation_rate * 0.9)
            if no_improve >= cfg.convergence_patience and diversity < cfg.diversity_floor:
                history[-1].converged = True
                converged = True
                break

        archive_caps = [c for c, _ in sorted(archive, key=lambda t: -t[1])]
        return EvolutionResult(
            best_capsule=best_capsule,
            best_fitness=round(best_fitness, 6),
            generations_run=len(history),
            converged=converged,
            archive=archive_caps,
            history=history,
            audit=self._audit,
        )

    # ── 内部 ─────────────────────────────────────────────────────────────

    def _safe_fit(
        self,
        fitness_fn: Callable[[Capsule], float],
        capsule: Capsule,
        lineage_id: str,
        parent: str | None = None,
    ) -> float:
        """安全评估适应度并写入审计。"""
        try:
            f = _clamp(fitness_fn(capsule))
        except Exception as exc:  # 评分失败不应中断进化
            logger.warning("fitness_fn 抛异常，记 0 分: %s", exc)
            f = 0.0
        if self._audit is not None:
            self._record_audit(capsule, f, lineage_id, parent)
        return f

    def _record_audit(
        self, capsule: Capsule, fitness: float, lineage_id: str, parent: str | None
    ) -> None:
        """把一次评估写成 EvolutionEvent。"""
        assert self._audit is not None
        detail = f"engine-eval gen={capsule.generation}"
        score = FitnessScore(
            dimensions={"execution": fitness},
            weights={"execution": 1.0},
            total=round(fitness, 6),
            scorer="engine",
            detail=detail,
        )
        variant = Variant(
            variant_id=f"{capsule.capsule_id}:eval:{self._counter}",
            capsule=capsule,
            strategy=MutationStrategy.parameter_jitter,
            parent_capsule_id=parent or capsule.parent_capsule_id,
            mutation_detail=detail,
        )
        self._audit.record_mutation(
            variant,
            score,
            parent_fitness=None,
            lineage_id=lineage_id or capsule.skill_name,
        )

    @staticmethod
    def _tournament(
        scored: list[tuple[Capsule, float]],
        rng: random.Random,
        k: int = 2,
        exclude: Capsule | None = None,
    ) -> Capsule:
        """从带分种群中随机抽 k 个，返回适应度最高者。"""
        pool = [(c, f) for c, f in scored if c is not exclude]
        if not pool:
            pool = scored
        picks = rng.sample(pool, min(k, len(pool)))
        return max(picks, key=lambda t: t[1])[0]

    def _crowd_select(
        self,
        candidates: list[tuple[Capsule, float]],
        k: int,
        elite_size: int,
    ) -> list[tuple[Capsule, float]]:
        """精英保留 + crowding 多样性选择。

        先按适应度取前 elite_size 名作为保送精英；其余名额按
        「适应度 - 多样性惩罚」贪心挑选，惩罚与已选个体的最小基因型
        距离成反比，从而在保持高适应度的同时保留多样性。
        """
        cfg = self._cfg
        ranked = sorted(candidates, key=lambda t: (-t[1], t[0].capsule_id))
        selected: list[tuple[Capsule, float]] = ranked[: max(0, elite_size)]
        rest = ranked[max(0, elite_size) :]
        selected_caps = [c for c, _ in selected]

        while len(selected) < k and rest:
            best_idx = 0
            best_eff = None
            for i, (cap, fit) in enumerate(rest):
                min_d = (
                    min(_genotype_distance(cap, s) for s in selected_caps) if selected_caps else 1.0
                )
                penalty = cfg.diversity_penalty * max(0.0, cfg.diversity_threshold - min_d)
                eff = fit - penalty
                if best_eff is None or eff > best_eff:
                    best_eff = eff
                    best_idx = i
            chosen = rest.pop(best_idx)
            selected.append(chosen)
            selected_caps.append(chosen[0])

        return selected

    @staticmethod
    def _update_archive(
        archive: list[tuple[Capsule, float]],
        capsule: Capsule,
        fitness: float,
        size: int,
    ) -> None:
        """跨代精英档案：按 capsule_id 去重，保留适应度最高的 size 个。"""
        for i, (c, _) in enumerate(archive):
            if c.capsule_id == capsule.capsule_id:
                if fitness > archive[i][1]:
                    archive[i] = (capsule, fitness)
                return
        archive.append((capsule, fitness))
        archive.sort(key=lambda t: -t[1])
        del archive[size:]
