"""Mutation Engine — GEP 变异引擎：3 种变异策略。

对胶囊（Capsule）施加受控变异，产出变异体（Variant）：
    - parameter_jitter: 参数扰动（微调 category/role/capabilities 等参数基因）；
    - prompt_rewrite:   提示词改写（对 prompt 片段做确定性改写：扩展/精简/换序）；
    - gene_crossover:   基因重组（两个胶囊之间按类型交换基因片段）。

变异是确定性的：以 (capsule_id, strategy, seed) 为随机种子，
保证进化实验可复现。所有变异不直接落库，交由进化循环
（先过 NudgeBridge 门控）决定是否注册。

用法::

    engine = MutationEngine(seed=42)
    variant = engine.prompt_rewrite(capsule)
"""

from __future__ import annotations

import json
import logging
import random
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from gleanchwah.learning.gep.capsule_builder import Capsule
from gleanchwah.learning.gep.gene_registry import Gene, GeneKind

logger = logging.getLogger(__name__)


class MutationStrategy(StrEnum):
    """变异策略枚举。"""

    parameter_jitter = "parameter_jitter"
    prompt_rewrite = "prompt_rewrite"
    gene_crossover = "gene_crossover"


@dataclass
class Variant:
    """变异体：变异策略作用后的候选胶囊。

    属性：
        variant_id: 变异体标识（父胶囊 + 策略 + 序号）。
        capsule: 变异后的新胶囊（generation 已 +1）。
        strategy: 产生该变异体的策略。
        parent_capsule_id: 父代胶囊标识。
        mutation_detail: 变异细节说明（改了哪些基因、怎么改的）。
        created_at: 创建时间（UTC ISO 字符串）。
    """

    variant_id: str
    capsule: Capsule
    strategy: MutationStrategy
    parent_capsule_id: str
    mutation_detail: str = ""
    created_at: str = ""


# 提示词改写用的确定性替换词表（扩写修饰）
_REWRITE_PREFIXES = [
    "请逐步思考后再行动：",
    "优先保证准确性与可验证性：",
    "在不改变目标的前提下优化执行路径：",
    "先复述任务要点，再给出方案：",
]

# 参数扰动候选值
_JITTER_ROLES = ["general", "researcher", "planner", "executor", "critic"]


