"""Arrow / Parquet I/O helpers.

Parquet is the on-disk columnar format the engine reads for large datasets
(100M+ rows) so DuckDB can aggregate them without loading into Python memory.
Uses pyarrow when available; pandas' own parquet writer otherwise.
"""

from __future__ import annotations

import os

import pandas as pd


def write_parquet(df: pd.DataFrame, path: str) -> str:
    """Write ``df`` to ``path`` as Parquet; returns the path."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def read_parquet(path: str, backend: str | None = None) -> object:
    """Read a Parquet file into a :class:`Frame` (backend auto-selected)."""
    from .registry import make_frame

    df = pd.read_parquet(path)
    return make_frame(df, backend=backend, nrows=len(df))
