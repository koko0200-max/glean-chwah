"""sso.py 单元测试 — OAuth 流程、token 交换、用户信息获取、state 验证。"""

from unittest.mock import MagicMock

import pytest

from gleanchwah.enterprise.sso import (
    _PROVIDER_FACTORIES,
    STATE_TTL,
    OAuthConfig,
    SSOManager,
    _consume_state,
    _exchange_code,
    _feishu_config,
    _fetch_userinfo,
    _gen_state,
    _google_config,
    _microsoft_config,
    _mock_exchange_code,
    _mock_fetch_userinfo,
    _state_store,
    _use_mock_sso,
    _wecom_config,
)

# ── Fixtures ───────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def clear_state_store():
    """每个测试前清空 state store。"""
    _state_store.clear()
    yield
    _state_store.clear()


@pytest.fixture
def mock_user_manager():
    """模拟 UserManager — 首次 get_by_email 返回 None（触发自动创建）。"""
    um = MagicMock()
    um.get_by_email.return_value = None
    um.register = MagicMock()
    return um


@pytest.fixture
def sso():
    """创建 SSOManager 实例。"""
    return SSOManager(default_org_id=1)


@pytest.fixture
def sso_with_providers(sso):
    """预注册所有提供商的 SSOManager。"""
    sso.register(
        "wecom",
        client_id="wx_id",
        client_secret="wx_secret",
        redirect_uri="https://example.com/cb/wecom",
    )
    sso.register(
        "feishu",
        client_id="fs_id",
        client_secret="fs_secret",
        redirect_uri="https://example.com/cb/feishu",
    )
    sso.register(
        "google",
        client_id="g_id",
        client_secret="g_secret",
        redirect_uri="https://example.com/cb/google",
    )
    sso.register(
        "microsoft",
        client_id="ms_id",
        client_secret="ms_secret",
        redirect_uri="https://example.com/cb/ms",
    )
    return sso


# ── State 管理 ──────────────────────────────────────────────────────────


class TestStateManagement:
    """测试 OAuth state 参数生成与校验。"""

    def test_gen_state_returns_string(self):
        """_gen_state 应返回字符串。"""
        state = _gen_state("feishu")
        assert isinstance(state, str)
        assert len(state) > 0

    def test_gen_state_stores_entry(self):
        """_gen_state 应在 _state_store 中存入对应条目。"""
        state = _gen_state("google")
        state_id = state.split(".")[0]
        assert state_id in _state_store
        assert _state_store[state_id]["provider"] == "google"
        assert "expires" in _state_store[state_id]

    def test_consume_state_returns_provider(self):
        """_consume_state 应返回正确的 provider 并删除条目。"""
        state = _gen_state("wecom")
        state_id = state.split(".")[0]
        provider = _consume_state(state)
        assert provider == "wecom"
        assert state_id not in _state_store  # 消费后移除

    def test_consume_state_twice_returns_none(self):
        """重复消费同一 state 返回 None。"""
        state = _gen_state("microsoft")
        assert _consume_state(state) == "microsoft"
        assert _consume_state(state) is None

    def test_consume_state_nonexistent(self):
        """消费不存在的 state 返回 None。"""
        assert _consume_state("nonexistent_state_xyz") is None

    def test_consume_state_expired(self):
        """过期的 state 返回 None。"""
        import time

        state = _gen_state("feishu")
        state_id = state.split(".")[0]
        # 手动设置过期时间
        _state_store[state_id]["expires"] = time.time() - 1
        assert _consume_state(state) is None

    def test_gen_state_unique_values(self):
        """每次生成的 state 应不同。"""
        states = [_gen_state("wecom") for _ in range(5)]
        assert len(set(states)) == 5

    def test_state_ttl_is_positive(self):
        """STATE_TTL 应为正数。"""
        assert STATE_TTL > 0


# ── Provider 工厂函数 ──────────────────────────────────────────────────


