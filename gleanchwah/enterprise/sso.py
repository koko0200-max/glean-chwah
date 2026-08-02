"""SSO / OAuth2 integration – multiple identity providers.

Supports:
    - 企业微信 (WeCom) OAuth2
    - 飞书 (Feishu/Lark) OAuth2
    - Google OAuth2
    - Microsoft Entra ID (Azure AD)

Architecture: unified `OAuthProvider` interface → callback handler →
auto-create/link user account → return JWT.

Usage::

    from gleanchwah.enterprise.sso import SSOManager, enable_sso_mock

    # Mock mode must be explicitly enabled (never auto-detect from env)
    enable_sso_mock()

    sso = SSOManager()
    # Register providers at startup
    sso.register("wecom", client_id="...", client_secret="...", redirect_uri="...")

    # Get authorization URL
    url = sso.authorize_url("wecom")

    # Handle callback
    user_info = await sso.callback("wecom", code="...")
    # → {"sub": "openid", "name": "张三", "email": "...", "org_id": 1}
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

# —— Mock mode guard —————————————————————————————————————————————————————
#
# Mock mode MUST be explicitly enabled via enable_sso_mock().
# Environment variable alone is NOT sufficient – the process-level flag
# provides defense-in-depth against accidental enabling in production.

_SSO_MOCK_ALLOWED = False  # 模块级标志


def enable_sso_mock():
    """显式调用以启用 mock（不应在 __init__ 中自动检查环境变量）。

    仅在本地开发环境中调用此函数。生产环境 MUST NOT 调用。
    """
    global _SSO_MOCK_ALLOWED
    _SSO_MOCK_ALLOWED = True
    logger.warning("SSO mock mode explicitly enabled – NEVER use this in production")


def disable_sso_mock() -> None:
    """撤销本进程的 mock 模式许可。

    测试隔离辅助：调用过 enable_sso_mock() 的 fixture 应在 teardown 中
    调用本函数，避免进程级标志泄漏到无关测试。
    """
    global _SSO_MOCK_ALLOWED
    _SSO_MOCK_ALLOWED = False


def _use_mock_sso() -> bool:
    """检查 mock 模式是否被允许。

    双重保护：
    1. 必须通过 enable_sso_mock() 显式启用（进程级标志）
    2. 同时检查环境变量 GLEANCHWAH_SSO_MOCK=1
    """
    return _SSO_MOCK_ALLOWED and os.getenv("GLEANCHWAH_SSO_MOCK", "0") == "1"


# —— State store with HMAC signing ———————————————————————————————————————

# Dev: in-memory; prod: Redis
STATE_TTL = 600  # 10 minutes


class _StateStore:
    """Pluggable OAuth state store: Redis in prod, memory dict for dev/tests."""

    def __init__(self) -> None:
        self._mem: dict[str, dict[str, Any]] = {}
        self._redis = None
        redis_url = os.environ.get("GLEANCHWAH_REDIS_URL", "")
        if redis_url:
            try:
                import redis

                self._redis = redis.from_url(redis_url, decode_responses=True)
                self._redis.ping()
                logger.info("SSO state store using Redis: %s", redis_url)
            except Exception as exc:
                logger.warning(
                    "Failed to connect to Redis (%s); falling back to in-memory state", exc
                )
                self._redis = None
        if self._redis is None:
            logger.warning(
                "SSO state store is in-memory. Set GLEANCHWAH_REDIS_URL for multi-instance deployments."
            )

    def _key(self, state_id: str) -> str:
        return f"gleanchwah:sso:state:{state_id}"

    def set(self, state_id: str, entry: dict[str, Any]) -> None:
        if self._redis is not None:
            import json

            self._redis.setex(self._key(state_id), STATE_TTL, json.dumps(entry))
        else:
            self._mem[state_id] = entry

    def get(self, state_id: str) -> dict[str, Any] | None:
        if self._redis is not None:
            import json

            raw = self._redis.get(self._key(state_id))
            if raw is None:
                return None
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return None
        return self._mem.get(state_id)

    def pop(self, state_id: str) -> dict[str, Any] | None:
        if self._redis is not None:
            import json

            key = self._key(state_id)
            pipe = self._redis.pipeline()
            pipe.get(key)
            pipe.delete(key)
            raw, _ = pipe.execute()
            if raw is None:
                return None
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return None
        return self._mem.pop(state_id, None)

    def __contains__(self, state_id: str) -> bool:
        """支持 `state_id in _state_store` 测试语义。"""
        if self._redis is not None:
            return bool(self._redis.exists(self._key(state_id)))
        return state_id in self._mem

    def __getitem__(self, state_id: str) -> dict[str, Any]:
        """支持下标读取：`entry = _state_store[state_id]`。"""
        entry = self.get(state_id)
        if entry is None:
            raise KeyError(state_id)
        return entry

    def __setitem__(self, state_id: str, entry: dict[str, Any]) -> None:
        """支持下标写入：`_state_store[state_id] = {...}`。"""
        self.set(state_id, entry)

    def clear(self) -> None:
        """清空状态存储（主要用于测试）。"""
        if self._redis is not None:
            self._redis.flushdb()
        else:
            self._mem.clear()


_state_store = _StateStore()


_FALLBACK_STATE_SECRET: str | None = None


def _get_state_secret() -> str:
    """获取 State HMAC 签名密钥。

    优先从环境变量读取；本地开发回退到唯一随机密钥（进程重启后失效）。

    注意：回退密钥在进程生命周期内只生成一次并记忆化。此前每次调用
    都生成新密钥，导致 _gen_state 的签名永远无法通过 _consume_state
    验证——默认配置下 SSO state 校验必然失败。
    """
    secret = os.getenv("GLEANCHWAH_SSO_STATE_SECRET", "")
    if secret:
        return secret
    # 本地开发/测试回退
    global _FALLBACK_STATE_SECRET
    if _FALLBACK_STATE_SECRET is None:
        logger.warning(
            "GLEANCHWAH_SSO_STATE_SECRET not set; using auto-generated key. "
            "Set this in production for state verification across process restarts."
        )
        _FALLBACK_STATE_SECRET = secrets.token_hex(32)
    return _FALLBACK_STATE_SECRET


def _generate_state(secret: str, data: str) -> str:
    """生成带 HMAC 签名的 state。

    Args:
        secret: HMAC 密钥
        data: 要绑定的数据（如 provider 名称）

    Returns:
        格式为 "state_id.signature" 的 state 字符串
    """
    state_id = secrets.token_hex(16)
    payload = f"{state_id}:{data}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{state_id}.{signature}"


def _verify_state(secret: str, state: str) -> str | None:
    """验证 state 的 HMAC 签名。

    Args:
        secret: HMAC 密钥
        state: 待验证的 state 字符串

    Returns:
        验证通过返回 state_id，失败返回 None
    """
    try:
        state_id, signature = state.rsplit(".", 1)
    except ValueError:
        return None

    # 从存储中获取绑定的数据以重建 payload 用于验证
    entry = _state_store.get(state_id)
    if entry is None:
        return None

    data = entry.get("provider", "")
    payload = f"{state_id}:{data}"

    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None

    return state_id


def _gen_state(provider: str) -> str:
    """生成 state（兼容旧接口，内部使用 HMAC 签名）。"""
    secret = _get_state_secret()
    state = _generate_state(secret, provider)
    # 以 state_id 为 key 存储（state_id 是 state 的第一段）
    state_id = state.split(".")[0]
    _state_store.set(state_id, {"provider": provider, "expires": time.time() + STATE_TTL})
    return state


def _consume_state(state: str) -> str | None:
    """验证并消费 state（兼容旧接口，先验证 HMAC 签名再检查有效期）。"""
    secret = _get_state_secret()
    state_id = _verify_state(secret, state)
    if state_id is None:
        logger.warning("SSO state HMAC verification failed")
        return None

    entry = _state_store.pop(state_id)
    if entry is None:
        logger.warning("SSO state not found in store: %s", state_id)
        return None

    if time.time() > entry["expires"]:
        logger.warning("SSO state expired: %s", state_id)
        return None

    return entry["provider"]


# —— Provider configs ———————————————————————————————————————————————————


@dataclass
class OAuthConfig:
    client_id: str
    client_secret: str
    redirect_uri: str = ""
    authorize_url: str = ""
    token_url: str = ""
    userinfo_url: str = ""
    scopes: list[str] = field(default_factory=lambda: ["openid", "profile", "email"])


# —— Presets —————————————————————————————————————————————————————————————


def _wecom_config(client_id: str, client_secret: str, redirect_uri: str) -> OAuthConfig:
    return OAuthConfig(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        authorize_url="https://open.weixin.qq.com/connect/oauth2/authorize",
        token_url="https://qyapi.weixin.qq.com/cgi-bin/gettoken",
        userinfo_url="https://qyapi.weixin.qq.com/cgi-bin/user/getuserinfo",
        scopes=["snsapi_base"],
    )


def _feishu_config(client_id: str, client_secret: str, redirect_uri: str) -> OAuthConfig:
    return OAuthConfig(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        authorize_url="https://open.feishu.cn/open-apis/authen/v1/authorize",
        token_url="https://open.feishu.cn/open-apis/authen/v1/access_token",
        userinfo_url="https://open.feishu.cn/open-apis/authen/v1/user_info",
        scopes=[],
    )


def _google_config(client_id: str, client_secret: str, redirect_uri: str) -> OAuthConfig:
    return OAuthConfig(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        userinfo_url="https://openidconnect.googleapis.com/v1/userinfo",
        scopes=["openid", "profile", "email"],
    )


def _microsoft_config(client_id: str, client_secret: str, redirect_uri: str) -> OAuthConfig:
    return OAuthConfig(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        authorize_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
        userinfo_url="https://graph.microsoft.com/oidc/userinfo",
        scopes=["openid", "profile", "email"],
    )


_PROVIDER_FACTORIES = {
    "wecom": _wecom_config,
    "feishu": _feishu_config,
    "google": _google_config,
    "microsoft": _microsoft_config,
}


# —— SSO Manager ————————————————————————————————————————————————————————


class SSOManager:
    """Unified OAuth2 SSO for multiple identity providers."""

    def __init__(self, default_org_id: int = 1) -> None:
        self._providers: dict[str, OAuthConfig] = {}
        self._default_org_id = default_org_id
        self._user_manager: Any = None

    def register(
        self,
        provider: str,
        client_id: str,
        client_secret: str,
        redirect_uri: str = "",
    ) -> None:
        """Register an OAuth provider."""
        factory = _PROVIDER_FACTORIES.get(provider)
        if factory is None:
            raise ValueError(
                f"Unknown provider: {provider}.  Supported: {list(_PROVIDER_FACTORIES)}"
            )
        self._providers[provider] = factory(client_id, client_secret, redirect_uri)

    def attach_user_admin(self, um: Any) -> None:
        """Attach UserManager for auto-provisioning on login."""
        self._user_manager = um

    def authorize_url(self, provider: str, state: str | None = None) -> str:
        """Build the OAuth authorization URL."""
        cfg = self._providers.get(provider)
        if cfg is None:
            raise ValueError(f"Provider '{provider}' not registered")

        state = state or _gen_state(provider)
        params = {
            "client_id": cfg.client_id,
            "redirect_uri": cfg.redirect_uri,
            "response_type": "code",
            "state": state,
        }
        if cfg.scopes:
            params["scope"] = " ".join(cfg.scopes)

        # WeCom appends #wechat_redirect
        url = f"{cfg.authorize_url}?{urllib.parse.urlencode(params)}"
        if provider == "wecom":
            url += "#wechat_redirect"

        return url

    async def callback(self, provider: str, code: str, state: str = "") -> dict[str, Any]:
        """Handle OAuth callback – exchange code for user info.

        Returns:
            {"sub": "openid_or_sub", "name": "...", "email": "...", "provider": "..."}
        """
        cfg = self._providers.get(provider)
        if cfg is None:
            raise ValueError(f"Provider '{provider}' not registered")

        if state:
            sp = _consume_state(state)
            if sp is None or sp != provider:
                raise ValueError("Invalid or expired state")

        # Exchange code for token, then fetch user info.
        # Real OAuth2 flow via httpx; mock mode is opt-in (GLEANCHWAH_SSO_MOCK=1).
        # WeCom uses a non-standard flow (gettoken → getuserinfo → user/get)
        # instead of the standard OAuth2 code→token→userinfo.
        user_info: dict[str, Any] | None
        if provider == "wecom" and not _use_mock_sso():
            user_info = await _wecom_callback(cfg, code)
        else:
            token = await _exchange_code(cfg, code)
            if token is None:
                raise ValueError(f"Failed to exchange code for {provider}")

            user_info = await _fetch_userinfo(cfg, token, provider)
            if user_info is None:
                raise ValueError(f"Failed to fetch user info for {provider}")

        if user_info is None:
            raise ValueError(f"SSO callback failed for {provider}")

        # Auto-provision user
        if self._user_manager:
            try:
                email = user_info.get("email", f"{user_info['sub']}@{provider}.local")
                user = self._user_manager.get_by_email(email)
                if user is None:
                    self._user_manager.register(
                        email=email,
                        password=secrets.token_urlsafe(16),
                        name=user_info.get("name", email.split("@")[0]),
                        org_id=self._default_org_id,
                    )
                    logger.debug("SSO auto-provisioned: %s via %s", email, provider)
            except Exception as _exc:
                logger.debug("SSO auto-provision skipped (user may exist)")

        logger.debug("SSO login: %s via %s", user_info.get("name", "?"), provider)
        return user_info

    @property
    def registered_providers(self) -> list[str]:
        return list(self._providers.keys())


# —— Token exchange & userinfo ——————————————————————————————————————————
#
# Production uses the provider's real OAuth2 endpoints via httpx.  A mock
# mode (GLEANCHWAH_SSO_MOCK=1) returns deterministic demo users for local
# development only – it must NEVER be enabled in a real deployment, because
# it accepts ANY authorization code as valid and bypasses authentication.


async def _wecom_callback(cfg: OAuthConfig, code: str) -> dict[str, Any]:
    """企业微信专用回调——非标准 OAuth2 流程。

    企业微信不使用标准的 `grant_type=authorization_code` 换 token，
    而是分三步：

    1. corpid + corpsecret → gettoken → 应用 access_token
    2. 应用 access_token + 用户 code → getuserinfo → userid
    3. 应用 access_token + userid → user/get → 用户详情
    """
    import httpx

    async with httpx.AsyncClient(timeout=10) as client:
        # Step 1: 获取应用 access_token
        resp = await client.get(
            cfg.token_url,
            params={
                "corpid": cfg.client_id,
                "corpsecret": cfg.client_secret,
            },
        )
        resp.raise_for_status()
        app_token = resp.json().get("access_token")
        if not app_token:
            raise ValueError("WeCom: failed to get application access_token")

        # Step 2: 用 code 换取 userid
        resp = await client.get(
            cfg.userinfo_url,
            params={
                "access_token": app_token,
                "code": code,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        userid = data.get("UserId") or data.get("OpenId")
        if not userid:
            raise ValueError("WeCom: no userid in response")

        # Step 3: 获取用户详情（可选，需通讯录权限）
        detail_url = "https://qyapi.weixin.qq.com/cgi-bin/user/get"
        resp = await client.get(
            detail_url,
            params={
                "access_token": app_token,
                "userid": userid,
            },
        )
        detail = resp.json() if resp.status_code == 200 else {}

    return {
        "sub": userid,
        "name": detail.get("name", userid),
        "email": detail.get("email") or detail.get("biz_mail") or f"{userid}@wecom.local",
        "provider": "wecom",
    }


async def _exchange_code(cfg: OAuthConfig, code: str) -> dict | str | None:
    """Exchange an authorization code for tokens.

    Returns the provider's token dict (real mode) or a mock token string
    (mock mode). Returns None if the code is empty.
    """
    if _use_mock_sso():
        return _mock_exchange_code(cfg, code)
    if not code:
        return None
    import httpx

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            cfg.token_url,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": cfg.client_id,
                "client_secret": cfg.client_secret,
                "redirect_uri": cfg.redirect_uri,
            },
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        return resp.json()


async def _fetch_userinfo(
    cfg: OAuthConfig, token: dict | str, provider: str
) -> dict[str, Any] | None:
    """Fetch and normalize user info from the provider."""
    if _use_mock_sso():
        return _mock_fetch_userinfo(cfg, token, provider)
    access_token = token.get("access_token") if isinstance(token, dict) else None
    if not access_token:
        return None
    import httpx

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            cfg.userinfo_url,
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        )
        resp.raise_for_status()
        data = resp.json()
    sub = data.get("sub") or data.get("user_id") or data.get("openid") or data.get("userid")
    if not sub:
        return None
    email = data.get("email") or f"{sub}@{provider}.local"
    name = data.get("name") or data.get("nickname") or email.split("@")[0]
    return {"sub": sub, "name": name, "email": email, "provider": provider}


def _mock_exchange_code(cfg: OAuthConfig, code: str) -> str | None:
    """DEV ONLY: return a fake token.  Mock mode accepts any code."""
    if not code:
        return None
    return f"mock_access_token_{secrets.token_hex(8)}"


def _mock_fetch_userinfo(cfg: OAuthConfig, token: dict | str, provider: str) -> dict[str, Any]:
    """DEV ONLY: return demo user info."""
    mock_users = {
        "wecom": {"sub": "wecom_openid_001", "name": "企业微信用户", "email": "wecom@example.com"},
        "feishu": {"sub": "feishu_openid_001", "name": "飞书用户", "email": "feishu@example.com"},
        "google": {"sub": "google_sub_001", "name": "Google User", "email": "google@example.com"},
        "microsoft": {"sub": "ms_sub_001", "name": "Microsoft User", "email": "ms@example.com"},
    }
    info = mock_users.get(
        provider,
        {"sub": f"{provider}_unknown", "name": "Unknown", "email": f"unknown@{provider}.local"},
    )
    info["provider"] = provider
    return info
