"""Chart Engine — unified chart compilation with multi-backend support.

Design inspired by Microsoft Flint (github.com/microsoft/flint-chart):
    1. Semantic type system (70+ types) for automatic scale/encoding inference
    2. Auto layout engine for spacing/rotation/legend decisions
    3. Multi-backend compiler (matplotlib / ECharts / Flint Node.js)

API entry point::

    from gleanchwah.engine.chart import compile_chart, ChartSpec

    result = compile_chart(ChartSpec(
        data=[{"category": "A", "value": 30}, ...],
        chart_type="bar",
        x_field="category",
        y_field="value",
    ))
    # result.html → <img src="data:image/png;base64,..."/>
    # result.spec → {"type": "bar", "series": [...]}  (ECharts JSON, if flint backend)

Backend selection priority:
    1. flint (Node.js + flint-chart installed) → ECharts/Vega-Lite JSON
    2. matplotlib (always available) → PNG base64
"""

from __future__ import annotations

from gleanchwah.engine.chart.abstractions import (
    ChartBackend,
    ChartResult,
    ChartSpec,
)
from gleanchwah.engine.chart.compiler import ChartCompiler, compile_chart, reset_compiler
from gleanchwah.engine.chart.layout_engine import AutoLayoutEngine
from gleanchwah.engine.chart.semantic_types import SemanticTypeRegistry

__all__ = [
    "ChartBackend",
    "ChartResult",
    "ChartSpec",
    "ChartCompiler",
    "compile_chart",
    "reset_compiler",
    "SemanticTypeRegistry",
    "AutoLayoutEngine",
]
