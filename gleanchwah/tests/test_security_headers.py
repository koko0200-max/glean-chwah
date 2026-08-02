"""测试 gleanchwah.enterprise.security_headers — 安全响应头中间件。"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from gleanchwah.enterprise.security_headers import SecurityHeadersMiddleware


@pytest.fixture
def mock_app():
    """创建模拟的 ASGI 应用。"""
    app = AsyncMock()
    return app


@pytest.fixture
async def mock_request():
    """创建模拟请求。"""
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [],
        "query_string": b"",
        "server": ("testserver", 80),
        "client": ("testclient", 50000),
    }
    return Request(scope, receive=AsyncMock())


# ── 初始化 ────────────────────────────────────────────────────────────────


def test_create_middleware_default():
    """测试创建默认安全头中间件。"""
    mw = SecurityHeadersMiddleware(app=MagicMock())
    assert len(mw._headers) > 0
    # 必须的安全头
    assert "X-Content-Type-Options" in mw._headers
    assert "X-Frame-Options" in mw._headers
    assert "Content-Security-Policy" in mw._headers


def test_create_middleware_dev_mode():
    """测试开发模式创建中间件。"""
    mw = SecurityHeadersMiddleware(app=MagicMock(), development=True)
    # 开发模式下 HSTS max-age 为 0
    assert mw._headers["Strict-Transport-Security"] == "max-age=0"


def test_create_middleware_custom_headers():
    """测试自定义安全头覆盖。"""
    custom = {"X-Frame-Options": "SAMEORIGIN"}
    mw = SecurityHeadersMiddleware(app=MagicMock(), headers=custom)
    assert mw._headers["X-Frame-Options"] == "SAMEORIGIN"


# ── 安全头内容检查 ────────────────────────────────────────────────────────


def test_nosniff_header():
    """测试 X-Content-Type-Options 为 nosniff。"""
    mw = SecurityHeadersMiddleware(app=MagicMock())
    assert mw._headers["X-Content-Type-Options"] == "nosniff"


def test_frame_options_deny():
    """测试 X-Frame-Options 为 DENY。"""
    mw = SecurityHeadersMiddleware(app=MagicMock())
    assert mw._headers["X-Frame-Options"] == "DENY"


def test_hsts_includes_subdomains():
    """测试 HSTS 包含 includeSubDomains。"""
    mw = SecurityHeadersMiddleware(app=MagicMock())
    assert "includeSubDomains" in mw._headers["Strict-Transport-Security"]


def test_referrer_policy_strict():
    """测试 Referrer-Policy 为 strict-origin-when-cross-origin。"""
    mw = SecurityHeadersMiddleware(app=MagicMock())
    assert "strict-origin-when-cross-origin" in mw._headers["Referrer-Policy"]


def test_csp_contains_frame_ancestors():
    """测试 CSP 包含 frame-ancestors 指令。"""
    mw = SecurityHeadersMiddleware(app=MagicMock())
    assert "frame-ancestors" in mw._headers["Content-Security-Policy"]


def test_permissions_policy_disables_sensors():
    """测试 Permissions-Policy 禁用了摄像头和麦克风。"""
    mw = SecurityHeadersMiddleware(app=MagicMock())
    assert "camera=()" in mw._headers["Permissions-Policy"]
    assert "microphone=()" in mw._headers["Permissions-Policy"]


def test_xss_protection_enabled():
    """测试 X-XSS-Protection 已启用。"""
    mw = SecurityHeadersMiddleware(app=MagicMock())
    assert "mode=block" in mw._headers["X-XSS-Protection"]
