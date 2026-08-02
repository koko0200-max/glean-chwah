"""OLAP 聚合时间基准测试."""

from __future__ import annotations

from typing import Any

from gleanchwah.benchmarks.base import BenchmarkRunner


class OLAPBenchmark(BenchmarkRunner):
    """OLAP 聚合查询时间（drill/pivot）。

    目标：< 500ms（10 万行数据）
    """

    def __init__(self, rows: int = 100_000):
        super().__init__(name="olap", target_ms=500.0)
        self.rows = rows

    async def run_once(self) -> dict[str, Any]:
        import random

        import pandas as pd

        from gleanchwah.engine.olap import DataCube

        # 构造随机数据
        cities = ["Beijing", "Shanghai", "Guangzhou", "Shenzhen", "Hangzhou"]
        data = [
            [random.choice(cities), random.randint(2024, 2026), random.randint(100, 1000)]
            for _ in range(self.rows)
        ]
        df = pd.DataFrame(data, columns=["city", "year", "sales"])

        # DataCube 直接接受 DataFrame；drill 需要显式 measure + rows
        cube = DataCube(df)
        result = cube.drill(measure="sales", rows=["city"])
        return {"rows": self.rows, "result": str(type(result).__name__)}
