"""SSO integration tests — mock-mode end-to-end SSO flow."""

from __future__ import annotations

import os
import tempfile
from datetime import UTC
from pathlib import Path

import pytest


@pytest.fixture
def sso_mock_env():
    """Enable SSO mock mode for testing (dual-guard: env var + process flag)."""
    from gleanchwah.enterprise import sso as sso_mod

    old = os.environ.get("GLEANCHWAH_SSO_MOCK")
    os.environ["GLEANCHWAH_SSO_MOCK"] = "1"
    sso_mod.enable_sso_mock()
    yield
    if old is not None:
        os.environ["GLEANCHWAH_SSO_MOCK"] = old
    else:
        os.environ.pop("GLEANCHWAH_SSO_MOCK", None)
    sso_mod.disable_sso_mock()


@pytest.fixture
def sso_real_env():
    """Ensure SSO mock mode is OFF."""
    from gleanchwah.enterprise import sso as sso_mod

    old = os.environ.get("GLEANCHWAH_SSO_MOCK")
    os.environ.pop("GLEANCHWAH_SSO_MOCK", None)
    sso_mod.disable_sso_mock()
    yield
    if old is not None:
        os.environ["GLEANCHWAH_SSO_MOCK"] = old


class TestSSOManager:
    """Test SSOManager provider registration and URL generation."""

    def test_register_wecom(self):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "wecom",
            client_id="wx123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )
        assert "wecom" in sso.registered_providers

    def test_register_all_providers(self):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        for p in ["wecom", "feishu", "google", "microsoft"]:
            sso.register(
                p,
                client_id=f"{p}_id",
                client_secret="secret",
                redirect_uri="https://app.example.com/cb",
            )
        assert len(sso.registered_providers) == 4

    def test_register_unknown_provider(self):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        with pytest.raises(ValueError, match="Unknown provider"):
            sso.register("github", client_id="x", client_secret="y")

    def test_authorize_url_wecom(self):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "wecom",
            client_id="wx123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )
        url = sso.authorize_url("wecom")
        assert "open.weixin.qq.com" in url
        assert "client_id=wx123" in url
        assert "#wechat_redirect" in url

    def test_authorize_url_google(self):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "google",
            client_id="g123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )
        url = sso.authorize_url("google")
        assert "accounts.google.com" in url
        assert "client_id=g123" in url
        assert "openid" in url

    def test_authorize_url_microsoft(self):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "microsoft",
            client_id="ms123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )
        url = sso.authorize_url("microsoft")
        assert "login.microsoftonline.com" in url

    def test_authorize_url_feishu(self):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "feishu",
            client_id="fs123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )
        url = sso.authorize_url("feishu")
        assert "open.feishu.cn" in url

    def test_authorize_unregistered_provider(self):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        with pytest.raises(ValueError, match="not registered"):
            sso.authorize_url("wecom")


class TestSSOMockCallback:
    """Test SSO callback flow in mock mode."""

    @pytest.mark.asyncio
    async def test_mock_callback_wecom(self, sso_mock_env):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "wecom",
            client_id="wx123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )

        user_info = await sso.callback("wecom", code="mock_code")
        assert user_info["sub"] == "wecom_openid_001"
        assert user_info["provider"] == "wecom"
        assert "name" in user_info
        assert "email" in user_info

    @pytest.mark.asyncio
    async def test_mock_callback_google(self, sso_mock_env):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "google",
            client_id="g123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )

        user_info = await sso.callback("google", code="mock_code")
        assert user_info["sub"] == "google_sub_001"
        assert user_info["provider"] == "google"

    @pytest.mark.asyncio
    async def test_mock_callback_empty_code(self, sso_mock_env):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "wecom",
            client_id="wx123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )

        # In mock mode, wecom still goes through _exchange_code → _mock_exchange_code
        # which returns None for empty code → "Failed to exchange code for wecom"
        with pytest.raises(ValueError, match="Failed to exchange"):
            await sso.callback("wecom", code="")

    @pytest.mark.asyncio
    async def test_mock_callback_all_providers(self, sso_mock_env):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        for p in ["wecom", "feishu", "google", "microsoft"]:
            sso.register(
                p,
                client_id=f"{p}_id",
                client_secret="secret",
                redirect_uri="https://app.example.com/cb",
            )

        for p in ["wecom", "feishu", "google", "microsoft"]:
            user_info = await sso.callback(p, code="mock_code")
            assert user_info["provider"] == p
            assert user_info["sub"]

    @pytest.mark.asyncio
    async def test_callback_unregistered_provider(self, sso_mock_env):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        with pytest.raises(ValueError, match="not registered"):
            await sso.callback("wecom", code="mock_code")


