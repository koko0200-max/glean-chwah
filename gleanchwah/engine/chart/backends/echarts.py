"""ECharts backend — generates HTML/JavaScript charts via pyecharts.

This backend is used as a middle tier in the degradation chain:
  matplotlib (always available) → echarts (HTML iframe) → flint (Node.js)

When pyecharts is installed, this backend provides interactive HTML charts
that can be embedded in web dashboards and reports.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from gleanchwah.engine.chart.abstractions import ChartBackend, ChartResult, ChartSpec
from gleanchwah.engine.chart.layout_engine import LayoutResult

logger = logging.getLogger(__name__)

# Probe pyecharts availability
_HAS_ECHARTS = False
try:
    import pyecharts.options as opts
    from pyecharts.charts import Bar, Line, Pie, Scatter

    _HAS_ECHARTS = True
except ImportError:
    logger.info("pyecharts not installed — ECharts backend unavailable")


@dataclass
class EChartsResult:
    """ECharts render result."""

    html: str = ""
    width: str = "100%"
    height: str = "400px"


class EChartsBackend(ChartBackend):
    """Chart backend using pyecharts → interactive HTML/JS."""

    name = "echarts"

    @property
    def available(self) -> bool:
        return _HAS_ECHARTS

    @staticmethod
    def _to_opts(config: dict[str, Any] | None) -> dict[str, Any]:
        """Convert ChartSpec kwargs to pyecharts options."""
        opts_map: dict[str, Any] = {}
        if not config:
            return opts_map
        for key, val in config.items():
            if key == "title":
                opts_map["title_opts"] = {"title": val}
            elif key == "subtitle":
                opts_map["title_opts"] = opts_map.get("title_opts", {})
                opts_map["title_opts"]["subtitle"] = val
            elif key in ("width", "height", "theme"):
                opts_map[key] = val
        return opts_map

    def compile(self, spec: ChartSpec, layout: LayoutResult) -> ChartResult:
        """Render chart to HTML using pyecharts."""
        if not self.available:
            return ChartResult(
                backend="echarts",
                spec=spec,
                html="<div>pyecharts not installed</div>",
                metadata={"available": False},
            )
        try:
            chart_type = spec.chart_type or "bar"
            labels, values = self._extract_chart_data(spec)
            if not labels or not values:
                return ChartResult(
                    backend="echarts",
                    spec=spec,
                    html="<div>No data to chart</div>",
                    metadata={"available": False, "reason": "empty_data"},
                )
            title = getattr(spec, "title", "") or ""
            chart = self._build_chart(chart_type, labels, values)
            if title:
                chart.set_global_opts(title_opts=opts.TitleOpts(title=title))
            html = self._render_chart_html(chart)
            return ChartResult(
                backend="echarts",
                spec=spec,
                html=html,
                metadata={"chart_type": chart_type, "labels_count": len(labels)},
            )
        except Exception as e:
            logger.warning("ECharts render failed: %s", e)
            return ChartResult(
                backend="echarts",
                spec=spec,
                html=f"<div>Chart render error: {e}</div>",
                metadata={"available": False, "error": str(e)},
            )

    @staticmethod
    def _extract_chart_data(spec: ChartSpec) -> tuple[list, list]:
        labels = spec.data if isinstance(spec.data, list) else []
        if isinstance(spec.data, dict):
            labels = spec.data.get("labels", [])
        values = spec.data if isinstance(spec.data, list) else []
        if isinstance(spec.data, dict):
            values = spec.data.get("values", [])
        return labels, values

    @staticmethod
    def _build_chart(chart_type: str, labels: list, values: list) -> Any:
        if chart_type == "bar":
            chart = Bar()
            chart.add_xaxis(list(labels))
            chart.add_yaxis("Values", list(values))
        elif chart_type == "line":
            chart = Line()
            chart.add_xaxis(list(labels))
            chart.add_yaxis("Values", list(values))
        elif chart_type == "pie":
            chart = Pie()
            chart.add("", [list(z) for z in zip(labels, values, strict=False)])
        elif chart_type == "scatter":
            chart = Scatter()
            chart.add_xaxis(list(labels))
            chart.add_yaxis("Values", list(values))
        else:
            chart = Bar()
            chart.add_xaxis(list(labels))
            chart.add_yaxis("Values", list(values))
        return chart

    @staticmethod
    def _render_chart_html(chart: Any) -> str:
        html = chart.render_notebook() or chart.render_embed()
        if not html:
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as _tf:
                path = _tf.name
            chart.render(path)
            with open(path, encoding="utf-8") as f:
                html = f.read()
        return html
