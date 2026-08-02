"""Hello Agent — the simplest possible GleanChwah chat.

Demonstrates: ``bootstrap()`` one-call stack init + ``UnifiedAgent.run()``.
Expected output: the assistant's reply text, then a trace line and
"✅ 01_hello_agent finished".

Run:
    export GLEANCHWAH_LLM_API_KEY=sk-...     # DeepSeek-compatible key
    python examples/quickstart/01_hello_agent.py

Tip: set GLEANCHWAH_EXAMPLE_PROVIDER=mock to run fully offline.
"""

import asyncio
import os

from gleanchwah.core.agent import UnifiedAgent
from gleanchwah.core.bootstrap import bootstrap
from gleanchwah.types import AgentConfig


async def main() -> None:
    # 1. Wire the whole stack: models, memory, skills, event bus, learning.
    ctx = bootstrap()

    # 2. Configure the agent. Provider "mock" works without any API key.
    provider = os.getenv("GLEANCHWAH_EXAMPLE_PROVIDER",
                         ctx.config["llm"].get("provider", "deepseek"))
    config = AgentConfig(
        id="hello-agent",
        name="hello",
        model=os.getenv("GLEANCHWAH_LLM_MODEL", "deepseek-chat"),
        model_provider=provider,
        system_prompt="You are a friendly assistant. Keep answers short.",
    )

    # 3. Bind the agent to the shared subsystems from AppContext.
    agent = UnifiedAgent(
        config=config,
        model_factory=ctx.model_factory,
        memory=ctx.memory,
        skills=ctx.skill_system,
        event_bus=ctx.event_bus,
        learning_loop=ctx.learning_loop,
    )

    # 4. One-shot question → AgentResult(response, trace, memory_ids).
    result = await agent.run("Say hello and introduce yourself in one sentence.")

    print("Assistant:", result.response)
    print(f"[trace] model={result.trace.model} "
          f"tokens={result.trace.tokens_used} success={result.trace.success}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
        print("✅ 01_hello_agent finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
        print("Hint: set GLEANCHWAH_LLM_API_KEY, or GLEANCHWAH_EXAMPLE_PROVIDER=mock")
