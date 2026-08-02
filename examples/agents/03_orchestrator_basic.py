"""Multi-agent orchestration — decompose a task across agents.

Demonstrates: ``OrchestratorAgent.execute()`` which routes a query,
decomposes it into a task graph, runs sub-tasks (in parallel where
possible) and assembles a final response.
Expected output: routing decision, final response and per-task status.

Run:
    export GLEANCHWAH_LLM_API_KEY=sk-...
    python examples/agents/03_orchestrator_basic.py
"""

import asyncio

from gleanchwah.core.bootstrap import bootstrap


async def main() -> None:
    # bootstrap() builds the orchestrator wired to the agent manager,
    # skill registry, model factory, memory and learning loop.
    ctx = bootstrap()
    orchestrator = ctx.orchestrator

    query = (
        "Summarize what a binary search is, then write a Python "
        "implementation of it."
    )

    # 1. Ask the router which agent would take this query as-is.
    agent_id = await orchestrator.get_agent_for_query(query)
    print(f"Router picks agent: {agent_id}")

    # 2. Full orchestration: decompose → execute task graph → assemble.
    result = await orchestrator.execute(query)

    print("\n=== Final response ===")
    print(result.response[:500])

    print("\n=== Task breakdown ===")
    for task in result.tasks:
        print(f"- [{task.status.value}] agent={task.agent_id} "
              f"query={task.query[:60]!r}")

    print(f"\ntasks={len(result.tasks)} parallel={result.parallel_count} "
          f"tokens={result.total_tokens} duration={result.duration_ms:.0f}ms")


if __name__ == "__main__":
    try:
        asyncio.run(main())
        print("✅ 03_orchestrator_basic finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
        print("Hint: orchestration needs a working LLM provider (API key).")
