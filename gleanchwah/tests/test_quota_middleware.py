"""quota_middleware.py 单元测试 — LLM 配额中间件。"""

from unittest.mock import MagicMock

import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse

from gleanchwah.enterprise.quota_middleware import _LLM_PATHS, _MIN_TOKENS_PER_CALL, QuotaMiddleware

# ── Helpers ───────────────────────────────────────────────────────────


def _make_request(method: str = "GET", path: str = "/api/test", org_id: int = 1) -> MagicMock:
    """构造模拟的 Starlette Request。"""
    req = MagicMock(spec=Request)
    req.method = method
    req.url.path = path
    req.state.org_id = org_id
    return req


def _make_mock_app():
    """构造模拟的 ASGI app（call_next）。"""

    async def mock_app(request):
        return JSONResponse({"status": "ok"})

    return mock_app


# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_billing():
    """模拟 BillingManager — 默认额度充足。"""
    bm = MagicMock()
    bm.check_quota.return_value = True
    bm.get_quota.return_value = {
        "used": 1000,
        "limit": 100000,
        "remaining": 99000,
        "percent": 1.0,
    }
    return bm


@pytest.fixture
def middleware(mock_billing):
    """创建启用的 QuotaMiddleware。"""
    return QuotaMiddleware(app=_make_mock_app(), billing_manager=mock_billing)


# ── 初始化 ─────────────────────────────────────────────────────────────


class TestInit:
    """测试中间件初始化。"""

    def test_init_enabled_by_default(self, mock_billing):
        """默认启用。"""
        mw = QuotaMiddleware(app=_make_mock_app(), billing_manager=mock_billing)
        assert mw._enabled is True

    def test_init_disabled(self, mock_billing):
        """可配置为禁用。"""
        mw = QuotaMiddleware(app=_make_mock_app(), billing_manager=mock_billing, enabled=False)
        assert mw._enabled is False

    def test_init_custom_min_tokens(self, mock_billing):
        """自定义最小 token 阈值。"""
        mw = QuotaMiddleware(
            app=_make_mock_app(), billing_manager=mock_billing, min_tokens_per_call=200
        )
        assert mw._min_tokens == 200

    def test_default_min_tokens(self, mock_billing):
        """默认最小 token 阈值。"""
        mw = QuotaMiddleware(app=_make_mock_app(), billing_manager=mock_billing)
        assert mw._min_tokens == _MIN_TOKENS_PER_CALL


# ── _is_llm_call ──────────────────────────────────────────────────────


class TestIsLLMCall:
    """测试 _is_llm_call 方法。"""

    def test_post_chat_is_llm_call(self, middleware):
        """POST /api/chat 应被识别为 LLM 调用。"""
        assert middleware._is_llm_call("POST", "/api/chat") is True

    def test_post_agents_chat_is_llm_call(self, middleware):
        """POST /api/agents/{id}/chat 应被识别为 LLM 调用。"""
        assert middleware._is_llm_call("POST", "/api/agents/general/chat") is True

    def test_get_chat_is_not_llm_call(self, middleware):
        """GET /api/chat 不应被识别为 LLM 调用。"""
        assert middleware._is_llm_call("GET", "/api/chat") is False

    def test_post_non_chat_is_not_llm_call(self, middleware):
        """POST 非 chat 路径不应被识别。"""
        assert middleware._is_llm_call("POST", "/api/users") is False

    def test_post_agents_non_chat(self, middleware):
        """POST /api/agents/ 但非 chat 路径。"""
        assert middleware._is_llm_call("POST", "/api/agents/general/status") is False

    def test_put_chat_is_not_llm_call(self, middleware):
        """PUT /api/chat 不应被识别。"""
        assert middleware._is_llm_call("PUT", "/api/chat") is False

    def test_patch_chat_is_not_llm_call(self, middleware):
        """PATCH /api/chat 不应被识别。"""
        assert middleware._is_llm_call("PATCH", "/api/chat") is False


# ── _get_org_id ───────────────────────────────────────────────────────


class TestGetOrgId:
    """测试 _get_org_id 方法。"""

    def test_get_org_id_from_state(self, middleware):
        """从 request.state.org_id 获取。"""
        req = _make_request(org_id=5)
        assert middleware._get_org_id(req) == 5

    def test_get_org_id_defaults_to_1(self, middleware):
        """无 org_id 时默认返回 1。"""
        req = MagicMock(spec=Request)
        del req.state.org_id  # 触发 getattr 返回默认值
        result = middleware._get_org_id(req)
        assert result == 1


# ── dispatch ──────────────────────────────────────────────────────────


class TestDispatch:
    """测试 dispatch 中间件方法。"""

    @pytest.mark.asyncio
    async def test_dispatch_non_llm_call_passes_through(self, middleware):
        """非 LLM 调用应直接放行。"""
        req = _make_request("GET", "/api/health")
        result = await middleware.dispatch(req, _make_mock_app())
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_dispatch_disabled_passes_all(self, mock_billing):
        """禁用模式下所有请求放行。"""
        mw = QuotaMiddleware(app=_make_mock_app(), billing_manager=mock_billing, enabled=False)
        req = _make_request("POST", "/api/chat")
        result = await mw.dispatch(req, _make_mock_app())
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_dispatch_quota_sufficient(self, middleware, mock_billing):
        """额度充足时放行。"""
        mock_billing.check_quota.return_value = True
        req = _make_request("POST", "/api/chat")
        result = await middleware.dispatch(req, _make_mock_app())
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_dispatch_quota_exhausted_returns_429(self, middleware, mock_billing):
        """额度不足时返回 429。"""
        mock_billing.check_quota.return_value = False
        req = _make_request("POST", "/api/chat", org_id=1)
        result = await middleware.dispatch(req, _make_mock_app())
        assert result.status_code == 429

    @pytest.mark.asyncio
    async def test_dispatch_quota_exhausted_has_retry_after(self, middleware, mock_billing):
        """429 响应应包含 Retry-After 头。"""
        mock_billing.check_quota.return_value = False
        req = _make_request("POST", "/api/chat", org_id=1)
        result = await middleware.dispatch(req, _make_mock_app())
        assert result.headers.get("Retry-After") is not None

    @pytest.mark.asyncio
    async def test_dispatch_quota_check_exception_fail_open(self, middleware, mock_billing):
        """配额检查异常时应 fail open（放行）。"""
        mock_billing.check_quota.side_effect = Exception("DB error")
        req = _make_request("POST", "/api/chat")
        result = await middleware.dispatch(req, _make_mock_app())
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_dispatch_llm_agents_path(self, middleware, mock_billing):
        """/api/agents/ 下的 chat 路径。"""
        mock_billing.check_quota.return_value = True
        req = _make_request("POST", "/api/agents/specialist/chat")
        result = await middleware.dispatch(req, _make_mock_app())
        assert result.status_code == 200


# ── 常量验证 ──────────────────────────────────────────────────────────


class TestConstants:
    """测试模块常量。"""

    def test_llm_paths_contains_expected(self):
        """_LLM_PATHS 应包含预期的路径前缀。"""
        assert "/api/chat" in _LLM_PATHS
        assert "/api/agents/" in _LLM_PATHS

    def test_min_tokens_per_call_positive(self):
        """_MIN_TOKENS_PER_CALL 应为正数。"""
        assert _MIN_TOKENS_PER_CALL > 0
