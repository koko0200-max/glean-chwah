"""Benchmark Runner CLI — 统一基准测试入口.

用法::

    python -m gleanchwah.benchmarks.run all
    python -m gleanchwah.benchmarks.run startup memory
    python -m gleanchwah.benchmarks.run chat --provider glm
    python -m gleanchwah.benchmarks.run --iterations 5 all
    python -m gleanchwah.benchmarks.run --json all > report.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from gleanchwah.benchmarks import (  # noqa: E402
    ChatLatencyBenchmark,
    MemoryBenchmark,
    OLAPBenchmark,
    StartupBenchmark,
)

logger = logging.getLogger(__name__)


BENCHMARKS = {
    "startup": StartupBenchmark,
    "memory": MemoryBenchmark,
    "chat": ChatLatencyBenchmark,
    "olap": OLAPBenchmark,
}


async def run_benchmarks(names: list[str], iterations: int, args: argparse.Namespace) -> list[dict]:
    results = []
    for name in names:
        if name == "all":
            target_names = list(BENCHMARKS.keys())
        elif name in BENCHMARKS:
            target_names = [name]
        else:
            print(f"Unknown benchmark: {name}, available: {list(BENCHMARKS.keys())}")
            continue

        for bm_name in target_names:
            cls = BENCHMARKS[bm_name]
            bm = (
                cls()
                if bm_name != "chat"
                else cls(
                    provider=args.provider,
                    rounds=args.rounds,
                )
            )
            try:
                result = await bm.run(iterations=iterations)
                results.append(result.to_dict())
            except Exception as e:
                logger.exception("Benchmark %s failed: %s", bm_name, e)
                results.append(
                    {
                        "name": bm_name,
                        "error": str(e),
                        "passed": False,
                    }
                )
    return results


def print_report(results: list[dict]) -> None:
    print("\n" + "=" * 70)
    print("  Performance Benchmark Report")
    print("=" * 70)
    for r in results:
        if "error" in r:
            print(f"  ✗ {r['name']:<20} ERROR: {r['error']}")
            continue
        status = "✓" if r["passed"] else "✗"
        print(
            f"  {status} {r['name']:<20} "
            f"duration={r['duration_ms']:>8.1f}ms "
            f"peak_mem={r['memory_peak_mb']:>6.1f}MB "
            f"note={r['note']}"
        )
    print("=" * 70)
    failed = sum(1 for r in results if not r.get("passed", True))
    print(f"  Passed: {len(results) - failed}/{len(results)}")
    if failed > 0:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Run performance benchmarks")
    parser.add_argument("benchmarks", nargs="+", help="Benchmark names or 'all'")
    parser.add_argument(
        "--iterations", "-i", type=int, default=3, help="Iterations per benchmark (default: 3)"
    )
    parser.add_argument("--provider", default="deepseek", help="LLM provider for chat benchmark")
    parser.add_argument("--rounds", type=int, default=5, help="Chat rounds per benchmark iteration")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of text report")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )

    results = asyncio.run(run_benchmarks(args.benchmarks, args.iterations, args))

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print_report(results)


if __name__ == "__main__":
    main()
