"""Tests for P1-3: partial-materialization MOLAP cube (hot-dimension pre-aggregation).

Guarantees:
* :class:`MolapCube` reproduces the planner ``drill`` / ``pivot`` output exactly
  for every distributive aggregation (sum/count/avg/min/max), including roll-up
  from a superset materialised grouping.
* :class:`DataCube.use_molap` answers covered queries from the cube (engine
  reported as ``"molap"``) without changing the public result shape.
* A query on a dimension not in the cube raises ``NotMaterialized``.
* :class:`CubeManager` learns hot dimensions / groupings from observed queries.
* A cube built from a ``ChunkedReader`` (out-of-core, P1-4) answers identically.
"""

from __future__ import annotations

import pandas as pd
import pytest

from gleanchwah.engine.olap import (
    CubeManager,
    DataCube,
    MolapCube,
    NotMaterialized,
)
from gleanchwah.engine.substrate.registry import HAS_DUCKDB


@pytest.fixture
def sales_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "region": ["North", "North", "South", "South", "East", "East"],
            "city": ["Beijing", "Shanghai", "Guangzhou", "Shenzhen", "Chengdu", "Chengdu"],
            "category": ["A", "B", "A", "B", "A", "B"],
            "sales": [100, 200, 150, 300, 250, 50],
            "qty": [1, 2, 3, 4, 5, 6],
        }
    )


DIMS = ["region", "city", "category"]
MEASURES = ["sales", "qty"]


# ── MolapCube reproduces planner drill exactly ────────────────────────────────
@pytest.mark.parametrize("agg", ["sum", "count", "avg", "min", "max"])
@pytest.mark.parametrize(
    "dims", [["region"], ["category"], ["region", "category"], ["region", "city", "category"]]
)
def test_molap_query_matches_planner_drill(sales_df, dims, agg):
    cube = MolapCube(sales_df, DIMS, MEASURES)
    long = cube.query(dims, "sales", agg)
    plain = DataCube(sales_df)
    ref = plain.drill("sales", rows=dims, agg=agg).data
    pd.testing.assert_frame_equal(
        long.sort_values(dims).reset_index(drop=True),
        ref.sort_values(dims).reset_index(drop=True),
        check_dtype=False,
        check_exact=False,
    )


# ── Roll-up: a 2-dim query is answered from the full-apex cuboid ──────────────
def test_molap_rollup_from_apex(sales_df):
    # max_arity=1 means only 0/1-dim groupings are materialised, plus the apex.
    cube = MolapCube(sales_df, DIMS, MEASURES, max_arity=1)
    # But the apex (all 3 dims) IS materialised, so a 2-dim query rolls up.
    assert cube.is_covered(["region", "category"])
    long = cube.query(["region", "category"], "sales", "sum")
    plain = DataCube(sales_df)
    ref = plain.drill("sales", rows=["region", "category"], agg="sum").data
    pd.testing.assert_frame_equal(
        long.sort_values(["region", "category"]).reset_index(drop=True),
        ref.sort_values(["region", "category"]).reset_index(drop=True),
        check_dtype=False,
    )


def test_molap_uncovered_raises(sales_df):
    cube = MolapCube(sales_df, DIMS, MEASURES, max_arity=1)
    with pytest.raises(NotMaterialized):
        cube.query(["nonexistent_dim"], "sales", "sum")


def test_molap_non_distributive_raises(sales_df):
    cube = MolapCube(sales_df, DIMS, MEASURES)
    with pytest.raises(NotMaterialized):
        cube.query(["region"], "sales", "median")


# ── DataCube.use_molap answers from the cube ──────────────────────────────────
@pytest.mark.parametrize("agg", ["sum", "avg", "min", "max"])
def test_datacube_use_molap_drill(sales_df, agg):
    molap = DataCube(sales_df).use_molap(DIMS, MEASURES)
    assert molap.molap_summary()["enabled"] is True
    res = molap.drill("sales", rows=["region", "category"], agg=agg)
    assert res.summary["engine"] == "molap"
    plain = DataCube(sales_df).drill("sales", rows=["region", "category"], agg=agg)
    pd.testing.assert_frame_equal(
        res.data.sort_values(["region", "category"]).reset_index(drop=True),
        plain.data.sort_values(["region", "category"]).reset_index(drop=True),
        check_dtype=False,
        check_exact=False,
    )


def test_datacube_use_molap_pivot(sales_df):
    molap = DataCube(sales_df).use_molap(DIMS, MEASURES)
    res = molap.pivot("sales", rows=["region"], columns="category", agg="sum")
    assert res.summary["engine"] == "molap"
    plain = DataCube(sales_df).pivot("sales", rows=["region"], columns="category", agg="sum")
    pd.testing.assert_frame_equal(
        res.data.sort_values("region").reset_index(drop=True),
        plain.data.sort_values("region").reset_index(drop=True),
        check_dtype=False,
        check_like=True,
    )


def test_datacube_use_molap_falls_through_when_uncovered(sales_df):
    # Cube only knows region/city/category. A query on a fresh dim should fall
    # back to the planner transparently.
    DataCube(sales_df).use_molap(DIMS, MEASURES)
    # 'sales' itself is a measure, not a dim — drill on it as a single "dim" is
    # invalid; instead verify fallback by querying a dim NOT in the cube.
    sales_df2 = sales_df.assign(
        channel=["online", "online", "retail", "retail", "online", "retail"]
    )
    molap2 = DataCube(sales_df2).use_molap(DIMS, MEASURES)  # cube lacks 'channel'
    res = molap2.drill("sales", rows=["channel"], agg="sum")
    assert res.summary["engine"] != "molap"
    plain = DataCube(sales_df2).drill("sales", rows=["channel"], agg="sum")
    pd.testing.assert_frame_equal(
        res.data.sort_values("channel").reset_index(drop=True),
        plain.data.sort_values("channel").reset_index(drop=True),
        check_dtype=False,
    )


# ── CubeManager learns hot dimensions / groupings ─────────────────────────────
def test_cube_manager_hot_and_recommend():
    mgr = CubeManager()
    mgr.observe(["region"])
    mgr.observe(["region", "category"])
    mgr.observe(["region", "category"])  # seen twice → hottest
    mgr.observe(["city"])
    assert mgr.hot_dimensions(1) == ["region"]
    rec = mgr.recommend_groups(["region", "city", "category"], max_arity=2, top_k=5)
    assert frozenset(["region", "category"]) in rec
    # observed single 'region' must also be recommended
    assert frozenset(["region"]) in rec


# ── MolapCube built from a ChunkedReader (P1-4 synergy) ───────────────────────
@pytest.mark.skipif(not HAS_DUCKDB, reason="duckdb not installed")
def test_molap_from_chunked_reader(sales_df, tmp_path):
    path = tmp_path / "sales.parquet"
    sales_df.to_parquet(path, index=False)
    from gleanchwah.engine.substrate import ChunkedReader

    reader = ChunkedReader(str(path))
    cube = MolapCube(reader, DIMS, MEASURES)
    long = cube.query(["region", "category"], "sales", "sum")
    plain = DataCube(sales_df).drill("sales", rows=["region", "category"], agg="sum").data
    pd.testing.assert_frame_equal(
        long.sort_values(["region", "category"]).reset_index(drop=True),
        plain.sort_values(["region", "category"]).reset_index(drop=True),
        check_dtype=False,
    )
