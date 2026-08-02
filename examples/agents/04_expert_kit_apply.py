"""Expert kits — apply a pre-configured skill bundle to an agent role.

Demonstrates: ``ExpertKits.scan_directory()/list()/apply()``. A kit is a
JSON file (see skills/kits/*.json) bundling skills for a role such as
data_analyst, developer or supply_chain.
Expected output: the list of available kits and how many skills the
"data_analyst" kit activated in the skill system.

Run (no API key needed):
    python examples/agents/04_expert_kit_apply.py
"""

from gleanchwah.core.bootstrap import bootstrap


def main() -> None:
    ctx = bootstrap()  # scans skills/kits/ automatically
    kits = ctx.expert_kits

    # 1. Browse available kits.
    print(f"{'Kit':<18} {'Skills':>6}  Description")
    print("-" * 70)
    for kit in kits.list():
        print(f"{kit.name:<18} {len(kit.skills):>6}  {kit.description[:40]}")

    if not kits.names():
        print("No kits found — run from the repository root so that "
              "skills/kits/*.json can be discovered.")
        return

    # 2. Pick one kit and inspect it.
    name = "data_analyst" if "data_analyst" in kits.names() else kits.names()[0]
    kit = kits.get(name)
    print(f"\nApplying kit {kit.icon} {kit.name}: {kit.skills}")

    # 3. apply() registers/activates the kit's skills in the SkillSystem
    #    and returns how many were applied.
    applied = kits.apply(name, ctx.skill_system)
    print(f"Applied {applied} skills from kit '{name}'")

    # An agent can now reference the kit in its config:
    #   AgentConfig(id="analyst", expert_kit="data_analyst", role="analyst")


if __name__ == "__main__":
    try:
        main()
        print("✅ 04_expert_kit_apply finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
