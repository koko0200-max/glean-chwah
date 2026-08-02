"""Core abstractions for the Chart Engine.

Defines the data structures and backend protocol that all chart
backends must implement.  Compatible with Flint's ChartAssemblyInput
shape so that a future flint-py release can be plugged in without
changing any call-site code.
"""

from __future__ import annotations

import base64
import io
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from gleanchwah.engine.chart.layout_engine import LayoutResult

logger = logging.getLogger(__name__)


# ── Chart Result ────────────────────────────────────────────────────────────


@dataclass
class ChartResult:
    """Output of a chart compilation.

    Attributes:
        html: HTML representation (``<img>`` tag with base64 PNG, or
            ``<div>`` with an ECharts option JSON for interactive backends).
        spec: Native chart specification dict (ECharts option, Vega-Lite
            spec, etc.).  ``None`` for matplotlib backend.
        file_path: Path to a saved image file, if ``save()`` was called.
        backend: Name of the backend that produced this result.
        metadata: Extra info (e.g. ``{"flint_version": "0.4.1"}``).
    """

    html: str = ""
    spec: ChartSpec | dict[str, Any] | None = None
    file_path: str | None = None
    backend: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


# ── Chart Spec ──────────────────────────────────────────────────────────────


@dataclass
class ChartSpec:
    """Input specification for chart compilation.

    This is a Python-native representation that maps 1:1 to Flint's
    ``ChartAssemblyInput``::

        Flint:  { data: {values: [...]},
                  semantic_types: {...},
                  chart_spec: { chartType, encodings, baseSize } }

        Ours:   ChartSpec(data=[...], chart_type="bar",
                          x_field=..., y_field=...,
                          semantic_types={...}, width=..., height=...)

    The ``to_flint_input()`` method performs the conversion.
    """

    data: list[dict[str, Any]] = field(default_factory=list)
    chart_type: str = "bar"
    x_field: str = ""
    y_field: str = ""
    color_field: str = ""
    title: str = ""
    width: int = 600
    height: int = 400
    semantic_types: dict[str, str] = field(default_factory=dict)
    backend: str = "auto"  # auto | matplotlib | flint
    # Extra encoding channels (size, shape, opacity, etc.)
    extra_encodings: dict[str, dict[str, str]] = field(default_factory=dict)

    def to_flint_input(self) -> dict[str, Any]:
        """Convert to Flint ChartAssemblyInput format."""
        encodings: dict[str, dict[str, str]] = {}
        if self.x_field:
            encodings["x"] = {"field": self.x_field}
        if self.y_field:
            encodings["y"] = {"field": self.y_field}
        if self.color_field:
            encodings["color"] = {"field": self.color_field}
        encodings.update(self.extra_encodings)

        chart_spec: dict[str, Any] = {
            "chartType": self.chart_type,
            "encodings": encodings,
            "baseSize": {"width": self.width, "height": self.height},
        }
        if self.title:
            chart_spec["title"] = self.title

        return {
            "data": {"values": self.data},
            "semantic_types": self.semantic_types,
            "chart_spec": chart_spec,
        }


# ── Chart Backend Protocol ──────────────────────────────────────────────────


class ChartBackend(ABC):
    """Abstract base class for chart backends.

    Each backend implements ``compile()`` which takes a :class:`ChartSpec`
    and returns a :class:`ChartResult`.

    The ``available`` property allows the compiler to probe whether the
    backend's optional dependencies are installed.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Backend identifier (e.g. ``"matplotlib"``, ``"flint"``)."""
        ...

    @property
    @abstractmethod
    def available(self) -> bool:
        """Whether this backend's dependencies are installed."""
        ...

    @abstractmethod
    def compile(self, spec: ChartSpec, layout: LayoutResult) -> ChartResult:
        """Compile *spec* into a :class:`ChartResult`.

        Args:
            spec: The chart specification.
            layout: Auto-computed layout parameters from
                :class:`~gleanchwah.engine.chart.layout_engine.AutoLayoutEngine`.
        """
        ...

    # ── Shared helpers ────────────────────────────────────────────────────

    @staticmethod
    def _fig_to_html(fig: Any) -> str:
        """Convert a matplotlib Figure to a base64 ``<img>`` tag."""
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
        buf.seek(0)
        b64 = base64.b64encode(buf.read()).decode()
        return f'<img src="data:image/png;base64,{b64}" style="max-width:100%"/>'

    @staticmethod
    def _echarts_to_html(option: dict[str, Any], width: int = 600, height: int = 400) -> str:
        """Wrap an ECharts option dict in an HTML ``<div>`` with loader script."""
        import json

        opt_json = json.dumps(option, ensure_ascii=False, default=str)
        return f"<div style=\"width:{width}px;height:{height}px\" data-echarts='{opt_json}'></div>"
