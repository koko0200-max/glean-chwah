"""Tests for the P0 analytics substrate + OLAP planner.

Guarantees:
* Each backend reproduces the legacy ``DataCube`` aggregation *exactly*.
* The optimizer rules are semantics-preserving.
* The two-level cache returns hits on repeated queries.
* ``DataCube.drill`` / ``pivot`` (planner path) match ``_drill_legacy`` /
  ``_pivot_legacy`` output for every supported shape.
"""

from __future__ import annotations

import time

import pandas as pd
import pytest

from gleanchwah.engine.olap import DataCube
from gleanchwah.engine.planner import (
    PlanCache,
    ResultCache,
    build_drill,
    build_pivot,
    drill,
    execute,
    filter_pushdown,
    merge_filters,
    optimize,
    pivot,
)
from gleanchwah.engine.planner.logical import Step
from gleanchwah.engine.substrate import (
    PandasFrame,
    available_backends,
    default_registry,
    get_backend,
)
from gleanchwah.engine.substrate.base import Predicate

HAS_DUCKDB = "duckdb" in available_backends()


@pytest.fixture
def sales_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "region": ["North", "North", "South", "South", "East"],
            "city": ["Beijing", "Shanghai", "Guangzhou", "Shenzhen", "Chengdu"],
            "category": ["A", "B", "A", "B", "A"],
            "sales": [100, 200, 150, 300, 250],
            "qty": [1, 2, 3, 4, 5],
        }
    )


# ── Frame backends reproduce legacy aggregation exactly ──────────────────────
def test_pandas_frame_group_aggregate_matches(sales_df):
    frame = PandasFrame(sales_df)
    res = frame.group_aggregate(["region"], "sales", "sum", sort=True)
    expected = sales_df.groupby("region", as_index=False)["sales"].sum()
    pd.testing.assert_frame_equal(res, expected)


def test_pandas_frame_filter_and_group(sales_df):
    frame = PandasFrame(sales_df).filter([Predicate("region", "==", "North")])
    res = frame.group_aggregate(["city"], "sales", "sum", sort=True)
    assert list(res["sales"]) == [100, 200]


@pytest.mark.skipif(not HAS_DUCKDB, reason="duckdb not installed")
def test_duckdb_frame_group_aggregate_matches(sales_df):
    duck = get_backend("duckdb")
    frame = duck.from_pandas(sales_df)
    res = frame.group_aggregate(["region"], "sales", "sum", sort=True)
    expected = sales_df.groupby("region", as_index=False)["sales"].sum()
    pd.testing.assert_frame_equal(
        res.sort_values("region").reset_index(drop=True),
        expected.sort_values("region").reset_index(drop=True),
    )


@pytest.mark.skipif(not HAS_DUCKDB, reason="duckdb not installed")
def test_duckdb_frame_pivot_matches(sales_df):
    duck = get_backend("duckdb")
    frame = duck.from_pandas(sales_df)
    res = frame.pivot(["region"], "category", "sales", "sum")
    # DuckDB PIVOT column order may differ; compare values by region.
    assert set(res.columns) >= {"region", "A", "B"}
    assert int(res[res["region"] == "North"]["A"].iloc[0]) == 100


# ── Optimizer rules are semantics-preserving ─────────────────────────────────
def test_merge_filters_collapses():
    steps = [
        Step("filter", predicates=[Predicate("a", "==", 1)]),
        Step("filter", predicates=[Predicate("b", "==", 2)]),
        Step("group_agg", group_cols=["a"], measure="m", agg="sum"),
    ]
    out = merge_filters(steps)
    assert len(out) == 2
    assert len(out[0].predicates) == 2


def test_filter_pushdown_hoists_before_aggregate():
    steps = [
        Step("group_agg", group_cols=["a"], measure="m", agg="sum"),
        Step("filter", predicates=[Predicate("a", "==", 1)]),
    ]
    out = filter_pushdown(steps)
    assert out[0].kind == "filter"
    assert out[1].kind == "group_agg"


def test_optimize_is_deterministic():
    steps = [
        Step("filter", predicates=[Predicate("b", "==", 2)]),
        Step("group_agg", group_cols=["a"], measure="m", agg="sum"),
        Step("filter", predicates=[Predicate("a", "==", 1)]),
    ]
    a = optimize(steps)
    b = optimize(steps)
    assert [repr(s) for s in a] == [repr(s) for s in b]


# ── Two-level cache returns hits ─────────────────────────────────────────────
def test_result_cache_hit(sales_df):
    frame = PandasFrame(sales_df)
    rc = ResultCache()
    plan = build_drill("sales", ["region"], None, None, "sum")
    r1 = execute(plan, frame, ResultCache(), rc)
    r2 = execute(plan, frame, ResultCache(), rc)
    pd.testing.assert_frame_equal(r1, r2)
    stats = rc.stats()
    assert stats["hits"] >= 1 and stats["miss"] == 1


def test_plan_cache_optimizes_once(sales_df):
    frame = PandasFrame(sales_df)
    pc = PlanCache()
    plan = build_drill("sales", ["region"], None, None, "sum")
    execute(plan, frame, pc, None)
    assert pc.stats()["size"] == 1


# ── P1: PlanCache eviction is LFU (not LRU) ──────────────────────────────────
def test_plan_cache_lfu_evicts_least_frequent():
    pc = PlanCache(maxsize=2)
    pc.put("a", 1)
    pc.put("b", 2)
    # Touch "a" far more often than "b" so it must survive eviction.
    for _ in range(5):
        assert pc.get("a") == 1
    pc.put("c", 3)  # should evict "b" (freq 1), keep "a" (freq 6)
    assert pc.get("a") == 1
    assert pc.get("b") is None
    assert pc.get("c") == 3


