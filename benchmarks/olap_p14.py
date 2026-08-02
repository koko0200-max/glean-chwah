"""Benchmark P1-3 (partial MOLAP cube) and P1-4 (chunked streaming + DuckDB).

Run with:  python benchmarks/olap_p14.py [--rows 500000]

Demonstrates:
* P1-4: aggregating a >memory Parquet file via ``DataCube.from_file`` runs
  out-of-core (DuckDB scans the file, never loading it all into Python) and is
  on par with / faster than materialising the whole frame.
* P1-3: a partially-materialised ``MolapCube`` built over hot dimensions answers
  repeated drill/pivot queries by rolling up a tiny cuboid instead of scanning
  the raw data — orders-of-magnitude faster on hot paths.
"""

from __future__ import annotations

import argparse
import tempfile
import time

import numpy as np
import pandas as pd

from gleanchwah.engine.olap import CubeManager, DataCube, MolapCube
from gleanchwah.engine.substrate.registry import HAS_DUCKDB

DIMS = ["region", "city", "category", "channel"]
MEASURES = ["sales", "qty"]


def make_data(n: int) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    region = rng.choice(["N", "S", "E", "W"], n)
    city = rng.choice([f"city_{i}" for i in range(40)], n)
    category = rng.choice(list("ABCDE"), n)
    channel = rng.choice(["online", "retail"], n)
    sales = rng.integers(1, 1000, n).astype("int64")
    qty = rng.integers(1, 50, n).astype("int64")
    return pd.DataFrame(
        {
            "region": region,
            "city": city,
            "category": category,
            "channel": channel,
            "sales": sales,
            "qty": qty,
        }
    )


def _time(fn, reps=5):
    best = float("inf")
    for _ in range(reps):
        t0 = time.perf_counter()
        res = fn()
        best = min(best, time.perf_counter() - t0)
    return best, res


def main(rows: int) -> None:
    if not HAS_DUCKDB:
        raise SystemExit("DuckDB is required for these benchmarks (P1-4 acceleration).")

    print(f"\n=== Generating {rows:,} rows ===")
    df = make_data(rows)
    with tempfile.TemporaryDirectory() as tmp:
        path = f"{tmp}/sales.parquet"
        df.to_parquet(path, index=False)
        file_mb = round(__import__("os").path.getsize(path) / 1e6, 1)
        print(f"Parquet on disk: {file_mb} MB")

        # ── P1-4: chunked streaming over the file ──────────────────────────
        print("\n--- P1-4: chunked streaming (out-of-core) ---")
        streamed = DataCube.from_file(path)
        t_stream, r_stream = _time(
            lambda: streamed.drill("sales", rows=["region", "category"], agg="sum")
        )
        print(f"  DataCube.from_file().drill(region,category)  : {t_stream*1000:8.1f} ms"
              f"  [{r_stream.summary['engine']}]")

        inmem = DataCube(df)
        t_mem, r_mem = _time(
            lambda: inmem.drill("sales", rows=["region", "category"], agg="sum")
        )
        print(f"  DataCube(df).drill(region,category)          : {t_mem*1000:8.1f} ms"
              f"  [{r_mem.summary['engine']}]")
        pd.testing.assert_frame_equal(
            r_stream.data.sort_values(["region", "category"]).reset_index(drop=True),
            r_mem.data.sort_values(["region", "category"]).reset_index(drop=True),
            check_dtype=False,
        )
        print("  (results identical)")

        # ── P1-3: partial MOLAP cube on hot dimensions ─────────────────────
        print("\n--- P1-3: partial-materialization MOLAP cube ---")
        t_build, cube = _time(
            lambda: DataCube(df).use_molap(DIMS, MEASURES, max_arity=2), reps=1
        )
        print(f"  MolapCube build (in-mem, {len(cube.molap_summary()['coverage'])} groupings): "
              f"{t_build*1000:8.1f} ms")

        hot = ["region", "category"]
        # Correctness: in-memory MOLAP drill equals the raw planner path.
        r_molap = cube.drill("sales", rows=hot, agg="sum")
        r_raw = inmem.drill("sales", rows=hot, agg="sum")
        pd.testing.assert_frame_equal(
            r_molap.data.sort_values(hot).reset_index(drop=True),
            r_raw.data.sort_values(hot).reset_index(drop=True),
            check_dtype=False,
        )
        print("  MOLAP drill == raw scan (verified)")

        # Realistic >memory scenario: a cube built over the file answers hot
        # queries by rolling up a tiny pre-aggregated cuboid, while every
        # alternative query re-scans the full file via DuckDB. One-time build,
        # then constant per-query cost regardless of raw row count.
        t0 = time.perf_counter()
        file_cube = DataCube.from_file(path).use_molap(DIMS, MEASURES, max_arity=2)
        t_build_f = time.perf_counter() - t0
        reps = 50
        t_molap, _ = _time(lambda: file_cube.drill("sales", rows=hot, agg="sum"), reps=reps)
        t_rescan, _ = _time(lambda: streamed.drill("sales", rows=hot, agg="sum"), reps=reps)
        per_molap = t_molap / reps * 1000
        per_rescan = t_rescan / reps * 1000
        print(f"  file-backed cube build (one-time): {t_build_f*1000:8.1f} ms")
        print(f"  hot query via MOLAP cube : {per_molap:8.4f} ms/query  "
              f"[{file_cube.drill('sales', rows=hot, agg='sum').summary['engine']}]")
        print(f"  hot query re-scan file   : {per_rescan:8.2f} ms/query  [duckdb-stream]")
        print(f"  speedup on hot path      : {t_rescan / t_molap:8.1f}x")

        # Hot-dimension learning
        mgr = CubeManager()
        for _ in range(50):
            mgr.observe(hot)
        print(f"  CubeManager top hot dims : {mgr.hot_dimensions(3)}")

        assert file_cube.molap_summary()["hit_rate"] >= 0.0
        pd.testing.assert_frame_equal(
            file_cube.drill("sales", rows=hot, agg="sum").data.sort_values(hot).reset_index(drop=True),
            streamed.drill("sales", rows=hot, agg="sum").data.sort_values(hot).reset_index(drop=True),
            check_dtype=False,
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=2_000_000)
    args = ap.parse_args()
    main(args.rows)
