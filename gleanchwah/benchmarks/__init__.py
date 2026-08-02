"""Performance Benchmarks — Phase B 性能基线测试.

提供 4 类基准测试：
  1. StartupBenchmark — 启动时间
  2. MemoryBenchmark — 内存占用
  3. ChatLatencyBenchmark — Chat 响应时间
  4. OLAPBenchmark — OLAP 聚合时间

运行::

    python -m gleanchwah.benchmarks.run all
    python -m gleanchwah.benchmarks.run startup memory
    python -m gleanchwah.benchmarks.run chat --provider deepseek --rounds 5
"""

from gleanchwah.benchmarks.base import BenchmarkResult, BenchmarkRunner
from gleanchwah.benchmarks.chat_latency import ChatLatencyBenchmark
from gleanchwah.benchmarks.memory import MemoryBenchmark
from gleanchwah.benchmarks.olap import OLAPBenchmark
from gleanchwah.benchmarks.startup import StartupBenchmark

__all__ = [
    "BenchmarkResult",
    "BenchmarkRunner",
    "StartupBenchmark",
    "MemoryBenchmark",
    "ChatLatencyBenchmark",
    "OLAPBenchmark",
]