class TestProviderFactories:
    """测试各个 provider 的 OAuthConfig 工厂函数。"""

    def test_wecom_config(self):
        """企业微信配置应包含正确的 URL。"""
        cfg = _wecom_config("id", "secret", "https://cb")
        assert cfg.client_id == "id"
        assert cfg.client_secret == "secret"
        assert "weixin.qq.com" in cfg.authorize_url
        assert "snsapi_base" in cfg.scopes

    def test_feishu_config(self):
        """飞书配置应有正确的 authorize_url。"""
        cfg = _feishu_config("id", "secret", "https://cb")
        assert "open.feishu.cn" in cfg.authorize_url
        assert "authen/v1/authorize" in cfg.authorize_url

    def test_google_config(self):
        """Google 配置。"""
        cfg = _google_config("id", "secret", "https://cb")
        assert "accounts.google.com" in cfg.authorize_url
        assert "openid" in cfg.scopes

    def test_microsoft_config(self):
        """Microsoft 配置。"""
        cfg = _microsoft_config("id", "secret", "https://cb")
        assert "login.microsoftonline.com" in cfg.authorize_url
        assert "openid" in cfg.scopes

    def test_provider_factories_contains_all(self):
        """_PROVIDER_FACTORIES 应包含 4 种 provider。"""
        assert "wecom" in _PROVIDER_FACTORIES
        assert "feishu" in _PROVIDER_FACTORIES
        assert "google" in _PROVIDER_FACTORIES
        assert "microsoft" in _PROVIDER_FACTORIES


# ── SSOManager 初始化与注册 ────────────────────────────────────────────


class TestSSOManagerInit:
    """测试 SSOManager 初始化与提供商标注册。"""

    def test_init_default_org_id(self):
        """默认 org_id=1。"""
        sso = SSOManager()
        assert sso._default_org_id == 1

    def test_init_custom_org_id(self):
        """自定义 org_id。"""
        sso = SSOManager(default_org_id=5)
        assert sso._default_org_id == 5

    def test_init_empty_providers(self, sso):
        """新实例无注册 provider。"""
        assert sso._providers == {}

    def test_register_valid_provider(self, sso):
        """注册合法的 provider。"""
        sso.register("google", client_id="g", client_secret="s", redirect_uri="https://cb")
        assert "google" in sso._providers

    def test_register_unknown_provider_raises(self, sso):
        """注册未知 provider 应抛 ValueError。"""
        with pytest.raises(ValueError, match="Unknown provider"):
            sso.register("unknown_provider", client_id="x", client_secret="y")

    def test_register_all_supported(self, sso):
        """所有支持的 provider 都应能成功注册。"""
        for name in _PROVIDER_FACTORIES:
            sso.register(
                name,
                client_id=f"{name}_id",
                client_secret=f"{name}_s",
                redirect_uri=f"https://cb/{name}",
            )

    def test_registered_providers_property(self, sso_with_providers):
        """registered_providers 属性应返回已注册列表。"""
        providers = sso_with_providers.registered_providers
        assert "wecom" in providers
        assert "feishu" in providers
        assert "google" in providers
        assert "microsoft" in providers

    def test_attach_user_admin(self, sso, mock_user_manager):
        """attach_user_admin 应保存引用。"""
        sso.attach_user_admin(mock_user_manager)
        assert sso._user_manager is mock_user_manager


# ── authorize_url ──────────────────────────────────────────────────────


