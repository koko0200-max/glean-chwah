"""Multi-turn conversation — context is preserved between calls.

Demonstrates: consecutive ``agent.run()`` calls sharing history,
the ``agent.history`` property, and ``agent.reset_history()``.
Expected output: two answers (the second one referencing the first),
the turn count, then "✅ 04_multi_turn finished".

Run:
    export GLEANCHWAH_LLM_API_KEY=sk-...
    python examples/quickstart/04_multi_turn.py
"""

import asyncio
import os

from gleanchwah.core.agent import UnifiedAgent
from gleanchwah.core.bootstrap import bootstrap
from gleanchwah.types import AgentConfig


async def main() -> None:
    ctx = bootstrap()

    agent = UnifiedAgent(
        config=AgentConfig(
            id="multi-turn-agent",
            model=os.getenv("GLEANCHWAH_LLM_MODEL", "deepseek-chat"),
            model_provider=os.getenv("GLEANCHWAH_EXAMPLE_PROVIDER", "deepseek"),
        ),
        model_factory=ctx.model_factory,
        memory=ctx.memory,
        skills=ctx.skill_system,
        event_bus=ctx.event_bus,
    )

    # Turn 1 — establish a fact.
    r1 = await agent.run("My favorite number is 42. Remember that.")
    print("Turn 1:", r1.response[:120])

    # Turn 2 — the agent keeps the last 10 turns in its prompt window,
    # so it can answer without us repeating the fact.
    r2 = await agent.run("What is my favorite number, doubled?")
    print("Turn 2:", r2.response[:120])

    # Inspect the in-memory history (user + assistant messages).
    print(f"History holds {len(agent.history)} messages")

    # Wipe the short-term history — long-term memory (SQLite) is untouched.
    agent.reset_history()
    print(f"After reset: {len(agent.history)} messages")


if __name__ == "__main__":
    try:
        asyncio.run(main())
        print("✅ 04_multi_turn finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
        print("Hint: set GLEANCHWAH_LLM_API_KEY, or GLEANCHWAH_EXAMPLE_PROVIDER=mock")
