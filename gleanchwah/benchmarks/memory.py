"""内存占用基准测试."""

from __future__ import annotations

from gleanchwah.benchmarks.base import BenchmarkRunner


class MemoryBenchmark(BenchmarkRunner):
    """测量完整 bootstrap + 5 个内置技能加载后的内存占用。

    目标：< 500 MB（不含 chromadb/torch）
    """

    def __init__(self, skill_count: int = 5):
        super().__init__(
            name="memory",
            target_mb=500.0,
        )
        self.skill_count = skill_count

    async def run_once(self) -> dict[str, int]:
        from gleanchwah.core.bootstrap import bootstrap

        ctx = bootstrap()
        # 触发技能加载
        loaded = ctx.skill_system.scan_directory(
            __import__("pathlib").Path(__file__).parent.parent / "skills" / "builtin"
        )
        return {
            "skills_loaded": loaded,
            "subsystems": 11,
        }