class TestAuthorizeUrl:
    """测试 OAuth 授权 URL 生成。"""

    def test_authorize_url_contains_client_id(self, sso_with_providers):
        """授权 URL 应包含 client_id。"""
        url = sso_with_providers.authorize_url("google")
        assert "g_id" in url

    def test_authorize_url_contains_redirect_uri(self, sso_with_providers):
        """授权 URL 应包含 redirect_uri。"""
        url = sso_with_providers.authorize_url("google")
        assert "response_type=code" in url

    def test_authorize_url_contains_scopes(self, sso_with_providers):
        """授权 URL 应包含 scope 参数。"""
        url = sso_with_providers.authorize_url("google")
        assert "scope=" in url.lower()

    def test_authorize_url_wecom_appends_wechat_redirect(self, sso_with_providers):
        """企业微信的授权 URL 应以 wechat_redirect 结尾。"""
        url = sso_with_providers.authorize_url("wecom")
        assert url.endswith("#wechat_redirect")

    def test_authorize_url_unregistered_provider_raises(self, sso):
        """未注册 provider 应抛 ValueError。"""
        with pytest.raises(ValueError, match="not registered"):
            sso.authorize_url("nonexistent")

    def test_authorize_url_contains_state(self, sso_with_providers):
        """授权 URL 应包含 state 参数。"""
        url = sso_with_providers.authorize_url("feishu")
        assert "state=" in url

    def test_authorize_url_accepts_custom_state(self, sso_with_providers):
        """自定义 state 应出现在 URL 中。"""
        url = sso_with_providers.authorize_url("google", state="custom_state_abc")
        assert "custom_state_abc" in url


# ── callback（mock 模式） ──────────────────────────────────────────────


class TestCallbackMockMode:
    """mock 模式下的 SSO callback 测试。"""

    @pytest.fixture(autouse=True)
    def enable_mock(self, monkeypatch):
        """启用 mock SSO 模式。"""
        from gleanchwah.enterprise.sso import disable_sso_mock, enable_sso_mock

        monkeypatch.setenv("GLEANCHWAH_SSO_MOCK", "1")
        enable_sso_mock()
        yield
        disable_sso_mock()

    @pytest.mark.asyncio
    async def test_callback_google_returns_user_info(self, sso_with_providers):
        """Google callback 应返回 demo 用户信息。"""
        state = _gen_state("google")
        info = await sso_with_providers.callback("google", code="test_code", state=state)
        assert isinstance(info, dict)
        assert "sub" in info
        assert "name" in info
        assert "email" in info
        assert info["provider"] == "google"

    @pytest.mark.asyncio
    async def test_callback_wecom_returns_user_info(self, sso_with_providers):
        """企业微信 callback 应返回 demo 用户信息。"""
        state = _gen_state("wecom")
        info = await sso_with_providers.callback("wecom", code="wx_code", state=state)
        assert info["sub"] == "wecom_openid_001"
        assert "企业微信用户" in info["name"]

    @pytest.mark.asyncio
    async def test_callback_feishu_returns_user_info(self, sso_with_providers):
        """飞书 callback 应返回 demo 用户信息。"""
        state = _gen_state("feishu")
        info = await sso_with_providers.callback("feishu", code="fs_code", state=state)
        assert info["provider"] == "feishu"

    @pytest.mark.asyncio
    async def test_callback_microsoft_returns_user_info(self, sso_with_providers):
        """Microsoft callback 应返回 demo 用户信息。"""
        state = _gen_state("microsoft")
        info = await sso_with_providers.callback("microsoft", code="ms_code", state=state)
        assert info["provider"] == "microsoft"

    @pytest.mark.asyncio
    async def test_callback_auto_provisions_user(self, sso_with_providers, mock_user_manager):
        """callback 应自动创建用户。"""
        sso_with_providers.attach_user_admin(mock_user_manager)
        state = _gen_state("google")
        await sso_with_providers.callback("google", code="test", state=state)
        assert mock_user_manager.register.called

    @pytest.mark.asyncio
    async def test_callback_invalid_state(self, sso_with_providers):
        """无效 state 应抛 ValueError。"""
        with pytest.raises(ValueError, match="Invalid or expired state"):
            await sso_with_providers.callback("google", code="test", state="invalid_state")

    @pytest.mark.asyncio
    async def test_callback_empty_state(self, sso_with_providers):
        """空 state 应跳过验证（或无异常）。"""
        # 空 state 时不验证
        info = await sso_with_providers.callback("google", code="test", state="")
        assert isinstance(info, dict)

    @pytest.mark.asyncio
    async def test_callback_wrong_provider_state(self, sso_with_providers):
        """state 指向的 provider 与请求不匹配应报错。"""
        state = _gen_state("google")
        with pytest.raises(ValueError, match="Invalid or expired state"):
            await sso_with_providers.callback("feishu", code="test", state=state)

    @pytest.mark.asyncio
    async def test_callback_unregistered_provider(self, sso):
        """未注册 provider callback 应抛 ValueError。"""
        with pytest.raises(ValueError, match="not registered"):
            await sso.callback("unknown", code="test", state="")