# ── P1: ResultCache honours TTL ──────────────────────────────────────────────
def test_result_cache_ttl_expiry(sales_df):
    rc = ResultCache(ttl=0.05)
    frame = PandasFrame(sales_df)
    plan = build_drill("sales", ["region"], None, None, "sum")
    r1 = execute(plan, frame, ResultCache(), rc)
    r2 = execute(plan, frame, ResultCache(), rc)
    pd.testing.assert_frame_equal(r1, r2)
    assert rc.stats()["hits"] >= 1
    time.sleep(0.12)  # let the entry expire
    r3 = execute(plan, frame, ResultCache(), rc)
    pd.testing.assert_frame_equal(r1, r3)
    assert rc.stats()["miss"] >= 2  # original miss + expiry miss


# ── P1: Universal aggregator (register arbitrary agg) ─────────────────────────
@pytest.mark.parametrize("frame_factory", ["pandas", "duckdb"])
def test_agg_registry_custom_range(sales_df, frame_factory):
    default_registry().register(
        "range",
        pandas_agg=lambda s: s.max() - s.min(),
        sql=lambda c: f'MAX("{c}") - MIN("{c}")',
    )
    if frame_factory == "pandas":
        frame = PandasFrame(sales_df)
    else:
        duck = get_backend("duckdb")
        if duck is None:
            pytest.skip("duckdb not installed")
        frame = duck.from_pandas(sales_df)
    plan = build_drill("sales", ["region"], None, None, "range")
    res = execute(plan, frame)
    got = res.set_index("region")["sales"].to_dict()
    # North: 200-100=100, South: 300-150=150, East: 250-250=0
    assert got["North"] == pytest.approx(100)
    assert got["South"] == pytest.approx(150)
    assert got["East"] == pytest.approx(0)


# ── P1: Pivot / Drill DSL ─────────────────────────────────────────────────────
def _norm_pivot(df: pd.DataFrame) -> pd.DataFrame:
    return df.sort_values("region").reset_index(drop=True).sort_index(axis=1)


def test_pivot_dsl_matches_plan(sales_df):
    frame = PandasFrame(sales_df)
    dsl = pivot("sales").by("region").across("category").agg("sum").on(frame)
    plan = execute(build_pivot("sales", ["region"], "category", None, "sum"), frame)
    pd.testing.assert_frame_equal(_norm_pivot(dsl), _norm_pivot(plan))


def test_drill_dsl_top(sales_df):
    frame = PandasFrame(sales_df)
    res = drill("sales").by("city").agg("sum").top(3).on(frame)
    assert len(res) == 3
    vals = list(res["sales"])
    assert vals == sorted(vals, reverse=True)  # descending


def test_pivot_dsl_uses_registered_agg(sales_df):
    # a distinctive registered agg so we can prove the pivot actually used it
    default_registry().register(
        "plus10",
        pandas_agg=lambda s: s.sum() + 10,
        sql=lambda c: f'SUM("{c}") + 10',
    )
    frame = PandasFrame(sales_df)
    res = pivot("sales").by("region").across("category").agg("plus10").on(frame)
    # North/A single cell = 100 + 10
    val = res.loc[res["region"] == "North", "A"].iloc[0]
    assert val == pytest.approx(110)


# ── DataCube public API unchanged (planner == legacy) ────────────────────────
def test_datacube_drill_matches_legacy(sales_df):
    cube = DataCube(sales_df)
    planner = cube.drill("sales", rows=["city"], agg="sum")
    legacy = cube._drill_legacy("sales", ["city"], None, None, "sum")
    pd.testing.assert_frame_equal(
        planner.data.sort_values("city").reset_index(drop=True),
        legacy.data.sort_values("city").reset_index(drop=True),
    )


def test_datacube_drill_filters_and_cols(sales_df):
    cube = DataCube(sales_df)
    planner = cube.drill(
        "sales",
        rows=["region"],
        cols=["category"],
        filters={"region": "North"},
        agg="sum",
    )
    legacy = cube._drill_legacy("sales", ["region"], ["category"], {"region": "North"}, "sum")
    # Single matching row: North/A=100
    assert planner.data["sales"].iloc[0] == 100
    pd.testing.assert_frame_equal(planner.data, legacy.data)


def test_datacube_pivot_matches_legacy(sales_df):
    cube = DataCube(sales_df)
    planner = cube.pivot("sales", rows=["region"], columns="category", agg="sum")
    legacy = cube._pivot_legacy("sales", ["region"], "category", None, "sum")
    # Same set of (region, category) cells.
    p = planner.data.set_index("region").sort_index()
    leg = legacy.data.set_index("region").sort_index()
    assert set(p.columns) == set(leg.columns)
    pd.testing.assert_frame_equal(p, leg)


def test_datacube_rank_matches_legacy(sales_df):
    cube = DataCube(sales_df)
    planner = cube.rank("sales", "city", top_n=3, ascending=False, agg="sum")
    legacy = cube._drill_legacy("sales", ["city"], None, None, "sum")
    legacy_ranked = legacy.data.sort_values("sales", ascending=False).head(3)
    legacy_ranked["rank"] = range(1, len(legacy_ranked) + 1)
    pd.testing.assert_frame_equal(
        planner.data.reset_index(drop=True),
        legacy_ranked.reset_index(drop=True),
    )


@pytest.mark.skipif(not HAS_DUCKDB, reason="duckdb not installed")
def test_datacube_duckdb_backend_smoke(sales_df):
    cube = DataCube(sales_df, backend="duckdb")
    res = cube.drill("sales", rows=["region"], agg="sum")
    assert res.summary.get("engine") == "duckdb"
    assert int(res.data["sales"].sum()) == int(sales_df["sales"].sum())
