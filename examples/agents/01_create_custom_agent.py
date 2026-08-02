"""Create and persist a custom agent configuration.

Demonstrates: ``AgentConfig`` + ``AgentManager.create()/get()/list()``.
Configs are stored in SQLite, so they survive process restarts.
Expected output: the created agent's id/name and the total agent count.

Run (no API key needed):
    python examples/agents/01_create_custom_agent.py
"""

from gleanchwah.core.agent_manager import AgentManager
from gleanchwah.types import AgentConfig


def main() -> None:
    # Throwaway DB path — use the default (~/.gleanchwah/data/agents.db)
    # in real applications so the CLI and desktop app see the same agents.
    mgr = AgentManager(db_path="./_example_agents.db")

    # A specialised code-review agent: its own prompt, model and skills.
    config = AgentConfig(
        id="code-reviewer",
        name="Code Reviewer",
        model="deepseek-chat",
        model_provider="deepseek",
        system_prompt=(
            "You are a strict senior code reviewer. Point out bugs, "
            "security issues and style problems. Be concise."
        ),
        skills=["code-execution", "regex_tool", "file_operations"],
        role="coder",
        capabilities=["code", "review", "python"],
        temperature=0.2,          # low temperature → deterministic reviews
        max_tokens=2048,
    )

    try:
        created = mgr.create(config)
        print(f"Created agent: {created.name} (id={created.id})")
    except ValueError:
        # create() raises if the id already exists — that's fine on re-runs.
        print("Agent 'code-reviewer' already exists, reusing it")

    # Read back from the persistent store.
    fetched = mgr.get("code-reviewer")
    print(f"Fetched: role={fetched.role} temp={fetched.temperature} "
          f"skills={fetched.skills}")

    print(f"Total agents in DB: {len(mgr.list())}")
    mgr.close()


if __name__ == "__main__":
    try:
        main()
        print("✅ 01_create_custom_agent finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
