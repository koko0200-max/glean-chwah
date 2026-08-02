"""Skill contract — Protocol and type definitions for GleanChwah skills.

All 27 built-in skills follow this implicit contract.  Making it explicit via
``typing.Protocol`` provides static checking and self-documentation.
"""

from __future__ import annotations

from typing import Any, Protocol


class SkillModule(Protocol):
    """Protocol that every GleanChwah skill module must satisfy.

    Usage::

        # my_skill.py
        skill_meta = {"name": "my-skill", ...}

        async def execute(args: dict, context: dict) -> str:
            ...

    The ``SkillSystem`` scans directories for modules with these attributes
    and registers them automatically.
    """

    skill_meta: dict[str, str]

    async def execute(self, args: dict[str, Any], context: dict[str, Any]) -> str:
        """Run the skill with given arguments.

        Args:
            args: Skill-specific parameters keyed by name.
            context: Runtime context (may contain model_factory, logger, etc.).

        Returns:
            Human-readable result string.
        """
        ...
