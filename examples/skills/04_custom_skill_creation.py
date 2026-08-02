"""Register your own skill in the SkillSystem.

Demonstrates: building a ``Skill`` dataclass, ``register()``,
lifecycle transitions (``deactivate``/``activate``/``archive``) and
lookup via ``get()``/``find()``.
Expected output: the registered skill's details and state changes.

Run (no API key needed):
    python examples/skills/04_custom_skill_creation.py
"""

from gleanchwah.core import SkillSystem
from gleanchwah.types import Skill, SkillSource


def main() -> None:
    skills = SkillSystem(db_path="./_example_skills.db")

    # 1. Define a skill. `instructions` is the prompt-level how-to that
    #    gets injected when the agent decides to use this skill.
    my_skill = Skill(
        name="release-notes-writer",
        description="Draft release notes from a list of merged PRs",
        source=SkillSource.manual,
        category="writing",
        version="1.0.0",
        instructions=(
            "Group PRs into Features / Fixes / Chores. One bullet per PR, "
            "imperative mood, mention breaking changes first."
        ),
        capabilities=["release", "changelog", "writing"],
    )

    # 2. register() upserts by name — safe to run repeatedly.
    skills.register(my_skill)
    print(f"Registered: {my_skill.name} v{my_skill.version}")

    # 3. Look it up like the agent would.
    fetched = skills.get("release-notes-writer")
    print(f"State: {fetched.state.value} | category: {fetched.category}")

    hits = skills.find("release")
    print(f"find('release') -> {[s.name for s in hits]}")

    # 4. Lifecycle: active → stale (deactivate) → active → archived.
    skills.deactivate("release-notes-writer")
    print("After deactivate:", skills.get("release-notes-writer").state.value)
    skills.activate("release-notes-writer")
    print("After activate:  ", skills.get("release-notes-writer").state.value)

    skills.close()


if __name__ == "__main__":
    try:
        main()
        print("✅ 04_custom_skill_creation finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
