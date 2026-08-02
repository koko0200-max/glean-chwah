"""启动时间基准测试."""

from __future__ import annotations

from gleanchwah.benchmarks.base import BenchmarkRunner


class StartupBenchmark(BenchmarkRunner):
    """测量 gleanchwah.bootstrap() 启动时间。

    目标：< 5000ms（不含 ML 模型加载）
    """

    def __init__(self, iterations: int = 3):
        super().__init__(
            name="startup",
            target_ms=5000.0,
        )
        self.iterations = iterations

    async def run_once(self) -> dict[str, int]:
        from gleanchwah.core.bootstrap import bootstrap

        ctx = bootstrap()
        return {
            "subsystems_loaded": len(
                [a for a in dir(ctx) if not a.startswith("_") and a not in ("config",)]
            ),
        }