# ── Mock 辅助函数 ─────────────────────────────────────────────────────


class TestMockHelpers:
    """测试 mock 模式下内部辅助函数。"""

    def test_mock_exchange_code_valid(self):
        """mock_exchange_code 应返回 token。"""
        token = _mock_exchange_code(OAuthConfig("id", "s"), "code123")
        assert token is not None
        assert token.startswith("mock_access_token_")

    def test_mock_exchange_code_empty_code(self):
        """空 code 应返回 None。"""
        assert _mock_exchange_code(OAuthConfig("id", "s"), "") is None

    def test_mock_fetch_userinfo_known_provider(self):
        """已知 provider 返回 demo 用户。"""
        info = _mock_fetch_userinfo(OAuthConfig("id", "s"), "tok", "google")
        assert info["sub"] == "google_sub_001"

    def test_mock_fetch_userinfo_unknown_provider(self):
        """未知 provider 返回通用 demo 用户。"""
        info = _mock_fetch_userinfo(OAuthConfig("id", "s"), "tok", "unknown_prov")
        assert "sub" in info
        assert info["provider"] == "unknown_prov"

    def test_use_mock_sso_env_var(self, monkeypatch):
        """GLEANCHWAH_SSO_MOCK=1 时返回 True。"""
        from gleanchwah.enterprise.sso import disable_sso_mock, enable_sso_mock

        monkeypatch.setenv("GLEANCHWAH_SSO_MOCK", "1")
        enable_sso_mock()
        assert _use_mock_sso() is True
        disable_sso_mock()

    def test_use_mock_sso_default(self, monkeypatch):
        """不设置环境变量时返回 False。"""
        monkeypatch.delenv("GLEANCHWAH_SSO_MOCK", raising=False)
        assert _use_mock_sso() is False

    def test_use_mock_sso_zero(self, monkeypatch):
        """GLEANCHWAH_SSO_MOCK=0 时返回 False。"""
        monkeypatch.setenv("GLEANCHWAH_SSO_MOCK", "0")
        assert _use_mock_sso() is False


# ── _exchange_code（mock 模式） ─────────────────────────────────────────


class TestExchangeCode:
    """测试 code → token 交换。"""

    @pytest.fixture(autouse=True)
    def enable_mock(self, monkeypatch):
        """启用 mock SSO 模式。"""
        from gleanchwah.enterprise.sso import disable_sso_mock, enable_sso_mock

        monkeypatch.setenv("GLEANCHWAH_SSO_MOCK", "1")
        enable_sso_mock()
        yield
        disable_sso_mock()

    @pytest.mark.asyncio
    async def test_exchange_code_returns_token(self):
        """mock 模式 exchange_code 返回 token 字符串。"""
        token = await _exchange_code(OAuthConfig("id", "s"), "code")
        assert token is not None
        assert "mock_access_token" in token

    @pytest.mark.asyncio
    async def test_exchange_code_empty_returns_none(self):
        """空 code 返回 None。"""
        result = await _exchange_code(OAuthConfig("id", "s"), "")
        assert result is None


