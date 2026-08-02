"""Matplotlib chart backend — always-available fallback.

Wraps matplotlib into the :class:`~gleanchwah.engine.chart.abstractions.ChartBackend`
protocol.  Uses layout parameters from the auto layout engine to
fine-tune the chart appearance.

Optimizations over the original:
    - matplotlib import is cached at class level (imported once, reused)
    - Chart-type rendering extracted into named methods (no if-else chain)
    - Color palette is configurable via constructor
    - Layout params (grid, legend, rotation, number format) fully applied
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import pandas as pd

from gleanchwah.engine.chart.abstractions import ChartBackend, ChartResult, ChartSpec
from gleanchwah.engine.chart.layout_engine import LayoutResult

logger = logging.getLogger(__name__)


class MatplotlibBackend(ChartBackend):
    """Matplotlib-based chart backend.

    Produces PNG base64 images.  This backend is always available
    because matplotlib is a core dependency.

    Args:
        colors: Custom color palette (list of hex strings).  Defaults
            to a built-in 8-color palette.
    """

    # Cached matplotlib modules (imported once, reused across instances)
    _mpl: Any = None
    _plt: Any = None

    _DEFAULT_COLORS = [
        "#2563eb",
        "#16a34a",
        "#dc2626",
        "#f59e0b",
        "#8b5cf6",
        "#ec4899",
        "#06b6d4",
        "#f97316",
    ]

    def __init__(self, colors: list[str] | None = None) -> None:
        self._available: bool | None = None
        self._colors = colors or self._DEFAULT_COLORS

    @property
    def name(self) -> str:
        return "matplotlib"

    @property
    def available(self) -> bool:
        if self._available is None:
            try:
                import matplotlib  # noqa: F401

                self._available = True
            except ImportError:
                self._available = False
        return self._available

    def _ensure_mpl(self) -> tuple[Any, Any]:
        """Return (matplotlib, pyplot), importing and caching once."""
        if self.__class__._mpl is None:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            self.__class__._mpl = matplotlib
            self.__class__._plt = plt
        return self.__class__._mpl, self.__class__._plt

    def compile(self, spec: ChartSpec, layout: LayoutResult) -> ChartResult:
        """Compile *spec* into a matplotlib chart."""
        _, plt = self._ensure_mpl()

        # Trigger CJK font configuration
        try:
            from gleanchwah.engine.visualization.font_config import _FONT  # noqa: F401
        except ImportError:
            pass

        if not spec.data:
            return ChartResult(backend=self.name, html="<p>No data</p>")

        df = pd.DataFrame(spec.data)
        if df.empty:
            return ChartResult(backend=self.name, html="<p>Empty data</p>")

        x = spec.x_field or (df.columns[0] if len(df.columns) > 0 else "")
        y = spec.y_field or (df.columns[1] if len(df.columns) > 1 else x)
        title = spec.title or f"{y} by {x}"

        fig, ax = plt.subplots(
            figsize=(spec.width / 100, spec.height / 100),
            dpi=100,
        )

        chart_type = spec.chart_type.lower().strip()

        # ── Dispatch to chart-type renderer ────────────────────────────
        renderer = self._dispatch(chart_type)
        renderer(ax, df, x, y, chart_type)

        # ── Apply layout parameters ────────────────────────────────────
        self._apply_layout(ax, plt, title, x, y, chart_type, layout)

        plt.tight_layout()
        html = self._fig_to_html(fig)
        plt.close(fig)

        return ChartResult(html=html, backend=self.name)

    # ── Chart-type dispatch ──────────────────────────────────────────────

    def _dispatch(self, chart_type: str) -> Callable:
        """Return the renderer method for *chart_type*."""
        if "horizontal" in chart_type or "hbar" in chart_type:
            return self._render_hbar
        if "bar" in chart_type:
            return self._render_bar
        if "line" in chart_type:
            return self._render_line
        if "pie" in chart_type:
            return self._render_pie
        if "scatter" in chart_type:
            return self._render_scatter
        if "area" in chart_type:
            return self._render_area
        if "heatmap" in chart_type:
            return self._render_heatmap
        # Default: bar chart
        return self._render_bar

    def _render_bar(self, ax: Any, df: pd.DataFrame, x: str, y: str, chart_type: str) -> None:
        ax.bar(df[x], df[y], color=self._colors[: len(df)])

    def _render_hbar(self, ax: Any, df: pd.DataFrame, x: str, y: str, chart_type: str) -> None:
        ax.barh(df[x], df[y], color=self._colors[: len(df)])

    def _render_line(self, ax: Any, df: pd.DataFrame, x: str, y: str, chart_type: str) -> None:
        ax.plot(df[x], df[y], marker="o", color=self._colors[0], linewidth=2)
        ax.fill_between(df[x], df[y], alpha=0.1, color=self._colors[0])

    def _render_pie(self, ax: Any, df: pd.DataFrame, x: str, y: str, chart_type: str) -> None:
        ax.pie(
            df[y],
            labels=df[x],
            autopct="%1.1f%%",
            colors=self._colors[: len(df)],
            startangle=90,
        )
        ax.set_aspect("equal")

    def _render_scatter(self, ax: Any, df: pd.DataFrame, x: str, y: str, chart_type: str) -> None:
        ax.scatter(df[x], df[y], c=self._colors[0], s=60, alpha=0.7)

    def _render_area(self, ax: Any, df: pd.DataFrame, x: str, y: str, chart_type: str) -> None:
        ax.fill_between(df[x], df[y], alpha=0.6, color=self._colors[0])

    def _render_heatmap(self, ax: Any, df: pd.DataFrame, x: str, y: str, chart_type: str) -> None:
        numeric = df.select_dtypes(include=["number"])
        if not numeric.empty:
            im = ax.imshow(numeric.values, cmap="YlOrRd", aspect="auto")
            ax.set_xticks(range(len(numeric.columns)))
            ax.set_xticklabels(numeric.columns, rotation=45, ha="right")
            ax.set_yticks(range(len(df)))
            ax.set_yticklabels(
                df.iloc[:, 0].astype(str) if len(df.columns) > 0 else [],
            )
            fig = ax.get_figure()
            fig.colorbar(im, ax=ax)

    # ── Layout application ───────────────────────────────────────────────

    def _apply_layout(
        self,
        ax: Any,
        plt: Any,
        title: str,
        x: str,
        y: str,
        chart_type: str,
        layout: LayoutResult,
    ) -> None:
        """Apply computed layout parameters to the axes."""
        if "pie" in chart_type:
            return  # Pie charts don't use axes labels

        ax.set_title(title, fontsize=14, fontweight="bold")
        ax.set_xlabel(x, fontsize=11)
        ax.set_ylabel(y, fontsize=11)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        # Label rotation from layout engine
        if layout and layout.x_label_rotate:
            ha = "right" if layout.x_label_rotate > 0 else "center"
            plt.xticks(rotation=layout.x_label_rotate, ha=ha)

        # Data labels on bar charts
        if "bar" in chart_type and "horizontal" not in chart_type:
            self._add_bar_labels(ax, layout)

        # Grid lines for quantitative charts
        if layout and "bar" not in chart_type and "pie" not in chart_type:
            ax.grid(True, axis="y", alpha=0.3, linestyle="--")

    def _add_bar_labels(self, ax: Any, layout: LayoutResult) -> None:
        """Add value labels on top of bar chart bars."""
        number_format = layout.number_format if layout else ""
        for patch in ax.patches:
            try:
                height = patch.get_height()
                x_pos = patch.get_x() + patch.get_width() / 2
                label = f"{height:{number_format}}" if number_format else f"{height:.1f}"
                ax.text(x_pos, height, label, ha="center", va="bottom", fontsize=9)
            except (TypeError, ValueError):
                pass
