"""Switch between agents — one "current" agent at a time.

Demonstrates: ``AgentManager.switch()`` and ``current_agent``, the same
mechanism behind the CLI command ``gleanchwah agents switch <id>``.
Note: each UnifiedAgent keeps its own history; long-term memory
(UnifiedMemory) is shared, so facts survive switching.
Expected output: the current agent name changing from writer to coder.

Run (no API key needed):
    python examples/agents/02_agent_switching.py
"""

from gleanchwah.core.agent_manager import AgentManager
from gleanchwah.types import AgentConfig


def main() -> None:
    mgr = AgentManager(db_path="./_example_agents.db")

    # Register two specialised agents (idempotent across re-runs).
    for cfg in (
        AgentConfig(id="writer", name="Tech Writer", role="writer",
                    system_prompt="You write clear documentation.",
                    capabilities=["docs", "writing"]),
        AgentConfig(id="coder", name="Python Coder", role="coder",
                    system_prompt="You write clean Python code.",
                    capabilities=["code", "python"]),
    ):
        try:
            mgr.create(cfg)
        except ValueError:
            pass  # already exists

    # Make "writer" the active agent. (current_agent is a property.)
    mgr.switch("writer")
    print("Current agent:", mgr.current_agent.name)

    # ... later, hand the session over to the coder.
    mgr.switch("coder")
    current = mgr.current_agent
    print("Current agent:", current.name, "| role:", current.role)

    # Capability-based lookup — used by the orchestrator for routing.
    matches = mgr.find_by_capability("python")
    print("Agents that can handle 'python':", [a.id for a in matches])

    mgr.close()


if __name__ == "__main__":
    try:
        main()
        print("✅ 02_agent_switching finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
