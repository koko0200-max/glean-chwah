"""flint_chart - AI-driven chart generation via Chart Engine.

Delegates to the unified :mod:`gleanchwah.engine.chart` compiler which
auto-selects the best available backend:

    1. **Flint** (Node.js + flint-chart npm) — ECharts/Vega-Lite JSON
       with 30+ chart types and 70+ semantic types
    2. **Matplotlib** (always available) — PNG base64 image

When ``flint-py`` (Python port of Flint) is released, the compiler will
automatically use it — no changes needed at this call site.

Chart type aliases (Chinese + English):
    bar/柱状图, line/折线图, pie/饼图, scatter/散点图, area/面积图,
    heatmap/热力图, boxplot/箱线图, histogram/直方图, radar/雷达图,
    funnel/漏斗图, gauge/仪表盘, treemap/矩形树图, sankey/桑基图,
    waterfall/瀑布图, candlestick/K线图, bubble/气泡图

Semantic types are auto-inferred from field names when not explicitly
provided.  See :mod:`gleanchwah.engine.chart.semantic_types` for the
full registry.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

skill_meta = {
    "name": "flint_chart",
    "description": (
        "AI-driven chart generation with 30+ chart types via Chart Engine "
        "(Flint + matplotlib fallback) — automatic semantic type inference and layout"
    ),
    "category": "data",
    "version": "2.0.0",
}

# ── Chart type aliases (Chinese + English shorthand) ────────────────────────

CHART_TYPE_ALIASES: dict[str, str] = {
    # English shorthand
    "bar": "bar",
    "column": "bar",
    "hbar": "horizontal bar",
    "horizontal bar": "horizontal bar",
    "line": "line",
    "pie": "pie",
    "scatter": "scatter",
    "area": "area",
    "heatmap": "heatmap",
    "boxplot": "boxplot",
    "histogram": "histogram",
    "radar": "radar",
    "funnel": "funnel",
    "gauge": "gauge",
    "treemap": "treemap",
    "sankey": "sankey",
    "waterfall": "waterfall",
    "candlestick": "candlestick",
    "bubble": "scatter",
    # Chinese
    "柱状图": "bar",
    "条形图": "horizontal bar",
    "折线图": "line",
    "饼图": "pie",
    "散点图": "scatter",
    "面积图": "area",
    "热力图": "heatmap",
    "箱线图": "boxplot",
    "直方图": "histogram",
    "雷达图": "radar",
    "漏斗图": "funnel",
    "仪表盘": "gauge",
    "矩形树图": "treemap",
    "桑基图": "sankey",
    "瀑布图": "waterfall",
    "K线图": "candlestick",
    "气泡图": "scatter",
}


def _resolve_chart_type(chart_type: str) -> str:
    """Resolve Chinese aliases and shorthand to canonical chart types."""
    key = chart_type.lower().strip()
    return CHART_TYPE_ALIASES.get(key, chart_type.lower().strip())


def _parse_chart_data(args: dict):
    data_raw = args.get("data", [])
    if isinstance(data_raw, dict) and "values" in data_raw:
        return data_raw["values"]
    if isinstance(data_raw, list):
        return data_raw
    return None


def _resolve_fields(args: dict, data_values: list) -> tuple[str, str, str]:
    fields = list(data_values[0].keys()) if data_values else []
    x_field = args.get("x_field") or args.get("x") or (fields[0] if fields else "")
    y_field = (
        args.get("y_field")
        or args.get("y")
        or (fields[1] if len(fields) > 1 else (fields[0] if fields else ""))
    )
    color_field = args.get("color_field") or args.get("color") or ""
    return x_field, y_field, color_field


async def execute(args: dict, context: dict) -> str:
    """Generate a chart using the Chart Engine compiler.

    Args:
        data: List of dict records, or ``{"values": [...]}``.
        chart_type: Chart type name (e.g. ``"bar"``, ``"柱状图"``, ``"line"``).
        x_field: Field name for x-axis (auto-inferred if omitted).
        y_field: Field name for y-axis (auto-inferred if omitted).
        color_field: Field name for color/group encoding (optional).
        semantic_types: Dict mapping field → semantic type (auto-inferred if omitted).
        title: Chart title (optional).
        width: Chart width in pixels (default 600).
        height: Chart height in pixels (default 400).
        backend: ``"auto"`` (default), ``"flint"``, or ``"matplotlib"``.

    Returns:
        HTML string containing the chart:
        - Flint backend: ``<div data-echarts='...'>`` for interactive rendering
        - Matplotlib backend: ``<img src="data:image/png;base64,..."/>``

    Examples::

        # Simple bar chart
        execute({"data": [{"city": "Beijing", "sales": 1200}], "chart_type": "bar"})

        # Chinese chart type with explicit fields
        execute({
            "data": [{"月份": "1月", "收入": 5000}],
            "chart_type": "折线图",
            "x_field": "月份",
            "y_field": "收入",
            "title": "月度收入趋势",
        })
    """
    data_values = _parse_chart_data(args)
    if data_values is None:
        return "Error: 'data' must be a list of records or {values: [...]}"
    if not data_values:
        return "Error: empty data"

    x_field, y_field, color_field = _resolve_fields(args, data_values)
    chart_type = _resolve_chart_type(args.get("chart_type", "bar"))

    from gleanchwah.engine.chart import ChartSpec, compile_chart

    spec = ChartSpec(
        data=data_values,
        chart_type=chart_type,
        x_field=x_field,
        y_field=y_field,
        color_field=color_field,
        title=args.get("title", ""),
        width=args.get("width", 600),
        height=args.get("height", 400),
        semantic_types=args.get("semantic_types", {}),
        backend=args.get("backend", "auto"),
    )

    try:
        result = compile_chart(spec)
        if result.html:
            backend_comment = f"<!-- chart backend: {result.backend} -->"
            return f"{backend_comment}\n{result.html}"
        return "Error: chart compilation produced no output"
    except Exception as e:
        logger.error("Chart compilation failed: %s", e, exc_info=True)
        return f"Chart error: {e}"
