"""Chat 响应时间基准测试.

目标：< 2000ms（DeepSeek-v4-flash）
注意：此 benchmark 需要真实 API Key（环境变量 DEEPSEEK_API_KEY）
"""

from __future__ import annotations

import os

from gleanchwah.benchmarks.base import BenchmarkRunner


class ChatLatencyBenchmark(BenchmarkRunner):
    """测量单轮 chat 的响应时间。"""

    def __init__(
        self,
        provider: str = "deepseek",
        model: str = "deepseek-v4-flash",
        rounds: int = 5,
        prompt: str = "用一句话介绍中财化建业的产品线。",
    ):
        super().__init__(
            name=f"chat_latency_{provider}",
            target_ms=2000.0,
        )
        self.provider = provider
        self.model = model
        self.rounds = rounds
        self.prompt = prompt

    async def run_once(self) -> dict[str, int]:
        from gleanchwah.core.models import ModelFactory

        api_key = os.environ.get(f"GLEANCHWAH_{self.provider.upper()}_API_KEY") or os.environ.get(
            f"{self.provider.upper()}_API_KEY", ""
        )
        factory = ModelFactory(api_keys={self.provider: api_key})

        # 多轮取平均
        for _ in range(self.rounds):
            reply = await factory.chat(
                provider=self.provider,
                model=self.model,
                messages=[{"role": "user", "content": self.prompt}],
                max_tokens=200,
            )
            if not reply:
                return {"rounds": 0, "reply_len": 0}
        return {
            "rounds": self.rounds,
            "reply_len": len(reply) if reply else 0,
        }
