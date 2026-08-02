"""Benchmark Base — 所有基准测试的基类。"""

from __future__ import annotations

import logging
import time
import tracemalloc
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class BenchmarkResult:
    """一次基准测试的结果。"""

    name: str
    duration_ms: float
    memory_peak_mb: float
    extra: dict[str, Any] = field(default_factory=dict)
    passed: bool = True
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class BenchmarkRunner(ABC):
    """基准测试抽象基类。"""

    def __init__(self, name: str, target_ms: float | None = None, target_mb: float | None = None):
        self.name = name
        self.target_ms = target_ms
        self.target_mb = target_mb

    @abstractmethod
    async def run_once(self) -> dict[str, Any]:
        """执行一次测试，返回额外指标（如 records count、tokens 等）。"""

    async def run(self, iterations: int = 1) -> BenchmarkResult:
        """运行 N 次，取平均。"""
        durations: list[float] = []
        last_extra: dict[str, Any] = {}
        # 整个 run 期间监控峰值内存
        tracemalloc.start()
        try:
            for i in range(iterations):
                start = time.monotonic()
                last_extra = await self.run_once()
                duration_ms = (time.monotonic() - start) * 1000
                durations.append(duration_ms)
                logger.info("  [%s] iter %d/%d: %.1fms", self.name, i + 1, iterations, duration_ms)
        finally:
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()

        avg_ms = sum(durations) / len(durations) if durations else 0
        peak_mb = peak / 1024 / 1024

        # 判断是否通过
        passed = True
        notes: list[str] = []
        if self.target_ms is not None and avg_ms > self.target_ms:
            passed = False
            notes.append(f"duration {avg_ms:.1f}ms exceeds target {self.target_ms}ms")
        if self.target_mb is not None and peak_mb > self.target_mb:
            passed = False
            notes.append(f"memory {peak_mb:.1f}MB exceeds target {self.target_mb}MB")

        return BenchmarkResult(
            name=self.name,
            duration_ms=round(avg_ms, 2),
            memory_peak_mb=round(peak_mb, 2),
            extra={**last_extra, "iterations": iterations},
            passed=passed,
            note="; ".join(notes) if notes else "OK",
        )