class MutationEngine:
    """变异引擎：提供 3 种变异策略，输入 Capsule 输出 Variant。

    参数：
        seed: 基础随机种子；每个策略调用时与 capsule_id 混合，
              保证相同输入产出相同变异体（可复现）。
    """

    def __init__(self, seed: int = 0) -> None:
        self._seed = seed
        self._counter = 0  # 变异体序号，保证同胶囊多次变异 ID 不冲突

    # ── 策略 1：参数扰动 ─────────────────────────────────────────────────

    def parameter_jitter(self, capsule: Capsule) -> Variant:
        """参数扰动：对 parameter 基因中的 role/capabilities 做小幅随机扰动。"""
        rng = self._rng(capsule, MutationStrategy.parameter_jitter)
        new_genes = self._clone_genes(capsule.genes)
        detail_parts: list[str] = []

        for gene in new_genes:
            if gene.kind != GeneKind.parameter:
                continue
            params = self._safe_json(gene.content)
            old_role = params.get("role", "general")
            candidates = [r for r in _JITTER_ROLES if r != old_role]
            params["role"] = rng.choice(candidates) if candidates else old_role
            caps = list(params.get("capabilities", []))
            if caps and rng.random() < 0.5:
                removed = caps.pop(rng.randrange(len(caps)))
                detail_parts.append(f"移除能力词 {removed!r}")
            else:
                added = f"cap-{rng.randrange(1000):03d}"
                caps.append(added)
                detail_parts.append(f"新增能力词 {added!r}")
            params["capabilities"] = caps
            detail_parts.append(f"role: {old_role} → {params['role']}")
            gene.content = json.dumps(params, ensure_ascii=False, sort_keys=True)
            gene.version += 1

        child = self._child_capsule(capsule, new_genes)
        return self._make_variant(
            capsule,
            child,
            MutationStrategy.parameter_jitter,
            "; ".join(detail_parts) or "无参数基因可扰动",
        )

    # ── 策略 2：提示词改写 ───────────────────────────────────────────────

    def prompt_rewrite(self, capsule: Capsule) -> Variant:
        """提示词改写：随机选取一个 prompt 片段，做扩展/精简/换序改写。"""
        rng = self._rng(capsule, MutationStrategy.prompt_rewrite)
        new_genes = self._clone_genes(capsule.genes)
        prompt_genes = [g for g in new_genes if g.kind == GeneKind.prompt_segment]

        if not prompt_genes:
            child = self._child_capsule(capsule, new_genes)
            return self._make_variant(
                capsule, child, MutationStrategy.prompt_rewrite, "无 prompt 片段可改写（原样传递）"
            )

        target = rng.choice(prompt_genes)
        mode = rng.choice(["expand", "shrink", "reorder"])
        original = target.content
        lines = [ln for ln in original.splitlines() if ln.strip()]
        if mode == "reorder" and len(lines) <= 1:
            mode = "expand"  # 单行片段无法换序，回退为扩展

        if mode == "expand":
            prefix = rng.choice(_REWRITE_PREFIXES)
            target.content = f"{prefix}{original}"
        elif mode == "shrink":
            sentences = [s for s in original.split("。") if s.strip()]
            if len(sentences) > 1:
                target.content = "。".join(sentences[: max(1, len(sentences) // 2)]) + "。"
            else:
                target.content = f"{rng.choice(_REWRITE_PREFIXES)}{original}"
                mode = "expand"
        else:  # reorder
            rng.shuffle(lines)
            target.content = "\n".join(lines)
        target.version += 1

        child = self._child_capsule(capsule, new_genes)
        return self._make_variant(
            capsule,
            child,
            MutationStrategy.prompt_rewrite,
            f"改写片段[{target.gene_id[:8]}] 模式={mode}",
        )

    # ── 策略 3：基因重组 ─────────────────────────────────────────────────

    def gene_crossover(self, capsule_a: Capsule, capsule_b: Capsule) -> Variant:
        """基因重组：从两个亲代胶囊按基因类型交叉，生成子代胶囊。

        对每个基因类型，以 50% 概率从亲代 A 或 B 取该类型的全部基因；
        若一方缺失某类型，则取另一方。子代 skill_name 继承亲代 A。
        """
        rng = self._rng(capsule_a, MutationStrategy.gene_crossover)
        child_genes: list[Gene] = []
        detail_parts: list[str] = []

        for kind in GeneKind:
            genes_a = [g for g in capsule_a.genes if g.kind == kind]
            genes_b = [g for g in capsule_b.genes if g.kind == kind]
            if not genes_a and not genes_b:
                continue
            pick_b = rng.random() < 0.5
            if not genes_a:
                pick_b = True
            elif not genes_b:
                pick_b = False
            source = genes_b if pick_b else genes_a
            detail_parts.append(f"{kind.value}←{'B' if pick_b else 'A'}")
            child_genes.extend(self._clone_genes(source))

        child = self._child_capsule(capsule_a, child_genes)
        return self._make_variant(
            capsule_a,
            child,
            MutationStrategy.gene_crossover,
            f"交叉 {capsule_a.capsule_id[:24]} × {capsule_b.capsule_id[:24]}: "
            + ", ".join(detail_parts),
        )

    # ── 内部工具 ─────────────────────────────────────────────────────────

    def _rng(self, capsule: Capsule, strategy: MutationStrategy) -> random.Random:
        """构造确定性随机源：种子 = f(base_seed, capsule_id, strategy)。"""
        return random.Random(f"{self._seed}:{capsule.capsule_id}:{strategy.value}")

    @staticmethod
    def _clone_genes(genes: list[Gene]) -> list[Gene]:
        """浅拷贝基因列表（避免变异污染亲代）。"""
        return [
            Gene(
                gene_id=g.gene_id,
                kind=g.kind,
                content=g.content,
                source_skill=g.source_skill,
                version=g.version,
                lineage_id=g.lineage_id,
                metadata=dict(g.metadata),
                created_at=g.created_at,
            )
            for g in genes
        ]

    @staticmethod
    def _safe_json(content: str) -> dict[str, Any]:
        """容错解析 JSON 参数基因。"""
        try:
            data = json.loads(content)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}

    @staticmethod
    def _child_capsule(parent: Capsule, genes: list[Gene]) -> Capsule:
        """由亲代胶囊 + 变异后基因构造子代胶囊（代际 +1）。"""
        from gleanchwah.learning.gep.capsule_builder import CapsuleBuilder

        child = CapsuleBuilder().build(
            parent.skill_name,
            genes,
            generation=parent.generation + 1,
            parent_capsule_id=parent.capsule_id,
        )
        # 参数基因扰动可能影响 category，重新同步
        return child

    def _make_variant(
        self,
        parent: Capsule,
        child: Capsule,
        strategy: MutationStrategy,
        detail: str,
    ) -> Variant:
        """封装变异体对象并分配唯一标识。"""
        self._counter += 1
        return Variant(
            variant_id=f"{child.capsule_id}:{strategy.value}:{self._counter}",
            capsule=child,
            strategy=strategy,
            parent_capsule_id=parent.capsule_id,
            mutation_detail=detail,
            created_at=datetime.now(UTC).isoformat(),
        )
