"""Partial-materialization MOLAP cube with hot-dimension pre-aggregation (P1-3).

A full data cube over ``d`` dimensions has ``2**d`` grouping sets — exponential
and rarely worth fully materialising. This module implements *partial*
materialization: only a chosen subset of groupings is pre-aggregated (the
"cuboids"). Queries whose grouping is a subset of a materialised grouping are
answered by *rolling up* the cuboid (re-aggregating the stored sum/count/min/max
components), avoiding a scan of the raw data entirely.

Design notes
------------
* Each cuboid stores, per group, the distributive components ``sum`` / ``count``
  / ``min`` / ``max`` of every measure. Any distributive query aggregation
  (``sum``, ``count``, ``avg`` (=sum/count), ``min``, ``max``) can then be
  derived by rolling the cuboid up to the query's grouping — so a query on a
  *subset* of a materialised grouping is still answered from the cube.
* "Hot dimensions" drive *which* groupings to materialise. A :class:`CubeManager`
  records observed query groupings, ranks dimensions by access frequency, and can
  recommend the groupings worth materialising for the next rebuild.
* The cube can be built from an in-memory ``DataFrame``/``Frame`` *or* from a
  :class:`~gleanchwah.engine.substrate.streaming.ChunkedReader`, in which case
  every cuboid is aggregated out-of-core via DuckDB (synergy with P1-4).
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import pandas as pd

from ..substrate.base import Frame, SubstrateError
from ..substrate.streaming import ChunkedReader

_DISTRIBUTIVE_AGGS = {"sum", "count", "avg", "mean", "min", "max"}


class NotMaterialized(Exception):
    """Raised when a query's grouping is not covered by any materialised cuboid."""


def _all_groupings(dimensions: list[str], max_arity: int) -> set[frozenset]:
    """Every subset of ``dimensions`` with arity <= ``max_arity`` (incl. empty)."""
    dims = list(dimensions)
    out: set[frozenset] = set()
    for r in range(0, min(max_arity, len(dims)) + 1):
        for combo in itertools.combinations(dims, r):
            out.add(frozenset(combo))
    return out


@dataclass
class CubeStats:
    """Hit/miss accounting for a :class:`MolapCube`."""

    hits: int = 0
    misses: int = 0
    materialized: int = 0

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total else 0.0


