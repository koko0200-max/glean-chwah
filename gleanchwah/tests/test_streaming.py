"""Tests for P1-4: chunked streaming read of >memory files (DuckDB-accelerated).

Guarantees:
* :class:`ChunkedReader` yields every row exactly once, in chunks, for both
  Parquet and CSV.
* ``aggregate`` over a file (out-of-core, DuckDB-accelerated) reproduces an
  in-memory ``groupby`` aggregation exactly.
* ``row_count`` / ``columns`` are correct without loading data.
* ``DataCube.from_file`` answers ``drill`` / ``pivot`` identically to an
  in-memory ``DataCube`` built from the same data.
* The pure-python fallback (``backend="pandas"``) produces the same aggregates.
"""

from __future__ import annotations

import pandas as pd
import pytest

from gleanchwah.engine.olap import DataCube
from gleanchwah.engine.substrate import ChunkedReader
from gleanchwah.engine.substrate.registry import HAS_DUCKDB

HAS_DUCKDB_MARK = pytest.mark.skipif(not HAS_DUCKDB, reason="duckdb not installed")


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


def _roundtrip(reader, df, tmp_path, ext, backend):
    path = tmp_path / f"sales.{ext}"
    if ext == "parquet":
        df.to_parquet(path, index=False)
    else:
        df.to_csv(path, index=False)
    r = ChunkedReader(str(path), chunk_size=2, backend=backend)

    # 1. every row is yielded exactly once
    total = sum(len(c) for c in r.iter_chunks())
    assert total == len(df)

    # 2. schema / count metadata
    assert r.row_count() == len(df)
    assert set(r.columns()) >= {"region", "category", "sales"}

    # 3. aggregate == in-memory groupby
    agg = r.aggregate(["region"], "sales", "sum")
    ref = df.groupby("region", as_index=False)["sales"].sum()
    pd.testing.assert_frame_equal(
        agg.sort_values("region").reset_index(drop=True),
        ref.sort_values("region").reset_index(drop=True),
        check_dtype=False,
    )
    return r


@HAS_DUCKDB_MARK
def test_chunked_parquet_duckdb(sales_df, tmp_path):
    _roundtrip(None, sales_df, tmp_path, "parquet", "duckdb")


@HAS_DUCKDB_MARK
def test_chunked_csv_duckdb(sales_df, tmp_path):
    _roundtrip(None, sales_df, tmp_path, "csv", "duckdb")


def test_chunked_parquet_pandas_fallback(sales_df, tmp_path):
    _roundtrip(None, sales_df, tmp_path, "parquet", "pandas")


def test_chunked_csv_pandas_fallback(sales_df, tmp_path):
    _roundtrip(None, sales_df, tmp_path, "csv", "pandas")


@HAS_DUCKDB_MARK
def test_chunked_pivot_matches(sales_df, tmp_path):
    path = tmp_path / "sales.parquet"
    sales_df.to_parquet(path, index=False)
    r = ChunkedReader(str(path))
    pt = r.pivot(["region"], "category", "sales", "sum")
    ref = (
        sales_df.pivot_table(index="region", columns="category", values="sales", aggfunc="sum")
        .fillna(0)
        .reset_index()
    )
    ref.columns = [str(c) for c in ref.columns]
    pd.testing.assert_frame_equal(
        pt.sort_values("region").reset_index(drop=True),
        ref.sort_values("region").reset_index(drop=True),
        check_dtype=False,
        check_like=True,
    )


@HAS_DUCKDB_MARK
def test_datacube_from_file_drill(sales_df, tmp_path):
    path = tmp_path / "sales.parquet"
    sales_df.to_parquet(path, index=False)
    streamed = DataCube.from_file(str(path))
    res = streamed.drill("sales", rows=["region", "category"], agg="sum")
    assert res.summary["engine"] == "duckdb-stream"
    plain = DataCube(sales_df).drill("sales", rows=["region", "category"], agg="sum")
    pd.testing.assert_frame_equal(
        res.data.sort_values(["region", "category"]).reset_index(drop=True),
        plain.data.sort_values(["region", "category"]).reset_index(drop=True),
        check_dtype=False,
    )


@HAS_DUCKDB_MARK
def test_datacube_from_file_pivot(sales_df, tmp_path):
    path = tmp_path / "sales.parquet"
    sales_df.to_parquet(path, index=False)
    streamed = DataCube.from_file(str(path))
    res = streamed.pivot("sales", rows=["region"], columns="category", agg="sum")
    assert res.summary["engine"] == "duckdb-stream"
    plain = DataCube(sales_df).pivot("sales", rows=["region"], columns="category", agg="sum")
    pd.testing.assert_frame_equal(
        res.data.sort_values("region").reset_index(drop=True),
        plain.data.sort_values("region").reset_index(drop=True),
        check_dtype=False,
        check_like=True,
    )


@HAS_DUCKDB_MARK
def test_datacube_from_file_with_molap(sales_df, tmp_path):
    path = tmp_path / "sales.parquet"
    sales_df.to_parquet(path, index=False)
    cube = DataCube.from_file(str(path)).use_molap(["region", "city", "category"], ["sales", "qty"])
    res = cube.drill("sales", rows=["region", "category"], agg="avg")
    assert res.summary["engine"] == "molap"
    plain = DataCube(sales_df).drill("sales", rows=["region", "category"], agg="avg")
    pd.testing.assert_frame_equal(
        res.data.sort_values(["region", "category"]).reset_index(drop=True),
        plain.data.sort_values(["region", "category"]).reset_index(drop=True),
        check_dtype=False,
        check_exact=False,
    )
