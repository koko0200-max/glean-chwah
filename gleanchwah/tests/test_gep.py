"""GEP 自进化引擎七件套测试。

覆盖核心链路：拆解 → 注册 → 封装 → 变异 → 评分 → 选择 → 审计，
以及一个端到端进化循环（mock 技能 + mock NudgeBridge 门控，
不依赖真实 LLM、不依赖 httpx）。
"""

from __future__ import annotations

import json
from collections.abc import Iterator

import pytest

from gleanchwah.learning.gep import (
    Capsule,
    CapsuleBuilder,
    EvolutionAudit,
    FitnessEvaluator,
    Gene,
    GeneDecomposer,
    GeneKind,
    GeneRegistry,
    MutationEngine,
    MutationStrategy,
    ScoredVariant,
    SelectionEngine,
    SelectionStrategy,
)
from gleanchwah.learning.gep.fitness_evaluator import LLMScorer
from gleanchwah.types import Skill

# ── Fixtures ───────────────────────────────────────────────────────────────


def make_skill() -> Skill:
    """构造一个 mock 技能（字段完整、内容可拆解）。"""
    return Skill(
        name="web-search",
        description="在互联网上检索信息。返回结构化摘要。支持多语言查询。",
        instructions=(
            "第一步：解析用户查询意图。\n第二步：选择检索源。\n\n"
            "当结果为空时，放宽查询条件重试一次。\n\n"
            "将检索结果按相关度排序并输出摘要。"
        ),
        category="data",
        version="1.0.0",
        capabilities=["search", "summarize"],
        related_skills=["reader"],
    )


@pytest.fixture()
def skill() -> Skill:
    return make_skill()


@pytest.fixture()
def registry(tmp_path) -> Iterator[GeneRegistry]:
    reg = GeneRegistry(db_path=tmp_path / "gep.db")
    yield reg
    reg.close()


@pytest.fixture()
def audit(tmp_path) -> Iterator[EvolutionAudit]:
    ad = EvolutionAudit(db_path=tmp_path / "gep.db")
    yield ad
    ad.close()


@pytest.fixture()
def registered_genes(registry, skill):
    return [registry.register(g) for g in GeneDecomposer().decompose(skill)]


@pytest.fixture()
def base_capsule(skill, registered_genes) -> Capsule:
    return CapsuleBuilder().build(skill.name, registered_genes, generation=0)


# ── GeneRegistry ───────────────────────────────────────────────────────────


class TestGeneRegistry:
    """基因注册表：注册 / 查询 / 版本管理。"""

    def test_register_assigns_id_and_lineage(self, registry):
        gene = registry.register(
            Gene(
                gene_id="",
                kind=GeneKind.prompt_segment,
                content="请逐步思考",
                source_skill="demo",
            )
        )
        assert gene.gene_id  # 自动生成指纹 ID
        assert gene.version == 1
        assert gene.lineage_id == gene.gene_id  # 默认 lineage = 自身
        assert gene.created_at

    def test_fingerprint_is_deterministic(self, registry):
        kwargs = dict(  # noqa: C408
            gene_id="",
            kind=GeneKind.description,  # noqa: C408
            content="相同内容",
            source_skill="demo",
        )
        g1 = registry.register(Gene(**kwargs))
        g2 = registry.register(Gene(**kwargs))
        assert g1.gene_id == g2.gene_id  # 同内容同指纹
        assert g2.version == g1.version + 1  # 版本递增

    def test_get_latest_and_specific_version(self, registry):
        g = registry.register(
            Gene(
                gene_id="",
                kind=GeneKind.parameter,
                content='{"a": 1}',
                source_skill="demo",
            )
        )
        registry.register(
            Gene(
                gene_id=g.gene_id,
                kind=GeneKind.parameter,
                content='{"a": 2}',
                source_skill="demo",
            )
        )
        latest = registry.get(g.gene_id)
        assert latest is not None and latest.version == 2
        v1 = registry.get(g.gene_id, version=1)
        assert v1 is not None and json.loads(v1.content)["a"] == 1
        assert registry.get("no-such-gene") is None

    def test_list_by_skill_returns_latest_only(self, registry, registered_genes, skill):
        genes = registry.list_by_skill(skill.name)
        assert genes
        ids = [g.gene_id for g in genes]
        assert len(ids) == len(set(ids))  # 每个 gene_id 只出现一次（最新版）
        assert all(g.source_skill == skill.name for g in genes)

    def test_version_history_and_lineage(self, registry):
        g1 = registry.register(
            Gene(
                gene_id="",
                kind=GeneKind.logic_block,
                content="步骤块 v1",
                source_skill="demo",
            )
        )
        registry.register(
            Gene(
                gene_id=g1.gene_id,
                kind=GeneKind.logic_block,
                content="步骤块 v2",
                source_skill="demo",
            )
        )
        history = registry.version_history(g1.gene_id)
        assert [g.version for g in history] == [1, 2]
        chain = registry.list_by_lineage(g1.lineage_id)
        assert len(chain) == 2

    def test_delete(self, registry):
        g = registry.register(
            Gene(
                gene_id="",
                kind=GeneKind.metadata,
                content="临时",
                source_skill="demo",
            )
        )
        assert registry.delete(g.gene_id) == 1
        assert registry.get(g.gene_id) is None