class MolapCube:
    """A partially-materialised MOLAP cube over hot dimension combinations.

    Args:
        source: A ``pd.DataFrame``, a substrate :class:`Frame`, or a
            :class:`ChunkedReader` (built out-of-core).
        dimensions: Dimension columns the cube is sliced along.
        measures: Measure columns to pre-aggregate.
        aggs: Optional per-measure aggregation hints (unused for storage; the
            cube always keeps sum/count/min/max so any distributive agg works).
        max_arity: Materialise every grouping of arity <= ``max_arity``.
        extra_groups: Explicit extra dimension-combinations to always materialise
            (e.g. known hot pivots), regardless of ``max_arity``.
    """

    def __init__(
        self,
        source: pd.DataFrame | Frame | ChunkedReader,
        dimensions: list[str],
        measures: list[str],
        aggs: dict[str, str] | None = None,
        *,
        max_arity: int = 2,
        extra_groups: Iterable[Iterable[str]] | None = None,
    ) -> None:
        self.dimensions = list(dimensions)
        self.measures = list(measures)
        self.max_arity = max_arity
        self.aggs = aggs or {}

        self._reader: ChunkedReader | None = None
        self._df: pd.DataFrame | None = None
        if isinstance(source, ChunkedReader):
            self._reader = source
        elif isinstance(source, pd.DataFrame):
            self._df = source.reset_index(drop=True)
        elif hasattr(source, "to_pandas"):  # a Frame
            self._df = source.to_pandas().reset_index(drop=True)
        else:
            raise SubstrateError(f"Unsupported MolapCube source: {type(source)}")

        # Materialised cuboids: key = frozenset(group dims) -> measure -> DataFrame
        self._cuboids: dict[frozenset, dict[str, pd.DataFrame]] = {}
        self.stats = CubeStats()
        self._build(extra_groups)

    # ── construction ──────────────────────────────────────────────────────
    def _groupings(self, extra_groups) -> list[frozenset]:
        groups = _all_groupings(self.dimensions, self.max_arity)
        groups.add(frozenset(self.dimensions))  # always keep the full apex
        for g in extra_groups or []:
            groups.add(frozenset(g))
        # Stable order: smaller arity first (cheaper, more reusable for roll-up).
        return sorted(groups, key=lambda g: (len(g), sorted(g)))

    def _build(self, extra_groups) -> None:
        for g in self._groupings(extra_groups):
            self._cuboids[g] = {m: self._materialize(g, m) for m in self.measures}
        self.stats.materialized = sum(len(v) for v in self._cuboids.values())

    def _materialize(self, group: frozenset, measure: str) -> pd.DataFrame:
        g = list(group)
        if self._reader is not None:
            s = self._reader.aggregate(g, measure, "sum").rename(columns={measure: "sum"})
            c = self._reader.aggregate(g, measure, "count").rename(columns={measure: "count"})
            mn = self._reader.aggregate(g, measure, "min").rename(columns={measure: "min"})
            mx = self._reader.aggregate(g, measure, "max").rename(columns={measure: "max"})
            if not g:  # grand-total cuboid: no grouping key to merge on
                return pd.concat([s, c, mn, mx], axis=1)
            df = s.merge(c, on=g).merge(mn, on=g).merge(mx, on=g)
            return df.reset_index(drop=True)
        # Grand-total cuboid (empty grouping): global aggregates, one row.
        if not g:
            return pd.DataFrame(
                {
                    "sum": [self._df[measure].sum()],
                    "count": [self._df[measure].count()],
                    "min": [self._df[measure].min()],
                    "max": [self._df[measure].max()],
                }
            )
        # In-memory source: a single multi-agg groupby pass.
        return self._df.groupby(g, as_index=False)[measure].agg(
            sum="sum", count="count", min="min", max="max"
        )

    # ── query answering (roll-up) ─────────────────────────────────────────
    def is_covered(self, dims: list[str]) -> bool:
        """True if ``dims`` (a subset of the cube's dimensions) is materialised."""
        try:
            self._covering_group(frozenset(dims))
            return True
        except NotMaterialized:
            return False

    def _covering_group(self, want: frozenset) -> frozenset:
        if not want <= frozenset(self.dimensions):
            raise NotMaterialized(
                f"Query dimensions {sorted(want)} not all in cube dimensions {self.dimensions}"
            )
        # Smallest materialised grouping that is a superset of ``want``.
        best: frozenset | None = None
        for g in self._cuboids:
            if want <= g and (best is None or len(g) < len(best)):
                best = g
        if best is None:
            raise NotMaterialized(f"No materialised cuboid covers grouping {sorted(want)}")
        return best

    def query(
        self,
        dims: list[str],
        measure: str,
        agg: str = "sum",
        filters: dict[str, Any] | None = None,
    ) -> pd.DataFrame:
        """Answer a grouped aggregation from the cube (rolling up if needed).

        Returns a DataFrame with columns ``dims + [measure]`` sorted by ``dims``,
        identical in shape to the equivalent planner ``group_aggregate``.

        Raises:
            NotMaterialized: if ``dims`` is not covered, ``agg`` is non-distributive,
                or a filter references a column absent from the covering cuboid.
        """
        if agg not in _DISTRIBUTIVE_AGGS:
            self.stats.misses += 1
            raise NotMaterialized(f"Aggregation {agg!r} is not roll-up-safe in the cube")
        if measure not in self.measures:
            self.stats.misses += 1
            raise NotMaterialized(f"Measure {measure!r} not in cube")

        want = frozenset(dims)
        cover = self._covering_group(want)
        cuboid = self._cuboids[cover][measure]

        # Apply equality filters present in the covering cuboid's columns.
        df = cuboid
        for col, val in (filters or {}).items():
            if col in df.columns:
                df = df[df[col] == val]
            else:
                # Cannot guarantee correctness without this column — bail out.
                self.stats.misses += 1
                raise NotMaterialized(f"Filter on {col!r} not present in covering cuboid")

        # Roll up from ``cover`` to ``dims``.
        comp_agg = {"sum": "sum", "count": "sum", "min": "min", "max": "max"}
        if dims:
            rolled = df.groupby(list(dims), as_index=False).agg(comp_agg)
        else:
            rolled = df[["sum", "count", "min", "max"]].agg(comp_agg).to_frame().T

        val = self._derive(rolled, agg)
        out = rolled[list(dims)].copy() if dims else pd.DataFrame()
        out[measure] = val.values if len(out) else [val.iloc[0]]
        out = out.sort_values(list(dims)).reset_index(drop=True) if dims else out
        self.stats.hits += 1
        return out

    @staticmethod
    def _derive(rolled: pd.DataFrame, agg: str) -> pd.Series:
        if agg == "sum":
            return rolled["sum"]
        if agg == "count":
            return rolled["count"]
        if agg == "min":
            return rolled["min"]
        if agg == "max":
            return rolled["max"]
        return rolled["sum"] / rolled["count"]  # avg / mean

    # ── introspection ─────────────────────────────────────────────────────
    def coverage(self) -> list[list[str]]:
        """The dimension-combinations currently materialised."""
        return [sorted(g) for g in self._cuboids]

    def summary(self) -> dict[str, Any]:
        return {
            "dimensions": self.dimensions,
            "measures": self.measures,
            "max_arity": self.max_arity,
            "materialized_groupings": self.stats.materialized,
            "coverage": self.coverage(),
            "hits": self.stats.hits,
            "misses": self.stats.misses,
            "hit_rate": round(self.stats.hit_rate, 4),
        }


