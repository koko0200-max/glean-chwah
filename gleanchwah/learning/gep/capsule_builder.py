"""Capsule Builder — 基因（Gene）到胶囊（Capsule）的封装器。

胶囊（Capsule）是 GEP 中的「候选技能单元」：由一组基因按类型重组
为可执行的技能描述（名称、描述、指令、参数），是变异与选择操作的
直接作用对象。

Capsule 提供 to_skill() 把胶囊还原为 Skill，便于通过 NudgeBridge
门控后注册进 SkillSystem。

用法::

    builder = CapsuleBuilder()
    capsule = builder.build("web_search", genes, generation=0)
    skill = capsule.to_skill()
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from gleanchwah.learning.gep.gene_registry import Gene, GeneKind

logger = logging.getLogger(__name__)


@dataclass
class Capsule:
    """胶囊：一组基因封装出的候选技能单元。

    属性：
        capsule_id: 胶囊唯一标识（技能名 + 代际 + 基因指纹）。
        skill_name: 目标技能名。
        generation: 进化代际（0 表示原始技能）。
        genes: 组成胶囊的基因列表。
        name/description/instructions/category: 重组出的技能字段。
        parent_capsule_id: 父代胶囊标识（原始胶囊为空）。
        created_at: 创建时间（UTC ISO 字符串）。
    """

    capsule_id: str
    skill_name: str
    generation: int
    genes: list[Gene] = field(default_factory=list)
    name: str = ""
    description: str = ""
    instructions: str = ""
    category: str = "general"
    parent_capsule_id: str = ""
    created_at: str = ""

    def gene_fingerprint(self) -> str:
        """胶囊内全部基因（gene_id@version）的联合指纹。"""
        raw = "|".join(sorted(f"{g.gene_id}@{g.version}" for g in self.genes))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]

    def to_skill(self) -> Any:
        """把胶囊还原为 gleanchwah.types.Skill 实例。"""
        from gleanchwah.types import Skill

        return Skill(
            name=self.name,
            description=self.description,
            instructions=self.instructions,
            category=self.category,
        )

    def snapshot(self) -> dict[str, Any]:
        """导出胶囊快照（用于 NudgeBridge.journal 与审计）。"""
        return {
            "capsule_id": self.capsule_id,
            "skill_name": self.skill_name,
            "generation": self.generation,
            "name": self.name,
            "description": self.description,
            "instructions": self.instructions,
            "category": self.category,
            "gene_count": len(self.genes),
            "created_at": self.created_at,
        }


class CapsuleBuilder:
    """胶囊封装器：把一组 Gene 重组为可执行候选技能单元。"""

    def build(
        self,
        skill_name: str,
        genes: list[Gene],
        generation: int = 0,
        parent_capsule_id: str = "",
    ) -> Capsule:
        """把基因集合封装为胶囊。

        重组规则：
            - description 基因按段落序拼接为技能描述；
            - prompt_segment / logic_block 基因按段落序拼接为指令；
            - parameter 基因解析出 category 等字段；
            - 其余字段给安全默认值。
        """
        description = self._join_segments(genes, GeneKind.description)
        instructions = self._join_segments(
            genes,
            GeneKind.prompt_segment,
            GeneKind.logic_block,
        )
        params = self._parse_parameters(genes)

        capsule = Capsule(
            capsule_id="",  # 先占位，算完指纹再填充
            skill_name=skill_name,
            generation=generation,
            genes=list(genes),
            name=skill_name,
            description=description,
            instructions=instructions,
            category=str(params.get("category", "general")),
            parent_capsule_id=parent_capsule_id,
            created_at=datetime.now(UTC).isoformat(),
        )
        capsule.capsule_id = f"{skill_name}:g{generation}:{capsule.gene_fingerprint()}"
        logger.debug(
            "Built capsule %s (%d genes, generation=%d)",
            capsule.capsule_id,
            len(genes),
            generation,
        )
        return capsule

    # ── 内部 ─────────────────────────────────────────────────────────────

    @staticmethod
    def _join_segments(genes: list[Gene], *kinds: GeneKind) -> str:
        """按 segment_index 顺序拼接指定类型的基因内容。"""
        selected = [g for g in genes if g.kind in kinds]
        selected.sort(key=lambda g: g.metadata.get("segment_index", 0))
        return "\n\n".join(g.content for g in selected)

    @staticmethod
    def _parse_parameters(genes: list[Gene]) -> dict[str, Any]:
        """解析 parameter 基因内容（JSON），失败时返回空字典。"""
        for g in genes:
            if g.kind == GeneKind.parameter:
                try:
                    data = json.loads(g.content)
                    if isinstance(data, dict):
                        return data
                except (json.JSONDecodeError, TypeError):
                    logger.warning("Invalid parameter gene content: %r", g.content[:64])
        return {}
