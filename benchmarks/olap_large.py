"""OLAP large-scale benchmark — validates the substrate/planner at scale.

Generates a synthetic sales dataset (default 5M rows; use --rows up to
100_000_000 to stress DuckDB), writes it to Parquet, then times the same
drill/rank operations across three execution paths:

1. pandas backend (in-memory groupby)
2. DuckDB backend over an in-memory relation
3. DuckDB backend reading the Parquet file directly (no full Python load)

Also reports two-level cache hit-rate on the Parquet path.

Run::

    python benchmarks/olap_large.py                 # 5M rows, pandas + duckdb
    python benchmarks/olap_large.py --rows 50000000 # 50M rows
    python benchmarks/olap_large.py --no-duckdb     # pandas only
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import numpy as np
import pandas as pd

# Make the repo importable when run as a script.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gleanchwah.engine.substrate import (  # noqa: E402
    PandasBackend,
    available_backends,
    get_backend,
)
from gleanchwah.engine.planner import (  # noqa: E402
    PlanCache,
    ResultCache,
    build_drill,
    build_rank,
    execute,
)

REGIONS = ["North", "South", "East", "West"]
CATEGORIES = ["A", "B", "C", "D", "E"]
MONTHS = [f"2026-{m:02d}" for m in range(1, 13)]


def generate(n: int) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "region": rng.choice(REGIONS, n),
            "city": rng.choice([f"City{i}" for i in range(200)], n),
            "category": rng.choice(CATEGORIES, n),
            "month": rng.choice(MONTHS, n),
            "sales": rng.integers(1, 1000, n).astype("int64"),
            "qty": rng.integers(1, 50, n).astype("int64"),
        }
    )


def _time(fn, label: str):
    t0 = time.perf_counter()
    res = fn()
    dt = time.perf_counter() - t0
    print(f"  {label:<34} {dt:8.3f}s  rows_out={len(res)}")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rows", type=int, default=5_000_000)
    ap.add_argument("--parquet", default=None, help="reuse an existing parquet file")
    ap.add_argument("--no-duckdb", action="store_true")
    ap.add_argument("--keep", action="store_true", help="keep the generated parquet")
    args = ap.parse_args()

    path = args.parquet or os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        f"_bench_{args.rows}.parquet",
    )

    if args.parquet and os.path.exists(path):
        print(f"Reading existing parquet: {path}")
        df = pd.read_parquet(path)
    else:
        print(f"Generating {args.rows:,} rows ...")
        df = generate(args.rows)
        df.to_parquet(path, index=False)
        print(f"  wrote {path}")
    print(f"Dataset: {len(df):,} rows x {len(df.columns)} cols\n")

    # ── 1. pandas backend ──────────────────────────────────────────────────
    print("[pandas backend]")
    pb = PandasBackend()
    pf = pb.from_pandas(df)
    pc, rc = PlanCache(), ResultCache()
    _time(lambda: execute(build_drill("sales", ["city"], None, None, "sum"), pf, pc, rc),
          "sum sales by city")
    _time(lambda: execute(build_drill("sales", ["region", "category"], None, None, "sum"), pf, pc, rc),
          "sum by region+category")
    _time(lambda: execute(build_rank("sales", "city", 10, False, "sum"), pf, pc, rc),
          "top-10 city by sales")
    print(f"  cache: {rc.stats()}\n")

    # ── 2 & 3. DuckDB backends ─────────────────────────────────────────────
    if not args.no_duckdb and "duckdb" in available_backends():
        duck = get_backend("duckdb")

        print("[DuckDB backend — in-memory relation]")
        df_inmem = duck.from_pandas(df)
        pc2, rc2 = PlanCache(), ResultCache()
        _time(lambda: execute(build_drill("sales", ["city"], None, None, "sum"), df_inmem, pc2, rc2),
              "sum sales by city")
        _time(lambda: execute(build_drill("sales", ["region", "category"], None, None, "sum"), df_inmem, pc2, rc2),
              "sum by region+category")
        _time(lambda: execute(build_rank("sales", "city", 10, False, "sum"), df_inmem, pc2, rc2),
              "top-10 city by sales")
        print(f"  cache: {rc2.stats()}\n")

        print("[DuckDB backend — from Parquet (no full Python load)]")
        df_parquet = duck.from_parquet(path)
        rc3 = ResultCache()
        _time(lambda: execute(build_drill("sales", ["city"], None, None, "sum"), df_parquet, None, rc3),
              "run #1 (compute)")
        _time(lambda: execute(build_drill("sales", ["city"], None, None, "sum"), df_parquet, None, rc3),
              "run #2 (result cache hit)")
        print(f"  cache: {rc3.stats()}\n")

        if not args.keep:
            try:
                os.remove(path)
            except OSError:
                pass
    else:
        if not args.no_duckdb:
            print("[duckdb not available — install with: pip install duckdb]\n")
        if args.keep:
            pass

    print("Done.")


if __name__ == "__main__":
    main()