class TestSSOStateValidation:
    """Test OAuth state parameter validation."""

    @pytest.mark.asyncio
    async def test_state_validation_passes(self, sso_mock_env):
        from gleanchwah.enterprise.sso import SSOManager, _gen_state

        sso = SSOManager()
        sso.register(
            "wecom",
            client_id="wx123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )

        state = _gen_state("wecom")
        user_info = await sso.callback("wecom", code="mock_code", state=state)
        assert user_info["provider"] == "wecom"

    @pytest.mark.asyncio
    async def test_state_validation_rejects_invalid(self, sso_mock_env):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "wecom",
            client_id="wx123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )

        with pytest.raises(ValueError, match="Invalid or expired state"):
            await sso.callback("wecom", code="mock_code", state="invalid_state")


class TestSSOAutoProvisioning:
    """Test automatic user provisioning on SSO login."""

    @pytest.mark.asyncio
    async def test_auto_provision_new_user(self, sso_mock_env):
        from gleanchwah.enterprise.sso import SSOManager

        class MockUserManager:
            def __init__(self):
                self.users = {}

            def get_by_email(self, email):
                return self.users.get(email)

            def register(self, email, password, name, org_id):
                self.users[email] = {"email": email, "name": name, "org_id": org_id}
                return self.users[email]

        um = MockUserManager()
        sso = SSOManager()
        sso._user_manager = um
        sso.register(
            "wecom",
            client_id="wx123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )

        await sso.callback("wecom", code="mock_code")

        assert "wecom@example.com" in um.users
        assert um.users["wecom@example.com"]["name"] == "企业微信用户"


class TestSSOSecurity:
    """Security-focused SSO tests."""

    def test_mock_mode_off_by_default(self, sso_real_env):
        from gleanchwah.enterprise.sso import _use_mock_sso

        assert _use_mock_sso() is False

    def test_mock_mode_on_when_enabled(self, sso_mock_env):
        from gleanchwah.enterprise.sso import _use_mock_sso

        assert _use_mock_sso() is True

    @pytest.mark.asyncio
    async def test_real_mode_rejects_empty_code(self, sso_real_env):
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "wecom",
            client_id="wx123",
            client_secret="secret",
            redirect_uri="https://app.example.com/callback",
        )

        # In real mode, wecom now uses _wecom_callback (not _exchange_code).
        # Empty code → gettoken call with fake credentials fails → ValueError
        with pytest.raises(ValueError, match="WeCom: failed to get application access_token"):
            await sso.callback("wecom", code="")


class TestBillingRoutes:
    """Test billing API route models and initialization."""

    def test_billing_manager_initialization(self):
        from gleanchwah.enterprise.billing import BillingManager

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            bm = BillingManager(db_path=Path(tmp) / "billing.db")
            assert bm._db_path.exists()
            bm.close()

    def test_billing_record_and_quota(self):
        from gleanchwah.enterprise.billing import BillingManager

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            bm = BillingManager(db_path=Path(tmp) / "billing.db")

            # Record some usage
            bm.record(
                user_id=1,
                org_id=1,
                provider="deepseek",
                model="deepseek-chat",
                prompt_tokens=500,
                completion_tokens=300,
                duration_ms=1500,
            )

            quota = bm.get_quota(org_id=1)
            assert quota["used"] == 800
            assert quota["remaining"] == quota["limit"] - 800
            assert quota["percent"] > 0

            bm.close()

    def test_billing_quota_check(self):
        from gleanchwah.enterprise.billing import BillingManager

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            bm = BillingManager(db_path=Path(tmp) / "billing.db")

            # Set very low quota
            bm.set_quota(org_id=1, monthly_limit=100)

            # Record usage up to limit
            bm.record(
                user_id=1,
                org_id=1,
                provider="deepseek",
                model="deepseek-chat",
                prompt_tokens=60,
                completion_tokens=40,
            )

            # Quota should be exhausted
            assert bm.check_quota(org_id=1, tokens_needed=10) is False
            assert bm.check_quota(org_id=1, tokens_needed=0) is True

            bm.close()

    def test_billing_monthly_summary(self):
        from gleanchwah.enterprise.billing import BillingManager

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            bm = BillingManager(db_path=Path(tmp) / "billing.db")

            bm.record(
                user_id=1,
                org_id=1,
                provider="deepseek",
                model="deepseek-chat",
                prompt_tokens=100,
                completion_tokens=50,
            )

            from datetime import datetime

            now = datetime.now(UTC)
            summary = bm.monthly_summary(org_id=1, year=now.year, month=now.month)
            assert len(summary) >= 1
            assert summary[0]["prompt"] == 100
            assert summary[0]["completion"] == 50

            bm.close()

    def test_billing_top_users(self):
        from gleanchwah.enterprise.billing import BillingManager

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            bm = BillingManager(db_path=Path(tmp) / "billing.db")

            for uid in [1, 2, 3]:
                bm.record(
                    user_id=uid,
                    org_id=1,
                    provider="deepseek",
                    model="deepseek-chat",
                    prompt_tokens=uid * 100,
                    completion_tokens=uid * 50,
                )

            top = bm.top_users(org_id=1, limit=3)
            assert len(top) == 3
            # User 3 should be top (most tokens)
            assert top[0]["user_id"] == 3

            bm.close()


class TestRateLimitMiddleware:
    """Test rate limiting middleware logic."""

    def test_rate_limit_allows_under_limit(self):
        from gleanchwah.enterprise.rate_limit_middleware import RateLimitMiddleware

        mw = RateLimitMiddleware(
            lambda: None, enabled=True, limits={"anonymous": 5}, window_seconds=60
        )

        for _ in range(5):
            allowed, remaining, _ = mw._check_rate("ip:127.0.0.1", 5)
            assert allowed is True
        assert remaining == 0

    def test_rate_limit_blocks_over_limit(self):
        from gleanchwah.enterprise.rate_limit_middleware import RateLimitMiddleware

        mw = RateLimitMiddleware(
            lambda: None, enabled=True, limits={"anonymous": 3}, window_seconds=60
        )

        for _ in range(3):
            mw._check_rate("ip:127.0.0.1", 3)

        allowed, remaining, reset_in = mw._check_rate("ip:127.0.0.1", 3)
        assert allowed is False
        assert remaining == 0
        assert reset_in > 0

    def test_rate_limit_different_clients_independent(self):
        from gleanchwah.enterprise.rate_limit_middleware import RateLimitMiddleware

        mw = RateLimitMiddleware(
            lambda: None, enabled=True, limits={"anonymous": 3}, window_seconds=60
        )

        # Exhaust client A
        for _ in range(3):
            mw._check_rate("ip:10.0.0.1", 3)

        # Client B should still be allowed
        allowed, _, _ = mw._check_rate("ip:10.0.0.2", 3)
        assert allowed is True

    def test_rate_limit_cleanup(self):
        from gleanchwah.enterprise.rate_limit_middleware import RateLimitMiddleware

        mw = RateLimitMiddleware(
            lambda: None, enabled=True, limits={"anonymous": 1}, window_seconds=1
        )

        mw._check_rate("ip:old", 1)
        assert "ip:old" in mw._buckets

        # Wait for window to expire
        import time

        time.sleep(1.1)

        mw.cleanup()
        assert "ip:old" not in mw._buckets


class TestAuditMiddleware:
    """Test audit middleware configuration."""

    def test_audit_skips_health(self):
        from gleanchwah.enterprise.audit_middleware import AuditMiddleware

        mw = AuditMiddleware(lambda: None, audit_db_path="/tmp/test_audit.db")
        assert mw._should_skip("/api/health") is True
        assert mw._should_skip("/api/metrics") is True

    def test_audit_does_not_skip_api(self):
        from gleanchwah.enterprise.audit_middleware import AuditMiddleware

        mw = AuditMiddleware(lambda: None, audit_db_path="/tmp/test_audit.db")
        assert mw._should_skip("/api/chat") is False
        assert mw._should_skip("/api/agents") is False

    def test_audit_skips_assets(self):
        from gleanchwah.enterprise.audit_middleware import AuditMiddleware

        mw = AuditMiddleware(lambda: None, audit_db_path="/tmp/test_audit.db")
        assert mw._should_skip("/assets/index.js") is True
        assert mw._should_skip("/static/logo.png") is True

    def test_audit_db_created(self):
        from gleanchwah.enterprise.audit_middleware import AuditMiddleware

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = Path(tmp) / "audit.db"
            mw = AuditMiddleware(lambda: None, audit_db_path=db_path)
            assert db_path.exists()
            mw.close()
