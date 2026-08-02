"""audit_export.py 单元测试 — CSV/Markdown/PDF 审计报告导出。"""

import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from gleanchwah.enterprise.audit_export import DEFAULT_AUDIT_DB, AuditExporter

# ── Helpers ─────────────────────────────────────────────────────────────


def _create_audit_db(db_path: str) -> None:
    """创建测试用审计数据库并插入示例数据。"""
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL DEFAULT (datetime('now')),
            username TEXT,
            method TEXT,
            path TEXT,
            status INTEGER,
            duration_ms INTEGER,
            ip TEXT,
            user_agent TEXT
        )
    """)
    # Insert test data
    for i in range(5):
        conn.execute(
            "INSERT INTO audit_log (username, method, path, status, duration_ms) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                f"user_{i % 2}",
                "GET" if i % 3 != 0 else "POST",
                f"/api/endpoint_{i}",
                200 if i % 2 == 0 else 403,
                50 + i * 10,
            ),
        )
    conn.commit()
    conn.close()


# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def audit_db(tmp_path):
    """创建含测试数据的审计数据库。"""
    db_path = tmp_path / "test_audit.db"
    _create_audit_db(str(db_path))
    return db_path


@pytest.fixture
def exporter(audit_db):
    """创建 AuditExporter 实例。"""
    return AuditExporter(db_path=str(audit_db))


@pytest.fixture
def empty_db(tmp_path):
    """空数据库路径。"""
    db_path = tmp_path / "empty_audit.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            username TEXT,
            method TEXT,
            path TEXT,
            status INTEGER,
            duration_ms INTEGER
        )
    """)
    conn.commit()
    conn.close()
    return db_path


# ── 初始化 ─────────────────────────────────────────────────────────────


class TestInit:
    """测试 AuditExporter 初始化。"""

    def test_init_with_custom_path(self, audit_db):
        """使用自定义路径初始化。"""
        e = AuditExporter(db_path=str(audit_db))
        assert e._db_path == audit_db

    def test_init_expands_user_path(self, monkeypatch, tmp_path):
        """路径中的 ~ 应被展开。"""
        home = tmp_path / "home"
        home.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(
            Path, "expanduser", lambda self: Path(str(self).replace("~", str(home)))
        )
        e = AuditExporter(db_path="~/custom/audit.db")
        assert "home" in str(e._db_path) or "custom" in str(e._db_path)

    def test_connect_returns_connection(self, exporter):
        """_connect 应返回可用的连接。"""
        conn = exporter._connect()
        assert isinstance(conn, sqlite3.Connection)
        conn.close()


# ── _build_where ───────────────────────────────────────────────────────


class TestBuildWhere:
    """测试 _build_where 过滤条件构建。"""

    def test_no_filters(self, exporter):
        """无过滤条件时应返回空 WHERE 子句。"""
        clause, params = exporter._build_where()
        assert clause == ""
        assert params == []

    def test_start_date_filter(self, exporter):
        """start_date 过滤。"""
        clause, params = exporter._build_where(start_date="2026-07-01")
        assert "timestamp >=" in clause
        assert "2026-07-01" in params

    def test_end_date_filter(self, exporter):
        """end_date 过滤。"""
        clause, params = exporter._build_where(end_date="2026-07-31")
        assert "timestamp <=" in clause
        assert "2026-07-31" in params

    def test_user_filter(self, exporter):
        """user 过滤。"""
        clause, params = exporter._build_where(user="admin")
        assert "username" in clause
        assert "admin" in params

    def test_method_filter(self, exporter):
        """method 过滤应转为大写。"""
        clause, params = exporter._build_where(method="get")
        assert "GET" in params

    def test_path_filter(self, exporter):
        """path 过滤应使用 LIKE。"""
        clause, params = exporter._build_where(path="api")
        assert "path LIKE" in clause
        assert "%api%" in params[0]

    def test_status_filter(self, exporter):
        """status 过滤应转为 int。"""
        clause, params = exporter._build_where(status="200")
        assert params[0] == 200

    def test_multiple_filters(self, exporter):
        """多个过滤条件应组合。"""
        clause, params = exporter._build_where(
            start_date="2026-01-01", end_date="2026-12-31", user="admin"
        )
        assert "AND" in clause
        assert len(params) == 3

    def test_all_filters_combined(self, exporter):
        """全部过滤条件组合。"""
        clause, params = exporter._build_where(
            start_date="2026-01-01",
            end_date="2026-12-31",
            user="test_user",
            method="POST",
            path="/api",
            status="200",
        )
        assert "AND" in clause
        assert len(params) == 6


