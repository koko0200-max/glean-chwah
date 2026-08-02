"""Audit report exporter — PDF and CSV compliance reports.

Reads from the audit logger's SQLite database and produces:
    - CSV: flat export with all fields
    - PDF/Markdown: structured report with summary stats
    - Filterable by date range, user, status, method, path

Usage::

    from gleanchwah.enterprise.audit_export import AuditExporter
    exporter = AuditExporter()

    # CSV
    csv_bytes = exporter.to_csv(start_date="2026-07-01", end_date="2026-07-25")

    # Markdown report
    md = exporter.to_markdown(start_date="2026-07-01")
"""

from __future__ import annotations

import csv
import io
import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_AUDIT_DB = Path("~/.gleanchwah/data/audit.db")


class AuditExporter:
    """Export audit logs to CSV and Markdown reports."""

    def __init__(self, db_path: str | Path = DEFAULT_AUDIT_DB) -> None:
        self._db_path = Path(db_path).expanduser()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _build_where(self, **filters) -> tuple[str, list[Any]]:
        where = []
        params: list[Any] = []

        if filters.get("start_date"):
            where.append("timestamp >= ?")
            params.append(filters["start_date"])
        if filters.get("end_date"):
            where.append("timestamp <= ?")
            params.append(filters["end_date"])
        if filters.get("user"):
            where.append("username = ?")
            params.append(filters["user"])
        if filters.get("method"):
            where.append("method = ?")
            params.append(filters["method"].upper())
        if filters.get("path"):
            where.append("path LIKE ?")
            params.append(f"%{filters['path']}%")
        if filters.get("status"):
            where.append("status = ?")
            params.append(int(filters["status"]))

        clause = f"WHERE {' AND '.join(where)}" if where else ""
        return clause, params

    # ── CSV ─────────────────────────────────────────────────────────────

    def to_csv(self, **filters) -> str:
        """Export audit logs as CSV string."""
        conn = self._connect()
        try:
            clause, params = self._build_where(**filters)
            rows = conn.execute(
                f"SELECT * FROM audit_log {clause} ORDER BY timestamp DESC LIMIT 10000",  # nosec B608 (clause parameterized)
                params,
            ).fetchall()

            out = io.StringIO()
            if rows:
                writer = csv.DictWriter(out, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows([dict(r) for r in rows])

            return out.getvalue()
        finally:
            conn.close()

    def to_csv_bytes(self, **filters) -> bytes:
        return self.to_csv(**filters).encode("utf-8")

    # ── Markdown report ─────────────────────────────────────────────────

    def to_markdown(self, **filters) -> str:
        """Export audit report as Markdown string."""
        conn = self._connect()
        try:
            data = self._query_audit_data(conn, **filters)
            return self._build_markdown(data, filters)
        finally:
            conn.close()

    def _query_audit_data(self, conn: sqlite3.Connection, **filters) -> dict[str, Any]:
        clause, params = self._build_where(**filters)

        total = conn.execute(
            f"SELECT COUNT(*) FROM audit_log {clause}",  # nosec B608 (clause parameterized)
            params,
        ).fetchone()[0]

        statuses = conn.execute(
            f"SELECT status, COUNT(*) as cnt FROM audit_log {clause} GROUP BY status ORDER BY cnt DESC",  # nosec B608 (clause parameterized)
            params,
        ).fetchall()

        top_users = conn.execute(
            f"SELECT username, COUNT(*) as cnt FROM audit_log {clause} GROUP BY username ORDER BY cnt DESC LIMIT 10",  # nosec B608 (clause parameterized)
            params,
        ).fetchall()

        top_paths = conn.execute(
            f"SELECT method, path, COUNT(*) as cnt FROM audit_log {clause} GROUP BY method, path ORDER BY cnt DESC LIMIT 10",  # nosec B608 (clause parameterized)
            params,
        ).fetchall()

        recent = conn.execute(
            f"SELECT * FROM audit_log {clause} ORDER BY timestamp DESC LIMIT 20",  # nosec B608 (clause parameterized)
            params,
        ).fetchall()

        return {
            "total": total,
            "statuses": statuses,
            "top_users": top_users,
            "top_paths": top_paths,
            "recent": recent,
        }

    def _build_markdown(self, data: dict[str, Any], filters: dict[str, Any]) -> str:
        now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        lines = [
            f"# 审计报告 — {now}",
            "",
            f"**过滤条件:** start={filters.get('start_date', '全部')} end={filters.get('end_date', '全部')}",
            "",
            "## 概览",
            f"- 总请求数: **{data['total']}**",
            "",
            "## 状态分布",
        ]
        lines.extend(f"- {s['status']}: {s['cnt']}" for s in data["statuses"])

        lines.extend(["", "## Top 用户"])
        lines.extend(f"- {u['username']}: {u['cnt']} 次" for u in data["top_users"])

        lines.extend(["", "## Top 端点"])
        lines.extend(f"- `{p['method']} {p['path']}`: {p['cnt']} 次" for p in data["top_paths"])

        lines.extend(
            [
                "",
                "## 最近 20 条记录",
                "| 时间 | 用户 | 方法 | 路径 | 状态 | 耗时 |",
                "|------|------|------|------|------|------|",
            ]
        )
        for r in data["recent"]:
            d = dict(r)
            lines.append(
                f"| {d['timestamp'][:19]} | {d.get('username', '-')} | "
                f"`{d.get('method', '-')}` | `{d.get('path', '/')[:50]}` | "
                f"{d.get('status', '-')} | {d.get('duration_ms', 0)}ms |",
            )

        return "\n".join(lines)

    def to_pdf(self, **filters) -> bytes | None:
        """Export as PDF.  Requires weasyprint or reportlab."""
        md = self.to_markdown(**filters)
        try:
            import markdown

            html = markdown.markdown(md)
            try:
                from weasyprint import HTML

                return HTML(string=html).write_pdf()
            except (ImportError, OSError):
                logger.warning("weasyprint unavailable — returning HTML")
                return f"<html><body>{html}</body></html>".encode()
        except ImportError:
            logger.warning("markdown not installed — returning raw MD")
            return md.encode("utf-8")
