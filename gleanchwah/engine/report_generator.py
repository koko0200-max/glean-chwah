"""ReportGenerator — automated report generation from analytical data.

Generates structured reports (Markdown → optionally DOCX/PDF/HTML)
from OLAP results, forecasts, anomaly detection, and data quality checks.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import pandas as pd

from gleanchwah.engine.anomaly import AnomalyReport
from gleanchwah.engine.forecasting import ForecastResult
from gleanchwah.engine.olap import OLAPResult

logger = logging.getLogger(__name__)


@dataclass
class ReportSection:
    """A named section in a report."""

    title: str
    content: str
    chart_html: str = ""
    level: int = 2  # Markdown heading level


@dataclass
class GeneratedReport:
    """Complete generated report."""

    title: str
    sections: list[ReportSection] = field(default_factory=list)
    markdown: str = ""
    created_at: str = ""


class ReportGenerator:
    """Generate structured analytical reports in Markdown format.

    Typical usage::

        gen = ReportGenerator()
        report = gen.weekly_report("产销周报", olap_results, forecast, anomalies)
        logger.info(report.markdown)
    """

    def __init__(
        self,
        title_prefix: str = "GleanChwah Report",
        company_name: str = "",
    ) -> None:
        self._title_prefix = title_prefix
        self._company = company_name

    def from_olap(
        self,
        title: str,
        olap_results: list[tuple[str, OLAPResult]],
    ) -> GeneratedReport:
        """Generate a report from OLAP analysis results.

        Args:
            title: Report title.
            olap_results: List of (section_name, OLAPResult) tuples.

        Returns:
            A ``GeneratedReport`` with markdown content.
        """
        sections = []
        for name, result in olap_results:
            md = self._format_olap(result)
            sections.append(ReportSection(title=name, content=md))

        return self._assemble(title, sections)

    def from_forecast(
        self,
        title: str,
        results: list[tuple[str, ForecastResult]],
        historical: pd.DataFrame | None = None,
    ) -> GeneratedReport:
        """Generate a forecast report."""
        sections = []
        for name, result in results:
            md = self._format_forecast(result)
            sections.append(ReportSection(title=name, content=md))

        return self._assemble(title, sections)

    def from_anomaly(
        self,
        title: str,
        report: AnomalyReport,
    ) -> GeneratedReport:
        """Generate an anomaly detection report."""
        md = self._format_anomaly(report)
        sections = [ReportSection(title="异常检测报告", content=md)]
        if report.critical_count > 0:
            sections.insert(
                0,
                ReportSection(
                    title="⚠️ 严重告警",
                    content=f"发现 {report.critical_count} 条严重异常，请立即处理。",
                    level=1,
                ),
            )
        return self._assemble(title, sections)

    def weekly_report(
        self,
        title: str,
        olap_data: list[tuple[str, OLAPResult]] | None = None,
        forecast_data: list[tuple[str, ForecastResult]] | None = None,
        anomaly_data: AnomalyReport | None = None,
        quality_data: Any | None = None,
    ) -> GeneratedReport:
        """Generate a comprehensive weekly report."""
        sections = []

        # Overview
        sections.append(
            ReportSection(
                title="概览",
                content=f"报告生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
                f"本报告涵盖数据分析、趋势预测、异常检测和数据质量维度。",
                level=1,
            )
        )

        # OLAP sections
        if olap_data:
            for name, result in olap_data:
                sections.append(
                    ReportSection(
                        title=name,
                        content=self._format_olap(result),
                    )
                )

        # Forecast sections
        if forecast_data:
            sections.append(
                ReportSection(
                    title="趋势预测",
                    content="",
                    level=1,
                )
            )
            for name, forecast_result in forecast_data:
                sections.append(
                    ReportSection(
                        title=name,
                        content=self._format_forecast(forecast_result),
                    )
                )

        # Anomaly
        if anomaly_data:
            sections.append(
                ReportSection(
                    title="异常检测",
                    content=self._format_anomaly(anomaly_data),
                    level=1,
                )
            )

        # Quality
        if quality_data:
            sections.append(
                ReportSection(
                    title="数据质量",
                    content=self._format_quality(quality_data),
                )
            )

        return self._assemble(title, sections)

    def _format_olap(self, result: OLAPResult) -> str:
        """Format an OLAPResult as Markdown."""
        lines = [
            f"- **指标**: {result.measure}",
            f"- **维度**: {', '.join(result.dimensions)}",
            f"- **聚合**: {result.summary.get('aggregation', 'avg')}",
            f"- **数据量**: {result.rows} 行 × {result.columns} 列",
        ]
        if "comparison" in result.summary:
            comp = result.summary["comparison"]
            emoji = "📈" if comp.get("direction") == "up" else "📉"
            lines.append(
                f"- **对比**: {emoji} {comp.get('baseline')} → {comp.get('target')}: "
                f"{comp.get('delta', 0):.2f} ({comp.get('pct_change', 0):.1f}%)",
            )

        lines.extend(
            [
                "",
                "| " + " | ".join(result.data.columns) + " |",
                "|" + "|".join("---" for _ in result.data.columns) + "|",
            ]
        )

        for _, row in result.data.head(20).iterrows():
            vals = [str(v)[:20] for v in row]
            lines.append("| " + " | ".join(vals) + " |")

        return "\n".join(lines)

    def _format_forecast(self, result: ForecastResult) -> str:
        """Format a ForecastResult as Markdown."""
        lines = [
            f"- **模型**: {result.model_used}",
            f"- **预测期数**: {result.periods}",
            f"- **置信区间**: {result.confidence:.0%}",
            "",
            "| 日期 | 预测值 | 下限 | 上限 |",
            "|------|--------|------|------|",
        ]
        for p in result.predictions[:10]:
            lines.append(
                f"| {p.get('ds', '')} | {p.get('yhat', 0):.2f} | "
                f"{p.get('yhat_lower', 0):.2f} | {p.get('yhat_upper', 0):.2f} |",
            )
        return "\n".join(lines)

    def _format_anomaly(self, report: AnomalyReport) -> str:
        """Format an AnomalyReport as Markdown."""
        if not report.anomalies:
            return "✅ 未发现异常。"
        lines = [
            "| 严重程度 | 指标 | 数值 | 预期值 | 偏差 | 维度 |",
            "|---------|------|------|--------|------|------|",
        ]
        for a in report.anomalies[:20]:
            lines.append(
                f"| {a.severity} | {a.metric} | {a.value:.2f} | "
                f"{a.expected:.2f} | {a.deviation:.2f} | {a.dimension} |",
            )
        if len(report.anomalies) > 20:
            lines.append(f"\n... 还有 {len(report.anomalies) - 20} 条异常")
        return "\n".join(lines)

    @staticmethod
    def _format_quality(report: Any) -> str:
        """Format a quality report as Markdown."""
        score = getattr(report, "score", 0)
        issues = getattr(report, "issues", [])
        lines = [f"**质量评分**: {score:.0f}/100  |  **问题数**: {len(issues)}"]
        for issue in issues[:10]:
            severity = getattr(issue, "severity", "medium")
            desc = getattr(issue, "description", "")
            icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}
            lines.append(f"- {icon.get(severity, '⚪')} {desc}")
        return "\n".join(lines)

    def _assemble(self, title: str, sections: list[ReportSection]) -> GeneratedReport:
        """Assemble sections into a full markdown report."""
        lines = [f"# {title}", f"*Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}*", ""]

        for section in sections:
            heading = "#" * section.level
            lines.append(f"{heading} {section.title}")
            lines.append("")
            lines.append(section.content)
            if section.chart_html:
                lines.append("")
                lines.append(section.chart_html)
            lines.append("")

        md = "\n".join(lines)
        return GeneratedReport(
            title=title,
            sections=sections,
            markdown=md,
            created_at=datetime.now().isoformat(),
        )