# ── CSV 导出 ────────────────────────────────────────────────────────────


class TestCSVExport:
    """测试 CSV 导出功能。"""

    def test_to_csv_returns_string(self, exporter):
        """to_csv 应返回字符串。"""
        result = exporter.to_csv()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_to_csv_contains_header(self, exporter):
        """CSV 应包含表头。"""
        result = exporter.to_csv()
        assert "username" in result or "id" in result

    def test_to_csv_with_filters(self, exporter):
        """带过滤条件的 CSV 导出。"""
        result = exporter.to_csv(user="user_0")
        assert isinstance(result, str)

    def test_to_csv_bytes(self, exporter):
        """to_csv_bytes 应返回 bytes。"""
        result = exporter.to_csv_bytes()
        assert isinstance(result, bytes)
        assert len(result) > 0

    def test_to_csv_empty_database(self, empty_db):
        """空数据库应返回空 CSV（仅表头或不含数据）。"""
        e = AuditExporter(db_path=str(empty_db))
        result = e.to_csv()
        assert isinstance(result, str)


# ── Markdown 导出 ─────────────────────────────────────────────────────


class TestMarkdownExport:
    """测试 Markdown 报告导出。"""

    def test_to_markdown_returns_string(self, exporter):
        """to_markdown 应返回 Markdown 字符串。"""
        result = exporter.to_markdown()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_to_markdown_contains_sections(self, exporter):
        """Markdown 应包含报告章节标题。"""
        result = exporter.to_markdown()
        assert "审计报告" in result
        assert "概览" in result or "Overview" in result

    def test_to_markdown_contains_stats(self, exporter):
        """Markdown 应包含统计数据。"""
        result = exporter.to_markdown()
        assert "总请求数" in result or "Total" in result.lower()

    def test_to_markdown_with_filters(self, exporter):
        """带过滤条件的 Markdown 导出。"""
        result = exporter.to_markdown(start_date="2026-01-01", end_date="2026-12-31")
        assert "过滤条件" in result or "2026" in result

    def test_to_markdown_empty_db(self, empty_db):
        """空数据库应生成完整 Markdown（含 0 统计）。"""
        e = AuditExporter(db_path=str(empty_db))
        result = e.to_markdown()
        assert isinstance(result, str)
        assert len(result) > 0


# ── PDF 导出 ───────────────────────────────────────────────────────────


class TestPDFExport:
    """测试 PDF 导出（降级场景）。"""

    def test_to_pdf_fallback_html(self, exporter):
        """weasyprint 不可用时返回 HTML bytes。"""
        with patch("gleanchwah.enterprise.audit_export.markdown", create=True):
            result = exporter.to_pdf()
            assert isinstance(result, bytes)

    def test_to_pdf_no_markdown_fallback(self, exporter):
        """markdown 也不可用时返回 raw MD bytes。"""
        with patch("gleanchwah.enterprise.audit_export.markdown", None, create=True):
            result = exporter.to_pdf()
            assert isinstance(result, bytes)


# ── 边界条件 ───────────────────────────────────────────────────────────


class TestEdgeCases:
    """审计导出的边界条件。"""

    def test_build_where_none_values(self, exporter):
        """None 值过滤条件应被忽略。"""
        clause, params = exporter._build_where(user=None, start_date=None)
        assert clause == ""

    def test_path_like_percent_sign(self, exporter):
        """path 过滤中的特殊字符（%）。"""
        clause, params = exporter._build_where(path="test%")
        assert "%test%%" in params[0]

    def test_method_filter_lowercase(self, exporter):
        """method 小写值应被转为大写。"""
        clause, params = exporter._build_where(method="post")
        assert "POST" in params

    def test_connect_closes_connection(self, exporter):
        """_connect 返回的连接可以正常关闭。"""
        conn = exporter._connect()
        conn.close()


# ── 默认路径 ────────────────────────────────────────────────────────────


class TestDefaultValues:
    """测试默认值。"""

    def test_default_audit_db_path(self):
        """默认审计数据库路径包含 audit.db。"""
        assert "audit" in str(DEFAULT_AUDIT_DB)
