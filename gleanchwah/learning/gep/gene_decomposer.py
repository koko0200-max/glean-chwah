"""Gene Decomposer — 技能（Skill）到基因（Gene）集合的拆解器。

把一个 Skill 按维度拆解为若干可进化的 Gene：
    - description 段落 → description 基因（按句切分）；
    - instructions 段落 → prompt_segment 基因（按空行/段落切分）；
    - 关键参数（category/version/capabilities 等）→ parameter 基因；
    - 编号步骤/规则行 → logic_block 基因。

拆解结果不直接入库，由调用方决定是否交给 GeneRegistry 注册，
便于单元测试与干跑（dry-run）。

用法::

    decomposer = GeneDecomposer()
    genes = decomposer.decompose(skill)
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from gleanchwah.learning.gep.gene_registry import Gene, GeneKind

logger = logging.getLogger(__name__)

# 识别「步骤/规则」型行：以数字编号、中文步骤词、破折号或星号开头
_STEP_LINE_RE = re.compile(r"^\s*(?:\d+[.、)]|[-*•]|第[一二三四五六七八九十百千0-9]+步)")


class GeneDecomposer:
    """技能拆解器：把 Skill 拆解为 Gene 集合。

    拆解是确定性的（同样的 Skill 输入产出同样的基因序列），
    保证进化实验可复现。
    """

    def decompose(self, skill: Any) -> list[Gene]:
        """把一个 Skill 拆解为基因列表。

        参数：
            skill: 具备 name/description/instructions/category/version
                   等属性的技能对象（gleanchwah.types.Skill 或鸭子类型）。

        返回：
            Gene 列表（gene_id 留空，待 GeneRegistry.register 填充）。
        """
        name = getattr(skill, "name", "") or ""
        genes: list[Gene] = []

        genes.extend(self._decompose_description(name, getattr(skill, "description", "") or ""))
        genes.extend(self._decompose_instructions(name, getattr(skill, "instructions", "") or ""))
        genes.append(self._decompose_parameters(skill))

        logger.debug("Decomposed skill %r into %d genes", name, len(genes))
        return genes

    # ── 各维度拆解 ───────────────────────────────────────────────────────

    def _decompose_description(self, skill_name: str, description: str) -> list[Gene]:
        """按句切分技能描述，每句一个 description 基因。"""
        genes: list[Gene] = []
        for i, sentence in enumerate(
            s for s in re.split(r"(?<=[。！？.!?;；])\s*|\n+", description) if s.strip()
        ):
            genes.append(
                Gene(
                    gene_id="",
                    kind=GeneKind.description,
                    content=sentence.strip(),
                    source_skill=skill_name,
                    metadata={"segment_index": i, "origin": "description"},
                )
            )
        return genes

    def _decompose_instructions(self, skill_name: str, instructions: str) -> list[Gene]:
        """拆解指令文本：编号/列表行 → logic_block；其余段落 → prompt_segment。"""
        genes: list[Gene] = []
        paragraphs = [p for p in re.split(r"\n\s*\n", instructions) if p.strip()]
        for i, para in enumerate(paragraphs):
            lines = [ln for ln in para.splitlines() if ln.strip()]
            if lines and all(_STEP_LINE_RE.match(ln) for ln in lines):
                kind = GeneKind.logic_block
            else:
                kind = GeneKind.prompt_segment
            genes.append(
                Gene(
                    gene_id="",
                    kind=kind,
                    content=para.strip(),
                    source_skill=skill_name,
                    metadata={"segment_index": i, "origin": "instructions"},
                )
            )
        return genes

    def _decompose_parameters(self, skill: Any) -> Gene:
        """把技能的关键参数打包为一个 parameter 基因（JSON 内容）。"""
        params = {
            "category": getattr(skill, "category", "general"),
            "version": getattr(skill, "version", "1.0.0"),
            "role": getattr(skill, "role", "general"),
            "capabilities": list(getattr(skill, "capabilities", []) or []),
            "related_skills": list(getattr(skill, "related_skills", []) or []),
        }
        return Gene(
            gene_id="",
            kind=GeneKind.parameter,
            content=json.dumps(params, ensure_ascii=False, sort_keys=True),
            source_skill=getattr(skill, "name", "") or "",
            metadata={"origin": "parameters"},
        )
