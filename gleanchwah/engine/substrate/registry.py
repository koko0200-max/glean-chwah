"""Backend registry — detect what is installed and pick a backend.

The engine always has the pandas backend (pandas is a hard dependency). When
``duckdb`` is installed it becomes available and is auto-selected for large
in-memory frames / Parquet sources. Missing optional deps degrade gracefully:
calling :func:`get_backend` for an unavailable backend raises
:class:`UnsupportedBackendError`, and :func:`make_frame` falls back to pandas.
"""

from __future__ import annotations

import os

from .base import Backend, Frame, UnsupportedBackendError
from .pandas_frame import PandasBackend

_DUCKDB_THRESHOLD_ENV = "GCA_DUCKDB_THRESHOLD"
_BACKEND_ENV = "GCA_ENGINE_BACKEND"


def _duckdb_available() -> bool:
    try:
        import duckdb  # noqa: F401

        return True
    except Exception as _exc:  # pragma: no cover - only on installs without duckdb
        return False


# Module-level flag, cheap to check anywhere (e.g. in the streaming reader).
HAS_DUCKDB = _duckdb_available()


def available_backends() -> list[str]:
    backs = ["pandas"]
    if _duckdb_available():
        backs.append("duckdb")
    return backs


def get_backend(name: str) -> Backend:
    if name == "pandas":
        return PandasBackend()
    if name == "duckdb":
        if not _duckdb_available():
            raise UnsupportedBackendError("duckdb backend requested but duckdb is not installed.")
        from .duckdb_frame import DuckDBBackend

        return DuckDBBackend()
    raise UnsupportedBackendError(f"unknown backend: {name!r}")


def default_backend(nrows: int | None = None, source: str = "pandas") -> str:
    """Pick the backend to use.

    Priority: explicit ``GCA_ENGINE_BACKEND`` env > auto > pandas.

    Auto rule: DuckDB only wins for *streaming* sources (Parquet files, SQL
    tables) where it aggregates without pulling data into Python. For an
    in-memory pandas DataFrame, pandas is faster until very large sizes because
    DuckDB would pay a fixed register/serialize/plan overhead first, so we keep
    those on pandas unless the caller opts in explicitly.
    """
    env = os.environ.get(_BACKEND_ENV)
    if env:
        return env
    if _duckdb_available() and source in ("parquet", "sql"):
        threshold = int(os.environ.get(_DUCKDB_THRESHOLD_ENV, "500000"))
        if nrows is None or nrows >= threshold:
            return "duckdb"
    return "pandas"


def make_frame(
    df, backend: str | None = None, nrows: int | None = None, source: str = "pandas"
) -> Frame:
    """Wrap ``df`` in a :class:`Frame` of the chosen (or default) backend."""
    name = backend or default_backend(nrows=nrows, source=source)
    return get_backend(name).from_pandas(df)