class CubeManager:
    """Learns hot dimensions / groupings from observed queries and tracks cubes.

    Used to decide *what* to partially materialise. Feed it every query's
    grouping via :meth:`observe`; periodically call :meth:`recommend_groups` to
    get the dimension-combinations worth materialising, then rebuild the
    :class:`MolapCube` with those as ``extra_groups``.
    """

    def __init__(self) -> None:
        self._cubes: dict[str, MolapCube] = {}
        self._access: dict[frozenset, int] = {}
        self._dim_freq: dict[str, int] = {}
        self._hits = 0
        self._misses = 0

    # ── learning ──────────────────────────────────────────────────────────
    def observe(self, dims: Iterable[str]) -> None:
        fs = frozenset(dims)
        self._access[fs] = self._access.get(fs, 0) + 1
        for d in fs:
            self._dim_freq[d] = self._dim_freq.get(d, 0) + 1

    def hot_dimensions(self, top_k: int | None = None) -> list[str]:
        ranked = sorted(self._dim_freq.items(), key=lambda kv: (-kv[1], kv[0]))
        return [d for d, _ in ranked[:top_k]]

    def recommend_groups(
        self,
        dim_pool: list[str],
        max_arity: int = 2,
        top_k: int = 10,
    ) -> list[frozenset]:
        """Recommend groupings to materialise, by observed query frequency.

        Combines (a) previously observed query groupings within ``max_arity`` and
        (b) the highest-frequency dimension combinations, then returns the
        ``top_k`` most-accessed groupings.
        """
        pool = set(dim_pool)
        freq: dict[frozenset, int] = {}
        for fs, cnt in self._access.items():
            if fs <= pool and len(fs) <= max_arity:
                freq[fs] = freq.get(fs, 0) + cnt
        # Seed with hot-dimension combinations not yet observed.
        hot = self.hot_dimensions(max_arity)
        for r in range(1, max_arity + 1):
            for combo in itertools.combinations(hot, r):
                fs = frozenset(combo)
                if fs <= pool:
                    freq.setdefault(fs, 0)
        return [g for g, _ in sorted(freq.items(), key=lambda kv: (-kv[1], len(kv[0])))][:top_k]

    # ── registry ──────────────────────────────────────────────────────────
    def register(self, name: str, cube: MolapCube) -> None:
        self._cubes[name] = cube

    def get(self, name: str) -> MolapCube | None:
        return self._cubes.get(name)

    def record(self, hit: bool) -> None:
        if hit:
            self._hits += 1
        else:
            self._misses += 1

    def stats(self) -> dict[str, Any]:
        total = self._hits + self._misses
        return {
            "registered_cubes": len(self._cubes),
            "observed_groupings": len(self._access),
            "hot_dimensions": self.hot_dimensions(10),
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(self._hits / total, 4) if total else 0.0,
        }
