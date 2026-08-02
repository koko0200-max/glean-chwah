"""SkillStore — B9 Skill 商店。

借鉴 OpenAI GPT Store / Coze 商店模式：
技能可发布、搜索、安装、评分、版本管理。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class StoreSkill:
    """商店中的技能条目。"""

    id: str
    name: str
    description: str = ""
    author: str = ""
    version: str = "0.1.0"
    tags: list[str] = field(default_factory=list)
    rating: float = 0.0
    install_count: int = 0
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class SkillStore:
    """Skill 商店：发布+搜索+安装+评分。

    Usage::

        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="code-review", tags=["code", "review"]))
        results = store.search("code review")
        store.install("s1")
        store.rate("s1", rating=4.5)
    """

    def __init__(self) -> None:
        self._skills: dict[str, StoreSkill] = {}
        self._installed: set[str] = set()

    def publish(self, skill: StoreSkill) -> bool:
        if skill.id in self._skills:
            logger.warning("Skill %s already published", skill.id)
            return False
        self._skills[skill.id] = skill
        return True

    def unpublish(self, skill_id: str) -> bool:
        if skill_id not in self._skills:
            return False
        del self._skills[skill_id]
        self._installed.discard(skill_id)
        return True

    def update(self, skill_id: str, **kwargs: Any) -> bool:
        skill = self._skills.get(skill_id)
        if not skill:
            return False
        for key, value in kwargs.items():
            if hasattr(skill, key):
                setattr(skill, key, value)
        skill.updated_at = datetime.now()
        return True

    def search(
        self,
        query: str = "",
        tags: list[str] | None = None,
        limit: int = 20,
    ) -> list[StoreSkill]:
        """搜索技能：按名称/描述/标签匹配。"""
        results: list[tuple[float, StoreSkill]] = []
        query_lower = query.lower()
        tag_set = set(tags) if tags else set()

        for skill in self._skills.values():
            score = 0.0
            if query_lower and query_lower in skill.name.lower():
                score += 2.0
            if query_lower and query_lower in skill.description.lower():
                score += 1.0
            if tag_set and tag_set & set(skill.tags):
                score += 1.5 * len(tag_set & set(skill.tags))
            if tag_set:
                if tag_set & set(skill.tags):
                    results.append((score, skill))
            elif score > 0 or not query_lower:
                results.append((score, skill))
        results.sort(key=lambda x: (x[0], x[1].rating), reverse=True)
        return [s for _, s in results[:limit]]

    def install(self, skill_id: str) -> bool:
        if skill_id not in self._skills:
            return False
        if skill_id in self._installed:
            return True
        self._installed.add(skill_id)
        self._skills[skill_id].install_count += 1
        return True

    def uninstall(self, skill_id: str) -> bool:
        if skill_id not in self._installed:
            return False
        self._installed.discard(skill_id)
        return True

    def is_installed(self, skill_id: str) -> bool:
        return skill_id in self._installed

    def rate(self, skill_id: str, rating: float) -> bool:
        if skill_id not in self._skills:
            return False
        if not 0.0 <= rating <= 5.0:
            return False
        skill = self._skills[skill_id]
        if skill.rating == 0.0:
            skill.rating = rating
        else:
            skill.rating = (skill.rating + rating) / 2
        return True

    def get_skill(self, skill_id: str) -> StoreSkill | None:
        return self._skills.get(skill_id)

    def list_installed(self) -> list[StoreSkill]:
        return [self._skills[sid] for sid in self._installed if sid in self._skills]

    @property
    def total_skills(self) -> int:
        return len(self._skills)

    @property
    def installed_count(self) -> int:
        return len(self._installed)


__all__ = ["StoreSkill", "SkillStore"]
