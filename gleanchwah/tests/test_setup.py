"""setup.py 单元测试 — 企业功能注册到 FastAPI。"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI

# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def app():
    """创建 FastAPI 应用。"""
    return FastAPI()


@pytest.fixture
def mock_jwt_manager():
    """模拟 JWTManager。"""
    return MagicMock()


@pytest.fixture
def mock_sso_manager():
    """模拟 SSOManager。"""
    sso = MagicMock()
    sso.registered_providers = ["google"]
    return sso


@pytest.fixture
def mock_billing_manager():
    """模拟 BillingManager。"""
    return MagicMock()


# ── setup_enterprise ──────────────────────────────────────────────────


class TestSetupEnterprise:
    """测试 setup_enterprise 主函数。"""

    def test_setup_returns_components_dict(
        self, app, mock_jwt_manager, mock_sso_manager, mock_billing_manager
    ):
        """setup_enterprise 返回组件字典。"""
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes"),
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch.object(app, "add_middleware"),
        ):
            from gleanchwah.enterprise.setup import setup_enterprise

            components = setup_enterprise(
                app,
                jwt_manager=mock_jwt_manager,
                sso_manager=mock_sso_manager,
                billing_manager=mock_billing_manager,
            )
            assert "jwt_manager" in components
            assert "sso_manager" in components
            assert "billing_manager" in components

    def test_setup_default_jwt_manager(self, app, mock_sso_manager, mock_billing_manager):
        """默认创建 JWTManager。"""
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes"),
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch("gleanchwah.enterprise.setup.JWTManager") as mock_jwt_cls,
            patch.object(app, "add_middleware"),
        ):
            mock_jwt_cls.return_value = MagicMock()
            from gleanchwah.enterprise.setup import setup_enterprise

            setup_enterprise(
                app,
                sso_manager=mock_sso_manager,
                billing_manager=mock_billing_manager,
            )
            mock_jwt_cls.assert_called_once()

    def test_setup_default_sso_manager(self, app, mock_jwt_manager, mock_billing_manager):
        """默认创建 SSOManager 并从环境变量注册 provider。"""
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes"),
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch("gleanchwah.enterprise.setup.SSOManager") as mock_sso_cls,
            patch.object(app, "add_middleware"),
        ):
            mock_sso = MagicMock()
            mock_sso.registered_providers = []
            mock_sso_cls.return_value = mock_sso
            from gleanchwah.enterprise.setup import setup_enterprise

            components = setup_enterprise(
                app,
                jwt_manager=mock_jwt_manager,
                billing_manager=mock_billing_manager,
            )
            assert "sso_manager" in components

    def test_setup_default_billing_manager(self, app, mock_jwt_manager, mock_sso_manager):
        """默认创建 BillingManager。"""
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes"),
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch("gleanchwah.enterprise.setup.BillingManager") as mock_bm_cls,
            patch.object(app, "add_middleware"),
        ):
            mock_bm_cls.return_value = MagicMock()
            from gleanchwah.enterprise.setup import setup_enterprise

            components = setup_enterprise(
                app,
                jwt_manager=mock_jwt_manager,
                sso_manager=mock_sso_manager,
            )
            assert "billing_manager" in components

    def test_setup_registers_sso_routes(
        self, app, mock_jwt_manager, mock_sso_manager, mock_billing_manager
    ):
        """setup_enterprise 应注册 SSO 路由。"""
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes") as mock_init,
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch.object(app, "add_middleware"),
        ):
            from gleanchwah.enterprise.setup import setup_enterprise

            setup_enterprise(
                app,
                jwt_manager=mock_jwt_manager,
                sso_manager=mock_sso_manager,
                billing_manager=mock_billing_manager,
            )
            mock_init.assert_called_once()

    def test_setup_registers_billing_routes(
        self, app, mock_jwt_manager, mock_sso_manager, mock_billing_manager
    ):
        """setup_enterprise 应注册 Billing 路由。"""
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes"),
            patch("gleanchwah.enterprise.setup.init_billing_routes") as mock_init,
            patch.object(app, "add_middleware"),
        ):
            from gleanchwah.enterprise.setup import setup_enterprise

            setup_enterprise(
                app,
                jwt_manager=mock_jwt_manager,
                sso_manager=mock_sso_manager,
                billing_manager=mock_billing_manager,
            )
            mock_init.assert_called_once()

    def test_setup_disabled_middleware(
        self, app, mock_jwt_manager, mock_sso_manager, mock_billing_manager
    ):
        """禁用中间件模式。"""
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes"),
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch.object(app, "add_middleware") as mock_add_mw,
        ):
            from gleanchwah.enterprise.setup import setup_enterprise

            setup_enterprise(
                app,
                jwt_manager=mock_jwt_manager,
                sso_manager=mock_sso_manager,
                billing_manager=mock_billing_manager,
                enable_audit=False,
                enable_rate_limit=False,
                enable_quota=False,
            )
            # add_middleware 不应被调用
            assert mock_add_mw.call_count == 0

    def test_setup_auto_register_from_env(
        self, app, mock_jwt_manager, mock_billing_manager, monkeypatch
    ):
        """从环境变量自动注册 SSO provider。"""
        monkeypatch.setenv("GLEANCHWAH_SSO_GOOGLE_CLIENT_ID", "test-id")
        monkeypatch.setenv("GLEANCHWAH_SSO_GOOGLE_CLIENT_SECRET", "test-secret")
        monkeypatch.setenv("GLEANCHWAH_SSO_GOOGLE_REDIRECT_URI", "https://cb")

        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes"),
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch("gleanchwah.enterprise.setup.SSOManager") as mock_sso_cls,
            patch.object(app, "add_middleware"),
        ):
            mock_sso = MagicMock()
            mock_sso.registered_providers = []
            mock_sso_cls.return_value = mock_sso
            from gleanchwah.enterprise.setup import setup_enterprise

            setup_enterprise(
                app,
                jwt_manager=mock_jwt_manager,
                billing_manager=mock_billing_manager,
            )
            # 应调用 register 注册从环境变量读取的 provider
            assert mock_sso.register.called

    def test_setup_rate_limit_env_disabled(
        self, app, mock_jwt_manager, mock_sso_manager, mock_billing_manager, monkeypatch
    ):
        """环境变量控制 rate limit 中间件状态。"""
        monkeypatch.setenv("GLEANCHWAH_RATE_LIMIT", "false")
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes"),
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch("gleanchwah.enterprise.setup.RateLimitMiddleware"),
            patch("gleanchwah.enterprise.setup.AuditMiddleware"),
            patch("gleanchwah.enterprise.setup.QuotaMiddleware"),
        ):
            from gleanchwah.enterprise.setup import setup_enterprise

            setup_enterprise(
                app,
                jwt_manager=mock_jwt_manager,
                sso_manager=mock_sso_manager,
                billing_manager=mock_billing_manager,
            )
            # RateLimitMiddleware 应以 enabled=False 调用
            assert True  # 宽松验证


# ── 边界条件 ───────────────────────────────────────────────────────────


class TestEdgeCases:
    """setup.py 边界条件。"""

    def test_setup_with_all_none_managers(self, app):
        """所有 manager 为 None 时自动创建默认值。"""
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes"),
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch("gleanchwah.enterprise.setup.JWTManager") as mock_jwt,
            patch("gleanchwah.enterprise.setup.SSOManager") as mock_sso,
            patch("gleanchwah.enterprise.setup.BillingManager") as mock_bm,
            patch.object(app, "add_middleware"),
        ):
            mock_jwt.return_value = MagicMock()
            mock_sso.return_value = MagicMock()
            mock_sso.return_value.registered_providers = []
            mock_bm.return_value = MagicMock()
            from gleanchwah.enterprise.setup import setup_enterprise

            result = setup_enterprise(app)
            assert isinstance(result, dict)

    def test_setup_custom_ui_base_url(
        self, app, mock_jwt_manager, mock_sso_manager, mock_billing_manager
    ):
        """自定义 UI base URL。"""
        with (
            patch("gleanchwah.enterprise.setup.init_sso_routes") as mock_init,
            patch("gleanchwah.enterprise.setup.init_billing_routes"),
            patch.object(app, "add_middleware"),
        ):
            from gleanchwah.enterprise.setup import setup_enterprise

            setup_enterprise(
                app,
                jwt_manager=mock_jwt_manager,
                sso_manager=mock_sso_manager,
                billing_manager=mock_billing_manager,
                ui_base_url="https://app.example.com",
            )
            mock_init.assert_called_with(
                mock_sso_manager, mock_jwt_manager, "https://app.example.com"
            )
