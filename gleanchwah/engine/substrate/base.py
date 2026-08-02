"""Substrate — backend-agnostic execution substrate for the analytics engine.

Defines the two contracts the rest of the engine programs against:

* :class:`Frame` — a columnar frame on top of *some* backend (pandas / DuckDB /
  Arrow). The engine only ever talks to a ``Frame``; it never imports
  ``duckdb`` or ``pyarrow`` directly, so missing optional deps degrade to the
  pure-pandas backend without touching caller code.
* :class:`Backend` — a factory that materialises a :class:`Frame` from a
  pandas DataFrame, a Parquet file, or a SQL relation.

The OLAP planner (``gleanchwah.engine.planner``) compiles a declarative plan
against a ``Frame``; swapping the backend is a one-line registry change.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

__all__ = [
    "SubstrateError",
    "UnsupportedBackendError",
    "Predicate",
    "Frame",
    "Backend",
]


class SubstrateError(Exception):
    """Base class for substrate failures."""


class UnsupportedBackendError(SubstrateError):
    """Raised when a requested backend is unavailable (e.g. duckdb not installed)."""


@dataclass
class Predicate:
    """A single column predicate.

    ``op`` is one of: ``"=="``, ``"!="``, ``"in"``, ``">"``, ``"<"``, ``">="``,
    ``"<="``.  Mirrors the filter semantics of the legacy ``DataCube``
    (value → equality, list → membership).
    """

    column: str
    op: str
    value: Any

    def to_sql(self) -> tuple[str, list[Any]]:
        """Render as a SQL boolean expression piece + params (for DuckDB)."""
        c = f'"{self.column}"'
        if self.op == "in":
            ph = ", ".join(["?"] * len(self.value))
            return f"{c} IN ({ph})", list(self.value)
        if self.op == "==":
            return f"{c} = ?", [self.value]
        if self.op == "!=":
            return f"{c} <> ?", [self.value]
        # >, <, >=, <=
        sym = {"<=": "<=", ">=": ">=", "<": "<", ">": ">"}[self.op]
        return f"{c} {sym} ?", [self.value]


class Frame(ABC):
    """A columnar frame over a specific backend.

    Implementations must be *immutable*: filtering returns a new Frame rather
    than mutating in place. This lets the planner freely reorder operations and
    lets the result cache key on the frame identity.
    """

    #: Stable identity for this (immutable) frame — used as cache key salt.
    id: str = field(default="", init=False)  # type: ignore[assignment]

    @property
    @abstractmethod
    def nrows(self) -> int:
        """Number of rows in the frame."""

    @property
    @abstractmethod
    def columns(self) -> list[str]:
        """Column names."""

    @abstractmethod
    def filter(self, predicates: list[Predicate]) -> Frame:
        """Return a new Frame with the predicates applied (AND-ed)."""

    @abstractmethod
    def group_aggregate(
        self, group_cols: list[str], measure: str, agg: str, sort: bool = True
    ) -> pd.DataFrame:
        """Group ``group_cols`` and aggregate ``measure`` with ``agg``.

        Returns a pandas DataFrame with columns = ``group_cols + [measure]``,
        matching the legacy ``df.groupby(...).agg(...)`` contract exactly.
        If ``group_cols`` is empty, returns a single-row DataFrame ``{measure: [v]}``.
        """

    @abstractmethod
    def pivot(
        self,
        rows: list[str],
        columns: str,
        measure: str,
        agg: str,
        fill_value: float = 0.0,
    ) -> pd.DataFrame:
        """Crosstab of ``rows`` (index) × ``columns`` (column) filled by ``measure``."""

    @abstractmethod
    def to_pandas(self) -> pd.DataFrame:
        """Materialise the whole frame as a pandas DataFrame."""

    def batches(self, size: int = 100_000) -> Iterator[pd.DataFrame]:
        """Yield the frame in row-batches (Arrow RecordBatches when pyarrow is
        present, pandas chunks otherwise).

        Used by the high-throughput exporters so callers never hold the full
        result in memory at once.
        """
        df = self.to_pandas()
        for start in range(0, len(df), size):
            yield df.iloc[start : start + size]


class Backend(ABC):
    """Factory that builds :class:`Frame` objects for a specific engine."""

    #: Canonical backend name, e.g. ``"pandas"`` / ``"duckdb"``.
    name: str = "abstract"

    @abstractmethod
    def from_pandas(self, df: pd.DataFrame) -> Frame:
        """Wrap an in-memory DataFrame."""

    @abstractmethod
    def from_parquet(self, path: str) -> Frame:
        """Read a Parquet file into a Frame."""

    @abstractmethod
    def from_sql(self, query: str, conn: Any) -> Frame:
        """Run a SQL query against ``conn`` and wrap the result."""
