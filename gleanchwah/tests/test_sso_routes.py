"""sso_routes.py 单元测试 — SSO FastAPI 端点。"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from fastapi.responses import RedirectResponse

# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def mock_sso_manager():
    """模拟 SSOManager。"""
    sso = MagicMock()
    sso.registered_providers = ["wecom", "google"]
    sso.authorize_url.return_value = "https://provider.com/oauth?client_id=x"
    sso.callback = AsyncMock(
        return_value={
            "sub": "user_001",
            "name": "Test User",
            "email": "test@example.com",
            "provider": "google",
        }
    )
    sso._providers = {"google": MagicMock(), "feishu": MagicMock()}
    sso.register = MagicMock()
    return sso


@pytest.fixture
def mock_jwt_manager():
    """模拟 JWTManager。"""
    jwt = MagicMock()
    jwt.create_access_token.return_value = "access_token_abc123"
    jwt.create_refresh_token.return_value = "refresh_token_xyz789"
    return jwt


@pytest.fixture
def mock_require_permission():
    """模拟 require_permission 依赖。"""

    async def _dep():
        return "admin_user"

    return _dep


@pytest.fixture(autouse=True)
def reset_module_globals():
    """每次测试前重置模块全局变量。"""
    import gleanchwah.enterprise.sso_routes as sr_mod

    sr_mod._sso_manager = None
    sr_mod._jwt_manager = None
    sr_mod._ui_base_url = "http://localhost:5173"
    yield
    sr_mod._sso_manager = None
    sr_mod._jwt_manager = None
    sr_mod._ui_base_url = "http://localhost:5173"


# ── 初始化 ─────────────────────────────────────────────────────────────


class TestInit:
    """测试 SSO 路由初始化。"""

    def test_init_sso_routes_sets_globals(self, mock_sso_manager, mock_jwt_manager):
        """init_sso_routes 应设置模块级全局变量。"""
        from gleanchwah.enterprise.sso_routes import init_sso_routes

        init_sso_routes(mock_sso_manager, mock_jwt_manager, "https://app.example.com")
        import gleanchwah.enterprise.sso_routes as sr_mod

        assert sr_mod._sso_manager is mock_sso_manager
        assert sr_mod._jwt_manager is mock_jwt_manager
        assert sr_mod._ui_base_url == "https://app.example.com"

    def test_init_sso_routes_strips_trailing_slash(self, mock_sso_manager, mock_jwt_manager):
        """UI base URL 尾部斜杠应被去除。"""
        from gleanchwah.enterprise.sso_routes import init_sso_routes

        init_sso_routes(mock_sso_manager, mock_jwt_manager, "https://app.example.com/")
        import gleanchwah.enterprise.sso_routes as sr_mod

        assert sr_mod._ui_base_url == "https://app.example.com"

    def test_get_sso_not_initialized_raises(self):
        """未初始化时 _get_sso 抛 503。"""
        from gleanchwah.enterprise.sso_routes import _get_sso

        with pytest.raises(HTTPException) as exc:
            _get_sso()
        assert exc.value.status_code == 503

    def test_get_jwt_not_initialized_raises(self):
        """未初始化时 _get_jwt 抛 503。"""
        from gleanchwah.enterprise.sso_routes import _get_jwt

        with pytest.raises(HTTPException) as exc:
            _get_jwt()
        assert exc.value.status_code == 503


# ── GET /providers ────────────────────────────────────────────────────


class TestListProviders:
    """测试获取已注册提供商列表。"""

    @pytest.mark.asyncio
    async def test_list_providers_returns_list(self, mock_sso_manager, mock_jwt_manager):
        """应返回已注册 provider 列表。"""
        from gleanchwah.enterprise.sso_routes import init_sso_routes, list_providers

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        result = await list_providers()
        assert result.providers == ["wecom", "google"]
        assert result.configured is True

    @pytest.mark.asyncio
    async def test_list_providers_not_configured(self):
        """未初始化时抛 503。"""
        from gleanchwah.enterprise.sso_routes import list_providers

        with pytest.raises(HTTPException):
            await list_providers()


# ── GET /authorize/{provider} ────────────────────────────────────────


class TestAuthorize:
    """测试授权重定向。"""

    @pytest.mark.asyncio
    async def test_authorize_returns_redirect(self, mock_sso_manager, mock_jwt_manager):
        """应返回 302 重定向。"""
        from gleanchwah.enterprise.sso_routes import authorize, init_sso_routes

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        result = await authorize("wecom")
        assert isinstance(result, RedirectResponse)
        assert result.status_code == 302

    @pytest.mark.asyncio
    async def test_authorize_unregistered_provider(self, mock_sso_manager, mock_jwt_manager):
        """未注册的 provider 返回 404。"""
        from gleanchwah.enterprise.sso_routes import authorize, init_sso_routes

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        with pytest.raises(HTTPException) as exc:
            await authorize("unknown_provider")
        assert exc.value.status_code == 404


# ── GET /callback/{provider} ─────────────────────────────────────────


class TestCallback:
    """测试 OAuth callback 处理。"""

    @pytest.mark.asyncio
    async def test_callback_returns_redirect_with_token(self, mock_sso_manager, mock_jwt_manager):
        """成功 callback 应返回含 token 的重定向。"""
        from gleanchwah.enterprise.sso_routes import callback, init_sso_routes

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        result = await callback("google", code="auth_code_123")
        assert isinstance(result, RedirectResponse)
        assert result.status_code == 302
        assert "access_token=access_token_abc123" in result.headers["location"]

    @pytest.mark.asyncio
    async def test_callback_unregistered_provider(self, mock_sso_manager, mock_jwt_manager):
        """未注册 provider callback 返回 404。"""
        from gleanchwah.enterprise.sso_routes import callback, init_sso_routes

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        with pytest.raises(HTTPException) as exc:
            await callback("microsoft", code="test")
        assert exc.value.status_code == 404

    @pytest.mark.asyncio
    async def test_callback_sso_error_returns_400(self, mock_sso_manager, mock_jwt_manager):
        """SSO callback 失败返回 400。"""
        mock_sso_manager.callback = AsyncMock(side_effect=ValueError("Invalid state"))
        from gleanchwah.enterprise.sso_routes import callback, init_sso_routes

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        with pytest.raises(HTTPException) as exc:
            await callback("google", code="bad_code")
        assert exc.value.status_code == 400


# ── POST /register ────────────────────────────────────────────────────


class TestRegisterProvider:
    """测试注册新 provider。"""

    @pytest.mark.asyncio
    async def test_register_provider_success(
        self, mock_sso_manager, mock_jwt_manager, mock_require_permission
    ):
        """注册成功返回 201 状态。"""
        from gleanchwah.enterprise.sso_routes import (
            ProviderRegisterRequest,
            init_sso_routes,
            register_provider,
        )

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        req = ProviderRegisterRequest(
            provider="feishu",
            client_id="fs_id",
            client_secret="fs_secret",
            redirect_uri="https://cb",
        )
        result = await register_provider(req, user=await mock_require_permission())
        assert result["status"] == "registered"
        assert result["provider"] == "feishu"

    @pytest.mark.asyncio
    async def test_register_invalid_provider(
        self, mock_sso_manager, mock_jwt_manager, mock_require_permission
    ):
        """无效 provider 名称返回 400。"""
        mock_sso_manager.register.side_effect = ValueError("Unknown provider: bad")
        from gleanchwah.enterprise.sso_routes import (
            ProviderRegisterRequest,
            init_sso_routes,
            register_provider,
        )

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        req = ProviderRegisterRequest(provider="bad_provider", client_id="id", client_secret="sec")
        with pytest.raises(HTTPException) as exc:
            await register_provider(req, user=await mock_require_permission())
        assert exc.value.status_code == 400


# ── DELETE /providers/{provider} ─────────────────────────────────────


class TestUnregisterProvider:
    """测试移除 provider。"""

    @pytest.mark.asyncio
    async def test_unregister_existing_provider(
        self, mock_sso_manager, mock_jwt_manager, mock_require_permission
    ):
        """移除已存在的 provider 返回 204。"""
        from gleanchwah.enterprise.sso_routes import init_sso_routes, unregister_provider

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        await unregister_provider("google", user=await mock_require_permission())
        assert "google" not in mock_sso_manager._providers

    @pytest.mark.asyncio
    async def test_unregister_nonexistent_provider(
        self, mock_sso_manager, mock_jwt_manager, mock_require_permission
    ):
        """移除不存在的 provider 返回 404。"""
        from gleanchwah.enterprise.sso_routes import init_sso_routes, unregister_provider

        init_sso_routes(mock_sso_manager, mock_jwt_manager)
        with pytest.raises(HTTPException) as exc:
            await unregister_provider("nonexistent", user=await mock_require_permission())
        assert exc.value.status_code == 404


# ── 模型验证 ──────────────────────────────────────────────────────────


class TestModels:
    """测试 Pydantic 模型。"""

    def test_provider_register_request_validation(self):
        """ProviderRegisterRequest 字段验证。"""
        from gleanchwah.enterprise.sso_routes import ProviderRegisterRequest

        req = ProviderRegisterRequest(
            provider="google", client_id="cid", client_secret="csec", redirect_uri="https://cb"
        )
        assert req.provider == "google"
        assert req.client_id == "cid"
        assert req.client_secret == "csec"

    def test_provider_register_request_empty_fields(self):
        """空字段应触发验证错误。"""
        from pydantic import ValidationError

        from gleanchwah.enterprise.sso_routes import ProviderRegisterRequest

        with pytest.raises(ValidationError):
            ProviderRegisterRequest(provider="", client_id="x", client_secret="y")

    def test_sso_providers_response(self):
        """SSOProvidersResponse 模型。"""
        from gleanchwah.enterprise.sso_routes import SSOProvidersResponse

        resp = SSOProvidersResponse(providers=["wecom"], configured=True)
        assert resp.providers == ["wecom"]
        assert resp.configured is True
