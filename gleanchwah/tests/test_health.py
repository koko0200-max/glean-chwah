"""测试 gleanchwah.enterprise.health — 健康检查和就绪探针。"""

from __future__ import annotations

from gleanchwah.enterprise.health import (
    HealthResponse,
    ReadinessResponse,
    _check_disk_space,
    _check_llm,
    _check_sqlite,
)

# ── HealthResponse ─────────────────────────────────────────────────────────


def test_health_response():
    """测试 HealthResponse 模型。"""
    resp = HealthResponse(status="ok", uptime_seconds=3600.0, version="1.0.0")
    assert resp.status == "ok"
    assert resp.uptime_seconds == 3600.0


# ── ReadinessResponse ──────────────────────────────────────────────────────


def test_readiness_response_ready():
    """测试就绪响应 - 全部就绪。"""
    resp = ReadinessResponse(
        ready=True,
        checks={"db": {"status": "ok"}, "llm": {"status": "ok"}},
    )
    assert resp.ready is True
    assert len(resp.checks) == 2


def test_readiness_response_not_ready():
    """测试就绪响应 - 未就绪。"""
    resp = ReadinessResponse(
        ready=False,
        checks={"db": {"status": "fail", "error": "connection refused"}},
    )
    assert resp.ready is False


# ── _check_sqlite ──────────────────────────────────────────────────────────


def test_check_sqlite_db_not_exists(tmp_path):
    """测试检查不存在的数据库。"""
    db_path = tmp_path / "nonexistent.db"
    result = _check_sqlite(db_path)
    assert result["status"] == "skip"
    assert "not created" in result["reason"]


def test_check_sqlite_db_ok(tmp_path):
    """测试检查正常数据库。"""
    import sqlite3

    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE t (id INTEGER)")
    conn.commit()
    conn.close()

    result = _check_sqlite(db_path)
    assert result["status"] == "ok"


def test_check_sqlite_invalid_path():
    """测试检查无效路径。"""
    result = _check_sqlite("/nonexistent/path/db.sqlite")
    assert result["status"] in ("skip", "fail")


# ── _check_llm ─────────────────────────────────────────────────────────────


def test_check_llm_no_key(monkeypatch):
    """测试没有 API Key 时返回 warn。"""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    result = _check_llm()
    assert result["status"] == "warn"


def test_check_llm_with_key(monkeypatch):
    """测试有 API Key 时返回 ok。"""
    monkeypatch.setenv("LLM_API_KEY", "sk-test-123")
    result = _check_llm()
    assert result["status"] == "ok"


def test_check_llm_deepseek_key(monkeypatch):
    """测试用 DEEPSEEK_API_KEY 检测。"""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-deepseek-test")
    result = _check_llm()
    assert result["status"] == "ok"


# ── _check_disk_space ──────────────────────────────────────────────────────


def test_check_disk_space():
    """测试磁盘空间检查（返回 ok 或 warn）。"""
    result = _check_disk_space()
    assert result["status"] in ("ok", "warn")


# ── setup_health_routes ────────────────────────────────────────────────────


def test_setup_health_routes():
    """测试注册健康检查路由。"""
    from fastapi import FastAPI

    from gleanchwah.enterprise.health import setup_health_routes

    app = FastAPI()
    setup_health_routes(app)

    # 检查路由是否注册
    routes = [r.path for r in app.routes]
    assert "/api/health" in routes
    assert "/api/ready" in routes
    assert "/api/health/full" in routes
