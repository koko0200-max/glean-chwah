"""Invoke a specific skill directly — no LLM routing involved.

Demonstrates: ``SkillSystem.scan_directory()`` + ``get()`` + calling a
built-in skill's ``execute(args, context)`` coroutine by hand.
Also shows the fenced ```tool block format the agent itself uses.
Expected output: the calculator result "1036.0" and skill metadata.

Run (no API key needed):
    python examples/quickstart/03_skill_invocation.py
"""

import asyncio
from pathlib import Path

from gleanchwah.core import SkillSystem
from gleanchwah.skills.builtin import calculator

# When the LLM wants a tool, it emits a fenced block that UnifiedAgent
# parses and dispatches through the SkillSystem:
#
#     ```tool
#     calculator
#     {"expr": "sqrt(144) + 2 ** 10"}
#     ```
#
# Below we skip the LLM entirely and force the same skill ourselves.


async def main() -> None:
    # 1. Local skill registry (throwaway DB so we don't touch ~/.gleanchwah).
    skills = SkillSystem(db_path="./_example_skills.db")

    # 2. Import every built-in skill module (calculator, weather, ...).
    builtin_dir = Path(calculator.__file__).parent
    loaded = skills.scan_directory(builtin_dir)
    print(f"Loaded {loaded} built-in skills")

    # 3. Look up the one we want by name.
    skill = skills.get("calculator")
    if skill is None:
        raise RuntimeError("calculator skill not found — check builtin dir")
    print(f"Skill: {skill.name} v{skill.version} — {skill.description}")

    # 4. Execute the skill coroutine directly with explicit arguments.
    result = await calculator.execute({"expr": "sqrt(144) + 2 ** 10"}, {})
    print("sqrt(144) + 2 ** 10 =", result)

    # 5. Record usage so the learning loop sees this skill is valuable.
    skills.use("calculator")
    skills.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
        print("✅ 03_skill_invocation finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
