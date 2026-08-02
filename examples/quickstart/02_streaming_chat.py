"""Streaming chat — print tokens as they arrive.

Demonstrates: ``UnifiedAgent.run_stream()`` (an async generator of text
chunks) versus the blocking ``run()``.
Expected output: the answer printed incrementally, then
"✅ 02_streaming_chat finished".

Run:
    export GLEANCHWAH_LLM_API_KEY=sk-...
    python examples/quickstart/02_streaming_chat.py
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
            id="stream-agent",
            name="streamer",
            model=os.getenv("GLEANCHWAH_LLM_MODEL", "deepseek-chat"),
            model_provider=os.getenv("GLEANCHWAH_EXAMPLE_PROVIDER", "deepseek"),
        ),
        model_factory=ctx.model_factory,
        memory=ctx.memory,
        skills=ctx.skill_system,
        event_bus=ctx.event_bus,
    )

    print("Assistant: ", end="", flush=True)

    # run_stream() yields text chunks as the LLM produces them —
    # ideal for CLI / web UIs where perceived latency matters.
    async for chunk in agent.run_stream("Count from 1 to 5, one number per line."):
        print(chunk, end="", flush=True)

    print()  # final newline after the stream ends


if __name__ == "__main__":
    try:
        asyncio.run(main())
        print("✅ 02_streaming_chat finished")
    except Exception as exc:
        print(f"\n❌ Failed: {exc}")
        print("Hint: set GLEANCHWAH_LLM_API_KEY, or GLEANCHWAH_EXAMPLE_PROVIDER=mock")
