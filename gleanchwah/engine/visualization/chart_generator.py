"""ChartGenerator — automated chart generation from analytical data.

Generates matplotlib/seaborn charts and returns them as base64 HTML
images or file paths.
"""

from __future__ import annotations

import base64
import io
import logging
from dataclasses import dataclass
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class ChartResult:
    """Result of chart generation."""

    html: str = ""  # HTML img tag with base64 data
    file_path: str | None = None
    fig: Any | None = None  # matplotlib figure


class ChartGenerator:
    """Generate charts from DataFrames.

    Supports: bar, line, pie, scatter, heatmap, area, stacked bar.
    """

    CHART_COLORS = [
        "#2563eb",
        "#16a34a",
        "#dc2626",
        "#f59e0b",
        "#8b5cf6",
        "#ec4899",
        "#06b6d4",
        "#f97316",
    ]

    def bar(
        self,
        df: pd.DataFrame,
        x: str,
        y: str,
        title: str = "",
        horizontal: bool = False,
        stacked: str | None = None,
    ) -> ChartResult:
        """Generate a bar chart."""
        fig, ax = plt.subplots(figsize=(10, 6))
        colors = self.CHART_COLORS[: len(df)]

        if horizontal:
            ax.barh(df[x], df[y], color=colors)
            ax.set_ylabel("")
        else:
            ax.bar(df[x], df[y], color=colors)
            ax.set_xlabel("")

        ax.set_title(title or f"{y} by {x}", fontsize=14, fontweight="bold")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        for i, v in enumerate(df[y]):
            ax.text(i, v, f"{v:.1f}", ha="center", va="bottom", fontsize=9)

        plt.tight_layout()
        return self._to_result(fig)

    def line(
        self,
        df: pd.DataFrame,
        x: str,
        y: str,
        title: str = "",
        group: str | None = None,
    ) -> ChartResult:
        """Generate a line chart (time series)."""
        fig, ax = plt.subplots(figsize=(12, 5))
        colors = self.CHART_COLORS

        if group and group in df.columns:
            for i, (name, grp) in enumerate(df.groupby(group)):
                color = colors[i % len(colors)]
                ax.plot(grp[x], grp[y], marker="o", label=name, color=color, linewidth=2)
            ax.legend(frameon=False)
        else:
            ax.plot(df[x], df[y], marker="o", color=colors[0], linewidth=2)
            ax.fill_between(df[x], df[y], alpha=0.1, color=colors[0])

        ax.set_title(title or f"{y} Trend", fontsize=14, fontweight="bold")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        plt.xticks(rotation=45)
        plt.tight_layout()
        return self._to_result(fig)

    def pie(
        self,
        df: pd.DataFrame,
        labels: str,
        values: str,
        title: str = "",
    ) -> ChartResult:
        """Generate a pie chart."""
        fig, ax = plt.subplots(figsize=(8, 8))
        colors = self.CHART_COLORS[: len(df)]
        wedges, texts, autotexts = ax.pie(  # type: ignore[misc]
            df[values],
            labels=df[labels],
            autopct="%1.1f%%",
            colors=colors,
            startangle=90,
        )
        ax.set_title(title or f"{values} Distribution", fontsize=14, fontweight="bold")
        plt.tight_layout()
        return self._to_result(fig)

    def heatmap(
        self,
        df: pd.DataFrame,
        title: str = "",
    ) -> ChartResult:
        """Generate a heatmap (for pivot/crosstab data)."""
        fig, ax = plt.subplots(figsize=(10, max(6, len(df) * 0.4)))
        numeric = df.select_dtypes(include=["number"])
        if numeric.empty:
            return ChartResult(html="")

        im = ax.imshow(numeric.values, cmap="YlOrRd", aspect="auto")

        ax.set_xticks(range(len(numeric.columns)))
        ax.set_xticklabels(numeric.columns, rotation=45, ha="right")
        ax.set_yticks(range(len(numeric)))
        ax.set_yticklabels(df.iloc[:, 0].astype(str) if len(df.columns) > 0 else [])
        ax.set_title(title or "Heatmap", fontsize=14, fontweight="bold")
        plt.colorbar(im, ax=ax)
        plt.tight_layout()
        return self._to_result(fig)

    def _to_result(self, fig) -> ChartResult:
        """Convert matplotlib figure to ChartResult with base64 HTML."""
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
        buf.seek(0)
        b64 = base64.b64encode(buf.read()).decode()
        html = f'<img src="data:image/png;base64,{b64}" />'
        plt.close(fig)
        return ChartResult(html=html)