# ── GeneDecomposer ─────────────────────────────────────────────────────────


class TestGeneDecomposer:
    """技能拆解器：Skill → Gene 集合。"""

    def test_decompose_covers_all_dimensions(self, skill):
        genes = GeneDecomposer().decompose(skill)
        kinds = {g.kind for g in genes}
        assert GeneKind.description in kinds
        assert GeneKind.prompt_segment in kinds
        assert GeneKind.logic_block in kinds
        assert GeneKind.parameter in kinds
        assert all(g.source_skill == skill.name for g in genes)

    def test_description_split_by_sentence(self, skill):
        genes = GeneDecomposer().decompose(skill)
        desc_genes = [g for g in genes if g.kind == GeneKind.description]
        assert len(desc_genes) == 3  # 三句描述

    def test_numbered_steps_become_logic_block(self, skill):
        genes = GeneDecomposer().decompose(skill)
        logic = [g for g in genes if g.kind == GeneKind.logic_block]
        assert logic and "第一步" in logic[0].content

    def test_parameter_gene_contains_skill_fields(self, skill):
        genes = GeneDecomposer().decompose(skill)
        param = next(g for g in genes if g.kind == GeneKind.parameter)
        data = json.loads(param.content)
        assert data["category"] == "data"
        assert data["capabilities"] == ["search", "summarize"]

    def test_decompose_is_deterministic(self, skill):
        a = GeneDecomposer().decompose(skill)
        b = GeneDecomposer().decompose(skill)
        assert [(g.kind, g.content) for g in a] == [(g.kind, g.content) for g in b]


# ── CapsuleBuilder ─────────────────────────────────────────────────────────


class TestCapsuleBuilder:
    """胶囊封装器：Gene 集合 → 候选技能单元。"""

    def test_build_reassembles_fields(self, skill, base_capsule):
        assert base_capsule.skill_name == skill.name
        assert base_capsule.generation == 0
        assert "检索信息" in base_capsule.description
        assert "第一步" in base_capsule.instructions
        assert base_capsule.category == "data"
        assert base_capsule.capsule_id.startswith(f"{skill.name}:g0:")

    def test_to_skill_roundtrip(self, skill, base_capsule):
        restored = base_capsule.to_skill()
        assert restored.name == skill.name
        assert restored.description == base_capsule.description
        assert restored.instructions == base_capsule.instructions
        assert restored.category == "data"

    def test_snapshot_contains_metadata(self, base_capsule):
        snap = base_capsule.snapshot()
        assert snap["capsule_id"] == base_capsule.capsule_id
        assert snap["gene_count"] == len(base_capsule.genes)

    def test_invalid_parameter_gene_is_tolerated(self, skill, registered_genes):
        for g in registered_genes:
            if g.kind == GeneKind.parameter:
                g.content = "{not-json"
        capsule = CapsuleBuilder().build(skill.name, registered_genes)
        assert capsule.category == "general"  # 解析失败回退默认值


# ── MutationEngine ─────────────────────────────────────────────────────────


