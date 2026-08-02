"""QualityReport — formatted quality report generator."""

from __future__ import annotations

from gleanchwah.engine.quality.data_quality import QualityReport as QR


def format_quality_report(report: QR) -> str:
    """Format a quality report as a human-readable string."""
    lines = [
        f"## Data Quality Report: {report.table_name}",
        f"**Score**: {report.score:.0f}/100  |  **Rows**: {report.row_count}  |  **Columns**: {report.column_count}",
        f"**Issues**: {report.total_issues}",
        f"**Checked at**: {report.checked_at}",
        "",
    ]
    if report.issues:
        lines.append("### Issues")
        for issue in report.issues:
            icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}
            prefix = icon.get(issue.severity, "⚪")
            line = f"- {prefix} **[{issue.category}]** {issue.description}"
            if issue.affected_rows:
                line += f" ({issue.affected_rows} rows affected)"
            lines.append(line)
    else:
        lines.append("✅ No issues found.")
    return "\n".join(lines)