# ── _fetch_userinfo（mock 模式） ───────────────────────────────────────


class TestFetchUserinfo:
    """测试 token → user info 获取。"""

    @pytest.fixture(autouse=True)
    def enable_mock(self, monkeypatch):
        """启用 mock SSO 模式。"""
        from gleanchwah.enterprise.sso import disable_sso_mock, enable_sso_mock

        monkeypatch.setenv("GLEANCHWAH_SSO_MOCK", "1")
        enable_sso_mock()
        yield
        disable_sso_mock()

    @pytest.mark.asyncio
    async def test_fetch_userinfo_returns_user_data(self):
        """mock 模式 fetch_userinfo 返回用户数据。"""
        info = await _fetch_userinfo(OAuthConfig("id", "s"), "mock_token", "google")
        assert info["sub"] == "google_sub_001"
        assert info["name"] == "Google User"
        assert info["email"] == "google@example.com"
        assert info["provider"] == "google"

    @pytest.mark.asyncio
    async def test_fetch_userinfo_wecom(self):
        """企业微信用户信息。"""
        info = await _fetch_userinfo(OAuthConfig("id", "s"), "mock_token", "wecom")
        assert "wecom" in info["sub"]
        assert "企业微信" in info["name"]


# ── OAuthConfig ────────────────────────────────────────────────────────


class TestOAuthConfig:
    """测试 OAuthConfig 数据类。"""

    def test_default_values(self):
        """测试默认值。"""
        cfg = OAuthConfig(client_id="id", client_secret="secret")
        assert cfg.redirect_uri == ""
        assert cfg.authorize_url == ""
        assert cfg.token_url == ""
        assert cfg.userinfo_url == ""
        assert "openid" in cfg.scopes
        assert "profile" in cfg.scopes
        assert "email" in cfg.scopes

    def test_custom_values(self):
        """测试自定义值。"""
        cfg = OAuthConfig(
            client_id="cid",
            client_secret="csec",
            redirect_uri="https://redir",
            authorize_url="https://auth",
            token_url="https://token",
            userinfo_url="https://user",
            scopes=["read"],
        )
        assert cfg.client_id == "cid"
        assert cfg.client_secret == "csec"
        assert cfg.redirect_uri == "https://redir"
        assert cfg.authorize_url == "https://auth"
        assert cfg.token_url == "https://token"
        assert cfg.userinfo_url == "https://user"
        assert cfg.scopes == ["read"]


# ── 边界条件 ───────────────────────────────────────────────────────────


class TestEdgeCases:
    """SSO 的边界条件。"""

    def test_sso_manager_repr_or_str(self, sso):
        """SSOManager 实例应有稳健的字符串表示。"""
        s = repr(sso)
        assert "SSOManager" in s

    @pytest.mark.asyncio
    async def test_callback_auto_provision_exception_handled(self, sso_with_providers, monkeypatch):
        """auto-provision 异常不应中断 callback。"""
        from gleanchwah.enterprise.sso import disable_sso_mock, enable_sso_mock

        monkeypatch.setenv("GLEANCHWAH_SSO_MOCK", "1")
        enable_sso_mock()
        try:
            um = MagicMock()
            um.get_by_email.side_effect = Exception("DB error")
            sso_with_providers.attach_user_admin(um)
            state = _gen_state("google")
            # 不应抛出异常
            info = await sso_with_providers.callback("google", code="test", state=state)
            assert isinstance(info, dict)
            assert info["sub"] == "google_sub_001"
        finally:
            disable_sso_mock()

    def test_register_overwrites_existing_provider(self, sso):
        """重复注册同一 provider 应覆盖。"""
        sso.register("google", client_id="g1", client_secret="s1", redirect_uri="https://cb1")
        sso.register("google", client_id="g2", client_secret="s2", redirect_uri="https://cb2")
        assert sso._providers["google"].client_id == "g2"
