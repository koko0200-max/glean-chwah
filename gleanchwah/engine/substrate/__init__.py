"""Substrate — backend-agnostic execution substrate for the analytics engine.

Public surface: build a :class:`~gleanchwah.engine.substrate.Frame` via
:func:`make_frame` (auto-selects DuckDB for large data, pandas otherwise) and
run plans against it. DuckDB is an optional dependency; its import is deferred
so a minimal install (pandas only) always works.
"""

from __future__ import annotations

from .aggregator import AggRegistry, AggSpec, UnknownAggError, default_registry
from .arrow_io import read_parquet, write_parquet
from .base import Backend, Frame, Predicate, SubstrateError, UnsupportedBackendError
from .pandas_frame import PandasBackend, PandasFrame
from .registry import (
    available_backends,
    default_backend,
    get_backend,
    make_frame,
)
from .streaming import ChunkedReader

try:  # duckdb is optional
    from .duckdb_frame import DuckDBBackend, DuckDBFrame
except Exception as _exc:  # pragma: no cover - only without duckdb
    DuckDBFrame = None  # type: ignore[assignment]
    DuckDBBackend = None  # type: ignore[assignment]

__all__ = [
    "Frame",
    "Backend",
    "Predicate",
    "SubstrateError",
    "UnsupportedBackendError",
    "PandasFrame",
    "PandasBackend",
    "DuckDBFrame",
    "DuckDBBackend",
    "available_backends",
    "get_backend",
    "default_backend",
    "make_frame",
    "read_parquet",
    "write_parquet",
    "ChunkedReader",
    "AggRegistry",
    "AggSpec",
    "UnknownAggError",
    "default_registry",
]
