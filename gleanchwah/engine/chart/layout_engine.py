"""Auto layout engine — Flint-inspired layout parameter derivation.

Given the data cardinality, semantic types, and chart type, this engine
computes layout parameters such as:

- Axis label rotation angles
- Scale types per encoding channel
- Grid padding (left/right/top/bottom)
- Legend visibility
- Sort order

This is a Python re-implementation of Flint's core layout heuristics.
When ``flint-py`` is released, the compiler can delegate layout
computation to Flint directly, making this module a fallback.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from gleanchwah.engine.chart.semantic_types import (
    CATEGORY_QUANTITATIVE,
    CATEGORY_TEMPORAL,
    SemanticTypeRegistry,
    TypeHint,
)

logger = logging.getLogger(__name__)


@dataclass
class LayoutConstraints:
    """Canvas size and padding constraints.

    Compatible with Flint's ``ChartAssemblyInput.baseSize``.
    """

    width: int = 600
    height: int = 400
    padding: dict[str, int] = field(
        default_factory=lambda: {
            "left": 60,
            "right": 20,
            "top": 40,
            "bottom": 50,
        }
    )


@dataclass
class LayoutResult:
    """Computed layout parameters for a chart."""

    scales: dict[str, dict[str, str]] = field(default_factory=dict)
    x_label_rotate: int = 0
    y_label_rotate: int = 0
    show_legend: bool = False
    legend_position: str = "right"
    sort_x: str = "nominal"
    sort_y: str = "descending"
    grid_padding: dict[str, int] = field(default_factory=dict)
    cardinality: int = 0
    number_format: str = ""
    date_format: str = ""


class AutoLayoutEngine:
    """Automatic layout parameter derivation.

    Heuristics (ported from Flint's design):

    1. **Scale inference**: semantic type → scale type
       (Quantity→linear, Category→band, Date→time, Rank→band-ordinal)
    2. **Label rotation**: based on data cardinality
       (≤6 → 0°, ≤12 → 45°, >12 → 90°)
    3. **Legend**: shown when a color/group encoding is present
    4. **Sort order**: quantitative → descending, nominal → nominal
    5. **Padding**: adjusts left padding for long y-axis labels
    """

    def __init__(self) -> None:
        self._hint_cache: dict[str, tuple[str, TypeHint]] = {}

    def compute(
        self,
        data: list[dict[str, Any]],
        x_field: str,
        y_field: str,
        color_field: str,
        chart_type: str,
        semantic_types: dict[str, str],
        constraints: LayoutConstraints | None = None,
    ) -> LayoutResult:
        """Compute layout parameters for the given data and spec.

        Args:
            data: List of dict records.
            x_field: X-axis field name.
            y_field: Y-axis field name.
            color_field: Color/group field name (empty = no grouping).
            chart_type: Chart type string (e.g. ``"bar"``, ``"line"``).
            semantic_types: Mapping of field → semantic type name.
            constraints: Optional canvas size constraints.

        Returns:
            A :class:`LayoutResult` with computed parameters.
        """
        constraints = constraints or LayoutConstraints()
        cardinality = len(data)

        result = LayoutResult(cardinality=cardinality)

        # ── 1. Scale inference (cached) ─────────────────────────────────
        for field_name in [x_field, y_field, color_field]:
            if not field_name:
                continue
            stype, hint = self._resolve_hint(field_name, semantic_types)
            result.scales[field_name] = {
                "type": hint.scale,
                "sort": hint.sort,
                "semantic_type": stype,
                "category": hint.category,
            }

        # ── 2. X-axis label rotation ────────────────────────────────────
        _, x_hint = self._resolve_hint(x_field, semantic_types)
        if x_hint.category == CATEGORY_TEMPORAL:
            result.x_label_rotate = 45 if cardinality > 8 else 0
        elif x_hint.scale == "band":
            if cardinality <= 6:
                result.x_label_rotate = 0
            elif cardinality <= 12:
                result.x_label_rotate = 45
            else:
                result.x_label_rotate = 90
        else:
            result.x_label_rotate = 0

        # ── 3. Legend ───────────────────────────────────────────────────
        if color_field:
            result.show_legend = True
            unique_colors = len({r.get(color_field) for r in data}) if data else 0
            result.legend_position = "bottom" if unique_colors > 6 else "right"

        # ── 4. Sort order ───────────────────────────────────────────────
        _, y_hint = self._resolve_hint(y_field, semantic_types)
        result.sort_y = y_hint.sort
        result.sort_x = x_hint.sort

        # ── 5. Number/date format ──────────────────────────────────────
        if y_hint.format:
            result.number_format = y_hint.format
        if x_hint.category == CATEGORY_TEMPORAL and x_hint.format:
            result.date_format = x_hint.format

        # ── 6. Grid padding ────────────────────────────────────────────
        result.grid_padding = self._compute_padding(
            cardinality,
            x_hint,
            y_hint,
            chart_type,
            constraints,
        )

        return result

    def _compute_padding(
        self,
        cardinality: int,
        x_hint: TypeHint,
        y_hint: TypeHint,
        chart_type: str,
        constraints: LayoutConstraints,
    ) -> dict[str, int]:
        """Compute grid padding based on data characteristics."""
        # Y-axis label width: wider for large numbers / long labels
        left = constraints.padding.get("left", 60)
        if y_hint.category == CATEGORY_QUANTITATIVE and y_hint.format:
            left = 70  # Room for formatted numbers like "$12,345.00"

        # X-axis label height: taller for rotated labels
        bottom = constraints.padding.get("bottom", 50)
        if cardinality > 12:
            bottom = 80  # Rotated 90° labels need more vertical space
        elif cardinality > 6:
            bottom = 65  # Rotated 45° labels

        # Top: more room for title
        top = constraints.padding.get("top", 40)

        # Right: room for legend if needed
        right = constraints.padding.get("right", 20)

        return {"left": left, "right": right, "top": top, "bottom": bottom}

    def _resolve_hint(
        self,
        field_name: str,
        semantic_types: dict[str, str],
    ) -> tuple[str, TypeHint]:
        """Resolve (semantic_type, TypeHint) for *field_name*, cached.

        Uses the provided *semantic_types* mapping first, then falls back
        to :class:`SemanticTypeRegistry` inference.  Results are cached per
        (field_name, explicit_type) pair to avoid repeated registry lookups.
        """
        explicit = semantic_types.get(field_name, "")
        cache_key = f"{field_name}::{explicit}"
        cached = self._hint_cache.get(cache_key)
        if cached is not None:
            return cached
        stype = explicit or SemanticTypeRegistry.infer_from_field_name(field_name)
        hint = SemanticTypeRegistry.get_hint(stype)
        self._hint_cache[cache_key] = (stype, hint)
        return stype, hint
