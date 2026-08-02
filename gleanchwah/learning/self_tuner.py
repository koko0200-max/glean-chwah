"""拾遗自我调教进化闭环（GEP + Nudge Bridge + 可选本地小模型评分）。

本模块把 GEP 七件套、Nudge 硬门控、可选 LLM 评分串成一条可直接调用的
「自我调教」流水线，供 CLI 的 ``gleanchwah evolve`` 命令与其他上层调用复用。

设计约束：
- 与 NudgeBridge 解耦（鸭子类型注入，不硬依赖具体实现）。
- LLM 评分可选：本地 llama.cpp server 不可用时自动回退启发式评分。
- 默认数据目录 ``~/.gleanchwah/data/``，与项目其他模块一致。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

from gleanchwah.learning.gep.capsule_builder import CapsuleBuilder  # noqa: E402
from gleanchwah.learning.gep.evolution_audit import EvolutionAudit  # noqa: E402
from gleanchwah.learning.gep.fitness_evaluator import FitnessEvaluator, LLMScorer  # noqa: E402
from gleanchwah.learning.gep.gene_decomposer import GeneDecomposer  # noqa: E402
from gleanchwah.learning.gep.gene_registry import GeneRegistry  # noqa: E402
from gleanchwah.learning.gep.mutation_engine import MutationEngine  # noqa: E402
from gleanchwah.learning.gep.selection_engine import SelectionEngine  # noqa: E402

DEFAULT_DATA_DIR = Path.home() / ".gleanchwah" / "data"
LOCAL_LLM_BASE_URL = "http://127.0.0.1:8399/v1"


@dataclass
class EvolutionStepResult:
    """单代进化结果。"""

    generation: int
    strategy: str
    capsule_id: str
    parent_fitness: float | None
    fitness: float
    scorer: str  # heuristic / llm
    gate_passed: bool
    gate_reason: str


@dataclass
class EvolutionReport:
    """一次自我调教的完整报告。"""

    skill_name: str
    initial_genes: int
    steps: list[EvolutionStepResult] = field(default_factory=list)
    final_fitness: float = 0.0
    real_metrics: dict | None = None  # 真实运行指标（若测得）

    @property
    def fitness_trend(self) -> list[float]:
        return [s.fitness for s in self.steps]


def _normalize_skill(skill: Any) -> Any:
    """兼容 SkillSystem 的 Skill 与轻量 mock 对象。"""
    return skill


class SelfTuner:
    """自我调教器：对一个技能执行 N 代 GEP 进化。

    Args:
        nudge_bridge: 可选 Nudge 硬门控（任何含 ``gate(skill, confidence)`` 的对象）。
        use_llm: 是否尝试用本地小模型评分（不可用时自动回退启发式）。
        llm_base_url: 本地 LLM 的 OpenAI 兼容地址。
        db_path: GEP 数据库路径。
        seed: 变异/选择的随机种子（保证可复现）。
    """

    def __init__(
        self,
        nudge_bridge: Any = None,
        use_llm: bool = False,
        llm_base_url: str = LOCAL_LLM_BASE_URL,
        db_path: str | Path | None = None,
        seed: int | None = None,
        use_engine: bool = False,
    ) -> None:
        self._nudge = nudge_bridge
        self._db_path = str(db_path or (DEFAULT_DATA_DIR / "gep.db"))
        # 进化搜索后端开关：True 时把基因搜索委托给 EvolutionEngine
        # （人口搜索 + 多样性保持 + 收敛早停），而非旧的单点 top-1 精英循环。
        # 默认 False 保持行为完全不变，旧测试/CLI 不受影响。
        self._use_engine = bool(use_engine)
        self._seed = seed if seed is not None else 0
        # evolve() 期间写入的真实指标基线（success_rate/latency/feedback），
        # 供 use_engine 模式下的 fitness_fn 把「真实执行信号」注入搜索曲面。
        self._baseline: tuple[float, float, float] | None = None
        self._decomposer = GeneDecomposer()
        self._builder = CapsuleBuilder()
        # 引擎要求 int 种子；None 统一回退为 0（保持可复现语义）
        self._mutator = MutationEngine(seed=seed if seed is not None else 0)
        self._selector = SelectionEngine(seed=seed if seed is not None else 0)
        self._registry = GeneRegistry(db_path=self._db_path)
        self._audit = EvolutionAudit(db_path=self._db_path)

        scorer = None
        if use_llm:
            try:
                scorer = LLMScorer(base_url=llm_base_url, model="qwen3-4b")
            except Exception as _exc:
                logger.debug(
                    "LLM scorer init failed, falling back to heuristic scoring", exc_info=True
                )
                scorer = None  # 构造失败则回退启发式
        self._evaluator = FitnessEvaluator(quality_scorer=scorer)

    def _measure_real_metrics(
        self, skill: Any, probes: list | None, report: EvolutionReport
    ) -> tuple[float, float, float]:
        try:
            from gleanchwah.learning.real_metrics import measure_skill

            m = measure_skill(skill, probes=probes)
            if m is not None:
                report.real_metrics = {
                    "success_rate": m.success_rate,
                    "latency_ms": m.latency_ms,
                    "feedback": m.feedback,
                    "cases_run": m.cases_run,
                }
                return m.success_rate, m.latency_ms, m.feedback
        except Exception as _exc:
            logger.debug("Non-critical error in self_tuner", exc_info=True)
        return None  # type: ignore[return-value]

    def _run_one_generation(
        self,
        gen: int,
        parent: Any,
        parent_fitness: float | None,
        strategies: tuple[str, ...],
        success_rate: float,
        latency_ms: float,
        feedback: float,
        genes: list,
        report: EvolutionReport,
    ) -> tuple[Any, float | None, bool]:
        candidates = []
        for strat in strategies:
            fn = getattr(self._mutator, strat, None)
            if fn is None:
                continue
            candidates.append((strat, fn(parent)))
        if not candidates:
            return parent, parent_fitness, True

        scored = []
        for strat, variant in candidates:
            fitness = self._evaluator.evaluate(
                variant,
                success_rate=success_rate,
                latency_ms=latency_ms,
                feedback=feedback,
            )
            scored.append((strat, variant, fitness))

        best_strat, best_variant, best_fitness = max(scored, key=lambda x: x[2].total)

        gate_passed, gate_reason = True, ""
        if self._nudge is not None:
            gate = self._nudge.gate(best_variant.capsule.to_skill(), confidence=best_fitness.total)
            gate_passed = gate.passed
            gate_reason = getattr(gate, "reason", "") or ""

        self._audit.record_mutation(
            best_variant,
            best_fitness,
            parent_fitness=parent_fitness,
            gate_passed=gate_passed,
            gate_reason=gate_reason,
            lineage_id=genes[0].lineage_id if genes else "",
        )

        report.steps.append(
            EvolutionStepResult(
                generation=gen,
                strategy=best_strat,
                capsule_id=best_variant.capsule.capsule_id,
                parent_fitness=parent_fitness,
                fitness=best_fitness.total,
                scorer=best_fitness.scorer,
                gate_passed=gate_passed,
                gate_reason=gate_reason,
            )
        )

        if not gate_passed:
            return parent, parent_fitness, True

        for g in best_variant.capsule.genes:
            self._registry.register(g)
        return best_variant.capsule, best_fitness.total, False

    def evolve(
        self,
        skill: Any,
        generations: int = 3,
        success_rate: float = 0.85,
        latency_ms: float = 120.0,
        feedback: float = 0.8,
        strategies: tuple[str, ...] = ("parameter_jitter", "prompt_rewrite"),
        use_real_metrics: bool = True,
        probes: list | None = None,
        use_engine: bool | None = None,
    ) -> EvolutionReport:
        """执行 N 代进化，返回完整报告。

        Args:
            skill: 待调教技能（SkillSystem 的 Skill 或含同名属性的对象）。
            generations: 进化代数。
            success_rate / latency_ms / feedback: 适应度评估的运行指标（默认值，
                当真实测量不可用时回退使用）。
            strategies: 每代候选变异策略。
            use_real_metrics: 是否先实际运行技能测真实指标（默认 True）。
            probes: 可选自定义探测用例。
        """
        report = EvolutionReport(skill_name=skill.name, initial_genes=0)

        if use_real_metrics:
            measured = self._measure_real_metrics(skill, probes, report)
            if measured is not None:
                success_rate, latency_ms, feedback = measured

        self._baseline = (float(success_rate), float(latency_ms), float(feedback))

        genes = self._decomposer.decompose(skill)
        report.initial_genes = len(genes)
        for g in genes:
            self._registry.register(g)

        parent = self._builder.build(skill.name, genes, generation=0)
        parent_fitness: float | None = None

        engine_on = self._use_engine if use_engine is None else bool(use_engine)
        if engine_on:
            parent, parent_fitness = self._evolve_with_engine(
                skill, parent, genes, report, parent_fitness, strategies
            )
            report.final_fitness = parent_fitness if parent_fitness is not None else 0.0
            return report

        for gen in range(1, generations + 1):
            parent, parent_fitness, stop = self._run_one_generation(
                gen,
                parent,
                parent_fitness,
                strategies,
                success_rate,
                latency_ms,
                feedback,
                genes,
                report,
            )
            if stop:
                break

        report.final_fitness = parent_fitness if parent_fitness is not None else 0.0
        return report

    # ── 引擎后端（use_engine=True 时接管基因搜索）────────────────────────────

    def _evolve_with_engine(
        self,
        skill: Any,
        seed_capsule: Any,
        genes: list,
        report: EvolutionReport,
        parent_fitness: float | None,
        strategies: tuple[str, ...],
    ) -> tuple[Any, float | None]:
        """用 EvolutionEngine 做人口搜索，代替旧的单点 top-1 精英循环。

        这是把**沉睡的 EvolutionEngine** 接入实际进化链的唯一改动点：SelfTuner
        负责拆解/注册/门控/审计，搜索本身交给 EvolutionEngine（多样性保持 +
        跨代精英档案 + 收敛早停）。fitness_fn 用 evolve() 期间采集到的「真实指标
        基线」(self._baseline) 把执行信号注入搜索曲面——即「执行→账本→适应度→
        进化」闭环真正驱动搜索方向。
        """
        from .gep.evolution_engine import EvolutionConfig, EvolutionEngine
        from .gep.mutation_engine import MutationStrategy, Variant

        sr, lat, fb = self._baseline or (0.85, 120.0, 0.8)
        engine = EvolutionEngine(config=EvolutionConfig(seed=self._seed))

        def _fit(capsule: Any) -> float:
            v = Variant(
                variant_id=f"{capsule.capsule_id}:fit",
                capsule=capsule,
                strategy=MutationStrategy.parameter_jitter,
                parent_capsule_id=capsule.capsule_id,
                mutation_detail="self-rotate",
            )
            return self._evaluator.evaluate(v, success_rate=sr, latency_ms=lat, feedback=fb).total

        lineage = genes[0].lineage_id if genes else skill.name
        result = engine.evolve(seed_capsule, _fit, lineage_id=lineage)
        best_capsule = result.best_capsule
        best_variant = Variant(
            variant_id=best_capsule.capsule_id,
            capsule=best_capsule,
            strategy=MutationStrategy.parameter_jitter,
            parent_capsule_id=seed_capsule.capsule_id,
            mutation_detail="engine-best",
        )
        fitness = self._evaluator.evaluate(
            best_variant, success_rate=sr, latency_ms=lat, feedback=fb
        )

        # Nudge 硬门控
        gate_passed, gate_reason = True, ""
        if self._nudge is not None:
            gate = self._nudge.gate(best_variant.capsule.to_skill(), confidence=fitness.total)
            gate_passed = gate.passed
            gate_reason = getattr(gate, "reason", "") or ""

        # 审计留痕
        self._audit.record_mutation(
            best_variant,
            fitness,
            parent_fitness=parent_fitness,
            gate_passed=gate_passed,
            gate_reason=gate_reason,
            lineage_id=lineage,
        )
        report.steps.append(
            EvolutionStepResult(
                generation=1,
                strategy="engine_population",
                capsule_id=best_capsule.capsule_id,
                parent_fitness=parent_fitness,
                fitness=fitness.total,
                scorer=fitness.scorer,
                gate_passed=gate_passed,
                gate_reason=gate_reason,
            )
        )
        if not gate_passed:
            # 门控拦截：不采纳引擎结果，但已留痕；回退到种子（不退化）
            return seed_capsule, parent_fitness
        # 子代注册基因
        for g in best_capsule.genes:
            self._registry.register(g)
        return best_capsule, fitness.total

    def _decide_and_evolve(
        self,
        skill: str,
        s: dict,
        bridge: Any,
        plan: RotationPlan,
        min_runs: int,
        fitness_floor: float,
        success_floor: float,
        auto_evolve: bool,
        skill_resolver: Any | None,
        engine_flag: bool,
        evolve_kwargs: Any,
    ) -> None:
        if s["runs"] < min_runs:
            plan.decisions.append(
                RotationDecision(skill, "skip", f"样本不足({s['runs']}<{min_runs})")
            )
            return
        fit = bridge.evaluate_skill(skill)
        sr = fit.dimensions.get("success_rate", 0.0)
        total = fit.total
        baseline = {
            "success_rate": sr,
            "latency_ms": s.get("avg_latency_ms", 0.0),
            "feedback": fit.dimensions.get("adoption", 0.5),
        }
        reason = None
        if fit.blocked:
            reason = f"回归门禁拦截：{fit.detail}"
        elif total < fitness_floor:
            reason = f"总适应度 {total:.2f} < {fitness_floor}"
        elif sr < success_floor:
            reason = f"成功率 {sr:.2f} < {success_floor}"
        if reason is None:
            plan.decisions.append(
                RotationDecision(skill, "skip", "健康", fitness=total, baseline=baseline)
            )
            return

        dec = RotationDecision(skill, "evolve", reason, fitness=total, baseline=baseline)
        plan.decisions.append(dec)
        if auto_evolve and skill_resolver is not None:
            sk = skill_resolver(skill)
            if sk is None:
                dec.reason += "（无技能定义，跳过进化）"
                dec.action = "skip"
                return
            rep = self.evolve(
                sk,
                success_rate=baseline["success_rate"],
                latency_ms=baseline["latency_ms"],
                feedback=baseline["feedback"],
                use_real_metrics=False,
                use_engine=engine_flag,
                **evolve_kwargs,
            )
            dec.report = rep

    # ── 自转变入口 ─────────────────────────────────────────────────────────

    def run_once(
        self,
        ledger: Any,
        *,
        skill_resolver: Any | None = None,
        min_runs: int = 3,
        fitness_floor: float = 0.6,
        success_floor: float = 0.7,
        auto_evolve: bool = True,
        use_engine: bool | None = None,
        **evolve_kwargs: Any,
    ) -> RotationPlan:
        """自转变一次：读账本 → 定位不健康技能 →（可选）进化。

        这是「执行 → 账本 → 适应度 → 进化」闭环的**常驻入口**。给定运行账本，
        用 LedgerFeedbackBridge 把真实执行折成适应度，找出成功率/总适应度低于
        阈值的技能，用**真实指标作进化基线**触发 ``evolve``。周期性调用即「自转」。

        Args:
            ledger: RunLedger 实例（真实账本，非合成）。
            skill_resolver: ``skill_name -> skill_obj | None``，取技能定义以执行进化；
                            不传则只产出决策、不实际进化（纯巡检模式）。
            min_runs: 技能至少需多少条已终态运行才纳入评估（防小样本误判）。
            fitness_floor / success_floor: 总适应度 / 成功率低于则触发进化。
            auto_evolve: 对触发项是否实际调用 evolve。
            use_engine: 覆盖构造时的 use_engine（是否用 EvolutionEngine 搜索）。
            evolve_kwargs: 透传给 evolve 的额外参数。
        """
        from .ledger_feedback import LedgerFeedbackBridge

        bridge = LedgerFeedbackBridge(ledger)
        summary = bridge.summary()
        plan = RotationPlan()
        engine_flag = self._use_engine if use_engine is None else bool(use_engine)

        for skill, s in summary.items():
            self._decide_and_evolve(
                skill,
                s,
                bridge,
                plan,
                min_runs,
                fitness_floor,
                success_floor,
                auto_evolve,
                skill_resolver,
                engine_flag,
                evolve_kwargs,
            )
        return plan


@dataclass
class RotationDecision:
    """单次自转中对一个技能的决策。"""

    skill: str
    action: str  # "evolve" | "skip"
    reason: str
    fitness: float | None = None
    baseline: dict | None = None
    report: Any | None = None


@dataclass
class RotationPlan:
    """一次 ``run_once`` 的完整决策集。"""

    decisions: list[RotationDecision] = field(default_factory=list)

    def __iter__(self):
        return iter(self.decisions)

    def __len__(self) -> int:
        return len(self.decisions)

    def evolved(self) -> list[RotationDecision]:
        """实际触发了进化的决策（action=='evolve' 且有报告）。"""
        return [d for d in self.decisions if d.action == "evolve" and d.report is not None]

    def summary_line(self) -> str:
        return f"{len(self.decisions)} skills scanned, {len(self.evolved())} evolved"