class TestMutationEngine:
    """变异引擎：3 种策略，确定性可复现。"""

    def test_parameter_jitter_changes_role_or_caps(self, base_capsule):
        variant = MutationEngine(seed=42).parameter_jitter(base_capsule)
        assert variant.strategy == MutationStrategy.parameter_jitter
        assert variant.capsule.generation == 1
        assert variant.parent_capsule_id == base_capsule.capsule_id
        assert variant.mutation_detail
        # 父代不被污染
        assert base_capsule.generation == 0

    def test_prompt_rewrite_modifies_prompt_gene(self, base_capsule):
        variant = MutationEngine(seed=7).prompt_rewrite(base_capsule)
        assert variant.strategy == MutationStrategy.prompt_rewrite
        child_prompts = {
            g.gene_id: g.content for g in variant.capsule.genes if g.kind == GeneKind.prompt_segment
        }
        parent_prompts = {
            g.gene_id: g.content for g in base_capsule.genes if g.kind == GeneKind.prompt_segment
        }
        assert child_prompts != parent_prompts

    def test_gene_crossover_combines_two_parents(self, base_capsule):
        engine = MutationEngine(seed=1)
        other = engine.prompt_rewrite(base_capsule).capsule
        variant = engine.gene_crossover(base_capsule, other)
        assert variant.strategy == MutationStrategy.gene_crossover
        assert variant.capsule.generation == 1
        assert "←" in variant.mutation_detail
        assert len(variant.capsule.genes) > 0

    def test_mutations_are_deterministic(self, base_capsule):
        v1 = MutationEngine(seed=99).prompt_rewrite(base_capsule)
        v2 = MutationEngine(seed=99).prompt_rewrite(base_capsule)
        assert v1.capsule.gene_fingerprint() == v2.capsule.gene_fingerprint()

    def test_prompt_rewrite_without_prompt_genes(self, skill, registered_genes):
        genes = [g for g in registered_genes if g.kind != GeneKind.prompt_segment]
        capsule = CapsuleBuilder().build(skill.name, genes)
        variant = MutationEngine(seed=3).prompt_rewrite(capsule)
        assert "无 prompt 片段" in variant.mutation_detail


# ── FitnessEvaluator ───────────────────────────────────────────────────────


class TestFitnessEvaluator:
    """适应度评分器：多维度加权。"""

    def test_evaluate_returns_all_dimensions(self, base_capsule):
        variant = MutationEngine(seed=5).prompt_rewrite(base_capsule)
        score = FitnessEvaluator().evaluate(
            variant,
            success_rate=0.9,
            latency_ms=1000,
            feedback=0.8,
        )
        assert set(score.dimensions) == {"success_rate", "latency", "quality", "feedback"}
        assert 0.0 <= score.total <= 1.0
        assert score.dimensions["success_rate"] == pytest.approx(0.9)
        expected = sum(score.dimensions[k] * score.weights[k] for k in score.dimensions)
        assert score.total == pytest.approx(expected, abs=1e-5)

    def test_weights_are_normalized(self, base_capsule):
        variant = MutationEngine(seed=5).prompt_rewrite(base_capsule)
        ev = FitnessEvaluator(weights={"success_rate": 2.0, "quality": 2.0})
        score = ev.evaluate(variant, success_rate=1.0)
        assert sum(score.weights.values()) == pytest.approx(1.0)

    def test_heuristic_quality_bounds(self, base_capsule):
        variant = MutationEngine(seed=5).prompt_rewrite(base_capsule)
        score = FitnessEvaluator().evaluate(variant)
        assert score.scorer == "heuristic"
        assert 0.0 < score.dimensions["quality"] <= 1.0

    def test_injected_scorer_used_and_clamped(self, base_capsule):
        variant = MutationEngine(seed=5).prompt_rewrite(base_capsule)
        ev = FitnessEvaluator(quality_scorer=lambda text: 0.66)
        score = ev.evaluate(variant, success_rate=0.5)
        assert score.scorer == "injected"
        assert score.dimensions["quality"] == pytest.approx(0.66)

    def test_failing_llm_scorer_falls_back(self, base_capsule):
        variant = MutationEngine(seed=5).prompt_rewrite(base_capsule)

        class Boom:
            def score(self, text):
                raise RuntimeError("network down")

        ev = FitnessEvaluator(quality_scorer=Boom())
        score = ev.evaluate(variant)
        assert score.scorer == "heuristic"  # 失败自动回退
        assert score.dimensions["quality"] > 0

    def test_llm_scorer_class_exists_and_is_stdlib_only(self):
        scorer = LLMScorer(base_url="http://127.0.0.1:1/v1", model="mock", timeout=0.2)
        with pytest.raises(Exception):  # noqa: B017
            scorer.score("测试文本")  # 连接失败应抛异常，由 Evaluator 回退


# ── SelectionEngine ────────────────────────────────────────────────────────


