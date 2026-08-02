"""Skill: my_skill.

Auto-generated scaffold. Implement the ``execute`` coroutine below.
"""

from __future__ import annotations

from typing import Any

skill_meta = {
    "name": "my_skill",
    "description": "demo",
    "category": "custom",
    "version": "0.1.0",
}


async def execute(args: dict, context: dict) -> str:
    """Execute the skill.

    Args:
        args: Skill arguments passed by the orchestrator.
        context: Runtime context (logger, memory, llm, ...).

    Returns:
        A human-readable result string.
    """
    logger = context.get("logger")
    if logger:
        logger.info("[my_skill] invoked with %s", args)
    # TODO: implement skill logic
    return f"[my_skill] received args: {args}"
