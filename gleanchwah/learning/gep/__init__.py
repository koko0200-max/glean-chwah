"""GEP — 拾遗（GleanChwah）基因表达编程自进化引擎七件套。

模块组成：
    - GeneRegistry:    基因注册 / 查询 / 版本管理
    - GeneDecomposer:  技能（Skill）→ 基因（Gene）拆解
    - CapsuleBuilder:  基因 → 胶囊（Capsule，候选技能单元）封装
    - MutationEngine:  变异引擎（参数扰动 / 提示词改写 / 基因重组）
    - FitnessEvaluator: 多维度适应度评分（预留 LLM 评分后端接口）
    - SelectionEngine: 选择引擎（精英保留 / 锦标赛 / 轮盘赌）
    - EvolutionAudit:  完整 lineage 追溯与进化史查询

典型进化循环::

    decomposer = GeneDecomposer()
    genes = [registry.register(g) for g in decomposer.decompose(skill)]
    capsule = CapsuleBuilder().build(skill.name, genes)
    variant = MutationEngine(seed=42).prompt_rewrite(capsule)
    fitness = FitnessEvaluator().evaluate(variant, success_rate=0.9)
    winner = SelectionEngine(seed=42).elitism([ScoredVariant(variant, fitness)])
    audit.record_mutation(variant, fitness)

与 NudgeBridge 的对接通过依赖注入完成：把 bridge.gate 作为
可选 callable 传入进化循环即可，本包不硬依赖 nudge_bridge。
"""

from gleanchwah.learning.gep.capsule_builder import Capsule, CapsuleBuilder
from gleanchwah.learning.gep.evolution_audit import EvolutionAudit, EvolutionEvent
from gleanchwah.learning.gep.fitness_evaluator import (
    FitnessEvaluator,
    FitnessScore,
    LLMScorer,
)
from gleanchwah.learning.gep.gene_decomposer import GeneDecomposer
from gleanchwah.learning.gep.gene_registry import Gene, GeneKind, GeneRegistry
from gleanchwah.learning.gep.mutation_engine import (
    MutationEngine,
    MutationStrategy,
    Variant,
)
from gleanchwah.learning.gep.selection_engine import (
    ScoredVariant,
    SelectionEngine,
    SelectionResult,
    SelectionStrategy,
)

__all__ = [
    # 基因层
    "Gene",
    "GeneKind",
    "GeneRegistry",
    # 拆解 / 封装
    "GeneDecomposer",
    "Capsule",
    "CapsuleBuilder",
    # 变异
    "MutationEngine",
    "MutationStrategy",
    "Variant",
    # 评分
    "FitnessEvaluator",
    "FitnessScore",
    "LLMScorer",
    # 选择
    "ScoredVariant",
    "SelectionEngine",
    "SelectionResult",
    "SelectionStrategy",
    # 审计
    "EvolutionAudit",
    "EvolutionEvent",
]