def _scored_population(base_capsule, n: int = 5) -> list[ScoredVariant]:
    engine = MutationEngine(seed=11)
    evaluator = FitnessEvaluator()
    variants = [
        engine.prompt_rewrite(base_capsule),
        engine.parameter_jitter(base_capsule),
        engine.prompt_rewrite(base_capsule),
    ]
    pop: list[ScoredVariant] = []
    for i, v in enumerate(variants[:n]):
        fitness = evaluator.evaluate(v, success_rate=0.1 * (i + 1), latency_ms=500 * (i + 1))
        pop.append(ScoredVariant(variant=v, fitness=fitness))
    return pop


class TestSelectionEngine:
    """选择引擎：精英保留 / 锦标赛 / 轮盘赌。"""

    def test_elitism_picks_top_k(self, base_capsule):
        pop = _scored_population(base_capsule)
        result = SelectionEngine(seed=1).elitism(pop, top_k=2)
        assert result.strategy == SelectionStrategy.elitism
        assert len(result.selected) == 2
        totals = [s.fitness.total for s in result.selected]
        assert totals == sorted(totals, reverse=True)
        assert result.rejected_count == len(pop) - 2

    def test_tournament_selects_winners(self, base_capsule):
        pop = _scored_population(base_capsule)
        result = SelectionEngine(seed=2).tournament(pop, winners=2, group_size=2)
        assert result.strategy == SelectionStrategy.tournament
        assert len(result.selected) == 2
        ids = [s.variant.variant_id for s in result.selected]
        assert len(ids) == len(set(ids))  # 不重复入选

    def test_roulette_selects_without_replacement(self, base_capsule):
        pop = _scored_population(base_capsule)
        result = SelectionEngine(seed=3).roulette(pop, winners=2)
        assert result.strategy == SelectionStrategy.roulette
        assert len(result.selected) == 2
        ids = [s.variant.variant_id for s in result.selected]
        assert len(ids) == len(set(ids))

    def test_selection_is_deterministic(self, base_capsule):
        pop = _scored_population(base_capsule)
        r1 = SelectionEngine(seed=8).roulette(pop, winners=2)
        r2 = SelectionEngine(seed=8).roulette(pop, winners=2)
        assert [s.variant.variant_id for s in r1.selected] == [
            s.variant.variant_id for s in r2.selected
        ]

    def test_empty_population(self):
        assert SelectionEngine().tournament([], winners=1).selected == []
        assert SelectionEngine().roulette([], winners=1).selected == []


# ── EvolutionAudit ─────────────────────────────────────────────────────────


class TestEvolutionAudit:
    """进化审计：lineage 追溯。"""

    def test_record_and_query_skill_history(self, audit, base_capsule):
        variant = MutationEngine(seed=5).prompt_rewrite(base_capsule)
        fitness = FitnessEvaluator().evaluate(variant, success_rate=0.8)
        event = audit.record_mutation(
            variant,
            fitness,
            parent_fitness=0.5,
            gate_passed=True,
            gate_reason="passed",
        )
        assert event.event_id and event.created_at

        history = audit.skill_history(base_capsule.skill_name)
        assert len(history) == 1
        e = history[0]
        assert e.parent_capsule_id == base_capsule.capsule_id
        assert e.child_capsule_id == variant.capsule.capsule_id
        assert e.mutation_strategy == MutationStrategy.prompt_rewrite.value
        assert e.parent_fitness == pytest.approx(0.5)
        assert e.child_fitness == pytest.approx(fitness.total)
        assert e.fitness_breakdown["success_rate"] == pytest.approx(0.8)
        assert e.gate_passed is True

    def test_lineage_history_and_trend(self, audit, base_capsule):
        engine = MutationEngine(seed=6)
        evaluator = FitnessEvaluator()
        capsule = base_capsule
        for gen in range(3):
            variant = engine.prompt_rewrite(capsule)
            fitness = evaluator.evaluate(variant, success_rate=0.5 + 0.1 * gen)
            audit.record_mutation(variant, fitness)
            capsule = variant.capsule

        trend = audit.fitness_trend(base_capsule.skill_name)
        assert [g for g, _ in trend] == [1, 2, 3]
        assert audit.latest_generation(base_capsule.skill_name) == 3

        lineage = audit.skill_history(base_capsule.skill_name)[0].lineage_id
        assert len(audit.lineage_history(lineage)) == 3

    def test_gate_block_recorded(self, audit, base_capsule):
        variant = MutationEngine(seed=5).prompt_rewrite(base_capsule)
        fitness = FitnessEvaluator().evaluate(variant)
        event = audit.record_mutation(
            variant,
            fitness,
            gate_passed=False,
            gate_reason="低置信度，需确认",
        )
        assert event.gate_passed is False
        assert "低置信度" in event.gate_reason


