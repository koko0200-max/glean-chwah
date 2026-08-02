"""Crystallizer — creates actual Skill objects from reflections."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from gleanchwah.types import Skill, SkillSource, SkillState

logger = logging.getLogger(__name__)

# Default directory for crystallized skill files.
CRYSTAL_SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills" / "crystallized"

SKILL_MD_TEMPLATE = """---
name: {name}
description: {description}
category: {category}
version: {version}
---

{instructions}
"""


class SimpleSkillRegistry:
    """In-memory skill management subsystem for GleanChwah.

    Provides basic CRUD operations for :class:`Skill` objects.
    This is a lightweight placeholder for testing and learning-loop use;
    production should use the full ``gleanchwah.core.skills.SkillSystem``
    which adds database persistence and state auto-transition.
    """

    def __init__(self) -> None:
        """Initialize an empty skill registry."""
        self._skills: dict[str, Skill] = {}

    # ── Query ─────────────────────────────────────────────────────────

    def get(self, name: str) -> Skill | None:
        """Retrieve a skill by name.

        Args:
            name: The skill name.

        Returns:
            The ``Skill`` object, or ``None`` if not found.
        """
        return self._skills.get(name)

    def list_active(self) -> list[Skill]:
        """Return all skills with state ``active``."""
        return [s for s in self._skills.values() if s.state == SkillState.active]

    def list_all(self) -> list[Skill]:
        """Return every registered skill."""
        return list(self._skills.values())

    def contains(self, name: str) -> bool:
        """Check whether a skill with the given name is registered."""
        return name in self._skills

    # ── Modify ────────────────────────────────────────────────────────

    def add(self, skill: Skill) -> None:
        """Register a skill.

        If a skill with the same name already exists, it is overwritten
        and the new skill's ``use_count`` is carried over.

        Args:
            skill: The ``Skill`` to register.
        """
        existing = self._skills.get(skill.name)
        if existing is not None:
            skill.use_count = existing.use_count
        self._skills[skill.name] = skill
        logger.debug("Skill '%s' registered in SimpleSkillRegistry", skill.name)

    def activate(self, name: str) -> bool:
        """Set a skill's state to ``active``.

        Args:
            name: Skill name.

        Returns:
            ``True`` if the skill was found and updated.
        """
        skill = self._skills.get(name)
        if skill is None:
            logger.warning("Cannot activate unknown skill '%s'", name)
            return False
        skill.state = SkillState.active
        logger.debug("Skill '%s' activated", name)
        return True

    def archive(self, name: str) -> bool:
        """Set a skill's state to ``archived``.

        Args:
            name: Skill name.

        Returns:
            ``True`` if the skill was found and updated.
        """
        skill = self._skills.get(name)
        if skill is None:
            logger.warning("Cannot archive unknown skill '%s'", name)
            return False
        skill.state = SkillState.archived
        logger.debug("Skill '%s' archived", name)
        return True

    def mark_stale(self, name: str) -> bool:
        """Set a skill's state to ``stale``.

        Args:
            name: Skill name.

        Returns:
            ``True`` if the skill was found and updated.
        """
        skill = self._skills.get(name)
        if skill is None:
            logger.warning("Cannot mark unknown skill '%s' as stale", name)
            return False
        skill.state = SkillState.stale
        logger.debug("Skill '%s' marked stale", name)
        return True

    def remove(self, name: str) -> bool:
        """Remove a skill from the registry entirely.

        Args:
            name: Skill name to remove.

        Returns:
            ``True`` if the skill existed and was removed.
        """
        if name in self._skills:
            del self._skills[name]
            logger.debug("Skill '%s' removed from SimpleSkillRegistry", name)
            return True
        return False

    def register(self, skill: Skill) -> None:
        """Alias for :meth:`add` — for API compatibility with core SkillSystem."""
        self.add(skill)


class Crystallizer:
    """Creates and persists :class:`Skill` objects from reflection data.

    Responsibilities:

    1. Convert a reflection dict into a ``Skill`` object.
    2. Write the skill's ``SKILL.md`` file to disk.
    3. Register the skill in the ``SkillSystem``.
    4. Support rollback (uninstall) of crystallized skills.
    """

    def __init__(
        self,
        skills_dir: str | Path | None = None,
    ) -> None:
        """Initialize the crystallizer.

        Args:
            skills_dir: Directory where skill markdown files will be written.
                Defaults to ``<package_root>/skills/crystallized/``.
        """
        self._skills_dir = Path(skills_dir or CRYSTAL_SKILLS_DIR)
        self._skills_dir.mkdir(parents=True, exist_ok=True)

    # ── Core workflow ─────────────────────────────────────────────────

    def crystallize(
        self,
        reflection: dict[str, Any],
        skill_system: SimpleSkillRegistry | Any,
        trace_id: str | None = None,
    ) -> Skill | None:
        """Convert a reflection dict into a registered ``Skill``.

        The skill is written to disk and added to the provided
        ``SimpleSkillRegistry``.

        Args:
            reflection: A reflection dict with keys ``skill_name``,
                ``description``, ``instructions``, ``category``, and
                ``related_tools``.
            skill_system: The registry to register the skill in.
                Accepts both ``SimpleSkillRegistry`` and
                ``gleanchwah.core.skills.SkillSystem``.
            trace_id: Optional trace ID to set as ``created_by``.

        Returns:
            The created ``Skill``, or ``None`` if the reflection is
            invalid.
        """
        skill_name = reflection.get("skill_name", "").strip()
        if not skill_name:
            logger.error("Reflection missing 'skill_name', cannot crystallize")
            return None

        skill = Skill(
            name=skill_name,
            description=reflection.get("description", ""),
            source=SkillSource.crystallized,
            state=SkillState.active,
            instructions=reflection.get("instructions", ""),
            category=reflection.get("category", "general"),
            version="1.0.0",
            related_skills=reflection.get("related_tools", []),
            created_by=trace_id,
        )

        # Write SKILL.md to disk
        skill.file_path = self.save_skill(skill)

        # Register in the skill system
        if skill_system is not None:
            skill_system.register(skill)
        else:
            logger.warning(
                "skill_system is None — crystallized skill '%s' not registered", skill.name
            )

        logger.debug(
            "Crystallized skill '%s' → %s",
            skill.name,
            skill.file_path,
        )
        return skill

    # ── File persistence ──────────────────────────────────────────────

    @staticmethod
    def _sanitize_filename(name: str) -> str:
        """Sanitize a skill name for use as a filename."""
        import re

        safe = re.sub(r"[^a-zA-Z0-9\-_]", "-", name)
        safe = re.sub(r"-+", "-", safe).strip("-")
        return safe if safe else "auto-skill"

    def save_skill(self, skill: Skill) -> str:
        """Write a skill's ``SKILL.md`` file to the crystallized directory.

        The file is named ``<skill_name>.md`` inside ``skills_dir``.

        Args:
            skill: The skill to persist.

        Returns:
            The absolute file path of the written ``SKILL.md``.
        """
        safe_name = self._sanitize_filename(skill.name)
        file_path = self._skills_dir / f"{safe_name}.md"

        content = SKILL_MD_TEMPLATE.format(
            name=skill.name,
            description=skill.description,
            category=skill.category,
            version=skill.version,
            instructions=skill.instructions,
        )

        file_path.write_text(content, encoding="utf-8")
        logger.debug("Wrote SKILL.md for '%s' at %s", skill.name, file_path)
        return str(file_path.resolve())

    # ── Rollback ──────────────────────────────────────────────────────

    def rollback(self, skill_name: str, skill_system: SimpleSkillRegistry | Any) -> bool:
        """Remove a crystallized skill — both file and registration.

        Args:
            skill_name: The name of the skill to remove.
            skill_system: The registry to remove the skill from.

        Returns:
            ``True`` if the skill was successfully rolled back.
        """
        # Remove from registry
        removed = skill_system.remove(skill_name)

        # Remove SKILL.md from disk
        file_path = self._skills_dir / f"{self._sanitize_filename(skill_name)}.md"
        if file_path.exists():
            file_path.unlink()
            logger.debug("Deleted SKILL.md for '%s'", skill_name)
            removed = True
        else:
            logger.debug("No SKILL.md found for '%s' to delete", skill_name)

        if removed:
            logger.debug("Rolled back crystallized skill '%s'", skill_name)
        else:
            logger.warning(
                "Nothing to roll back for skill '%s'",
                skill_name,
            )

        return removed
