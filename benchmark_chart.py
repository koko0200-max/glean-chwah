"""Benchmark — compatible with both pre/post optimization versions."""
from __future__ import annotations

import gc
import statistics
import sys
import time

from gleanchwah.engine.chart import ChartSpec, compile_chart
from gleanchwah.engine.chart.layout_engine import AutoLayoutEngine
from gleanchwah.engine.chart.semantic_types import SemanticTypeRegistry

SMALL = [{"city": f"C{i}", "sales": i * 100, "date": f"2025-{i % 12 + 1:02d}-01"} for i in range(6)]
MEDIUM = [{"product": f"P{i}", "revenue": i * 100 + 50, "region": f"R{i % 5}"} for i in range(50)]
LARGE = [{"cat": f"K{i}", "amount": i * 10.5, "region": f"R{i % 5}"} for i in range(500)]


def time_fn(fn, n=50, warmup=5):
    for _ in range(warmup):
        fn()
    times = []
    for _ in range(n):
        gc.collect()
        t0 = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.median(times)


# ── 1. Semantic type inference ──────────────────────────────────────────────
def infer_single_500():
    for _ in range(100):
        SemanticTypeRegistry.infer_from_field_name("order_date")
        SemanticTypeRegistry.infer_from_field_name("unit_price")
        SemanticTypeRegistry.infer_from_field_name("customer_name")
        SemanticTypeRegistry.infer_from_field_name("销售额")
        SemanticTypeRegistry.infer_from_field_name("缺货率")


def infer_large():
    SemanticTypeRegistry.infer_for_data(LARGE)


t1a = time_fn(infer_single_500, n=50)
t1b = time_fn(infer_large, n=20)
print(f"[1] Semantic Inference:  single x500={t1a:.3f}ms  large(500r)={t1b:.3f}ms")

# ── 2. Layout engine ────────────────────────────────────────────────────────
engine = AutoLayoutEngine()


def layout_small():
    engine.compute(
        data=SMALL,
        x_field="city",
        y_field="sales",
        color_field="",
        chart_type="bar",
        semantic_types={},
    )


def layout_large():
    engine.compute(
        data=LARGE,
        x_field="cat",
        y_field="amount",
        color_field="region",
        chart_type="bar",
        semantic_types={},
    )


t2a = time_fn(layout_small, n=100)
t2b = time_fn(layout_large, n=50)
print(f"[2] Layout Engine:       small={t2a:.3f}ms  large(500r)={t2b:.3f}ms")

# ── 3. End-to-end compile (matplotlib) ─────────────────────────────────────
def compile_bar():
    compile_chart(
        ChartSpec(
            data=SMALL,
            chart_type="bar",
            x_field="city",
            y_field="sales",
            backend="matplotlib",
        )
    )


def compile_line():
    compile_chart(
        ChartSpec(
            data=MEDIUM,
            chart_type="line",
            x_field="product",
            y_field="revenue",
            backend="matplotlib",
        )
    )


t3a = time_fn(compile_bar, n=20, warmup=3)
t3b = time_fn(compile_line, n=20, warmup=3)
print(f"[3] Compile (mpl):       bar(6r)={t3a:.1f}ms  line(50r)={t3b:.1f}ms")

# ── 4. Repeated compile (same spec, cache warm) ────────────────────────────
spec = ChartSpec(
    data=SMALL,
    chart_type="bar",
    x_field="city",
    y_field="sales",
    backend="matplotlib",
)


def compile_same():
    compile_chart(spec)


t4 = time_fn(compile_same, n=20, warmup=5)
print(f"[4] Repeat compile:      same spec x20 median={t4:.1f}ms")

# ── 5. Matplotlib import cost ───────────────────────────────────────────────
def fresh_import():
    mods = [k for k in sys.modules if k.startswith("matplotlib")]
    for m in mods:
        del sys.modules[m]
    import matplotlib

    matplotlib.use("Agg")


t5 = time_fn(fresh_import, n=3, warmup=0)
print(f"[5] Fresh mpl import:    {t5:.1f}ms  (cached: ~0ms)")

# ── 6. Compile metadata ────────────────────────────────────────────────────
spec2 = ChartSpec(
    data=MEDIUM,
    chart_type="bar",
    x_field="product",
    y_field="revenue",
    backend="matplotlib",
)
result = compile_chart(spec2)
ct = result.metadata.get("compile_time_ms", "N/A")
bu = result.metadata.get("backend_used", "N/A")
print(f"[6] Metadata:            compile_time_ms={ct}  backend_used={bu}")