# ── 端到端进化循环 ─────────────────────────────────────────────────────────


class MockNudgeBridge:
    """mock 硬门控：模拟 NudgeBridge.gate 的鸭子类型。"""

    def __init__(self, min_confidence: float = 0.5):
        self._min = min_confidence
        self.calls: list[tuple[str, float]] = []

    def gate(self, skill, confidence: float = 0.0):
        from gleanchwah.learning.nudge_bridge import GateResult

        self.calls.append((skill.name, confidence))
        if confidence >= self._min:
            return GateResult(passed=True, blocked=False)
        return GateResult(
            passed=False,
            blocked=False,
            requires_confirmation=True,
            reason=f"置信度 {confidence:.2f} 不足",
        )


class TestEvolutionLoopE2E:
    """端到端：拆解 → 封装 → 变异 → 评分 → 选择 → 门控 → 审计，跑 3 代。"""

    def test_full_evolution_cycle(self, registry, audit, skill, capsys):
        decomposer = GeneDecomposer()
        builder = CapsuleBuilder()
        mutator = MutationEngine(seed=2026)
        evaluator = FitnessEvaluator()
        selector = SelectionEngine(seed=2026)
        bridge = MockNudgeBridge(min_confidence=0.5)

        # 第 0 代：拆解 + 注册 + 封装
        genes = [registry.register(g) for g in decomposer.decompose(skill)]
        assert len(genes) >= 4
        current = builder.build(skill.name, genes, generation=0)

        generations = 3
        accepted_per_gen: list[int] = []
        prev_fitness: float | None = None

        for gen in range(1, generations + 1):
            # 变异：3 种策略各产一个候选
            candidates = [
                mutator.parameter_jitter(current),
                mutator.prompt_rewrite(current),
                mutator.gene_crossover(current, mutator.prompt_rewrite(current).capsule),
            ]
            # 评分
            scored = [
                ScoredVariant(
                    variant=v,
                    fitness=evaluator.evaluate(
                        v,
                        success_rate=0.5 + 0.1 * gen,
                        latency_ms=900,
                    ),
                )
                for v in candidates
            ]
            # 选择：锦标赛
            result = selector.tournament(scored, winners=1, group_size=3)
            winner = result.selected[0]

            # 门控：通过才能"注册"（此处用适应度总分作为置信度注入 mock 门控）
            gate_result = bridge.gate(
                winner.variant.capsule.to_skill(),
                confidence=winner.fitness.total,
            )
            # 审计：无论门控结果都记录完整 lineage
            audit.record_mutation(
                winner.variant,
                winner.fitness,
                parent_fitness=prev_fitness,
                gate_passed=gate_result.passed,
                gate_reason=gate_result.reason or "passed",
            )
            if gate_result.passed:
                accepted_per_gen.append(gen)
                # 通过门控的基因重新注册为新版本
                for g in winner.variant.capsule.genes:
                    registry.register(g)
                current = winner.variant.capsule
                prev_fitness = winner.fitness.total

        # ── 断言 ──
        history = audit.skill_history(skill.name)
        assert len(history) == generations  # 每代都记录了审计事件

        # 父代→子代链完整：每代 child 是下一代的 parent（门控全过的情况下）
        if len(accepted_per_gen) == generations:
            for i in range(1, len(history)):
                assert history[i].parent_capsule_id == history[i - 1].child_capsule_id

        # 门控确实被每代调用
        assert len(bridge.calls) == generations

        # 代际单调递增
        assert [e.generation for e in history] == [1, 2, 3]

        # 适应度趋势可查询
        trend = audit.fitness_trend(skill.name)
        assert len(trend) == generations

        # 基因注册表里有新版本
        latest_genes = registry.list_by_skill(skill.name)
        assert any(g.version >= 2 for g in latest_genes)

        # 打印端到端演示输出
        print("\n=== GEP 端到端进化循环演示 ===")
        for e in history:
            print(
                f"第 {e.generation} 代 | 策略={e.mutation_strategy:<18} "
                f"| 适应度 {e.parent_fitness} → {e.child_fitness:.3f} "
                f"| 门控={'通过' if e.gate_passed else '拦截'} | {e.gate_reason}",
            )
        print(
            f"最终代际: g{current.generation}, 基因数: {len(current.genes)}, "
            f"门控通过代: {accepted_per_gen}"
        )
        out = capsys.readouterr().out
        assert "第 3 代" in out
