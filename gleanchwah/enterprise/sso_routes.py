"""SSO API routes — integrates SSOManager into FastAPI.

Provides:
    - GET  /api/sso/providers    — list registered providers
    - GET  /api/sso/authorize/{provider}  — redirect to IdP
    - GET  /api/sso/callback/{provider}   — handle IdP callback
    - POST /api/sso/register      — register a new provider (admin only)

Architecture::

    Browser → /api/sso/authorize/wecom → 302 → WeCom OAuth
    WeCom   → /api/sso/callback/wecom  → exchange code → JWT → redirect to UI
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from gleanchwah.enterprise.sso import SSOManager
from gleanchwah.observability.degradation import DegradationGuard, degradation_manager
from gleanchwah.security.jwt import JWTManager, Role
from gleanchwah.security.rbac import require_permission

# ── DegradationGuard for SSO ──
_guard_sso = DegradationGuard("sso", timeout_s=10, max_errors=3, cooldown_s=30)
degradation_manager.register(_guard_sso)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sso", tags=["SSO"])

# ── Globals (set by init_sso_routes) ───────────────────────────────────────

_sso_manager: SSOManager | None = None
_jwt_manager: JWTManager | None = None
_ui_base_url: str = "http://localhost:5173"


def init_sso_routes(
    sso_manager: SSOManager,
    jwt_manager: JWTManager,
    ui_base_url: str = "http://localhost:5173",
) -> None:
    """Initialize SSO route globals.  Call once at app startup."""
    global _sso_manager, _jwt_manager, _ui_base_url
    _sso_manager = sso_manager
    _jwt_manager = jwt_manager
    _ui_base_url = ui_base_url.rstrip("/")
    logger.debug("SSO routes initialized: providers=%s", sso_manager.registered_providers)


def _get_sso() -> SSOManager:
    if _sso_manager is None:
        raise HTTPException(status_code=503, detail="SSO not configured")
    return _sso_manager


def _get_jwt() -> JWTManager:
    if _jwt_manager is None:
        raise HTTPException(status_code=503, detail="JWT manager not configured")
    return _jwt_manager


# ── Request/Response models ────────────────────────────────────────────────


class ProviderRegisterRequest(BaseModel):
    provider: str = Field(
        ..., min_length=1, description="Provider name: wecom/feishu/google/microsoft"
    )
    client_id: str = Field(..., min_length=1)
    client_secret: str = Field(..., min_length=1)
    redirect_uri: str = Field("", description="OAuth callback URL")


class SSOProvidersResponse(BaseModel):
    providers: list[str]
    configured: bool


class SSOLoginResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    user: dict[str, Any]


# ── Routes ─────────────────────────────────────────────────────────────────


@router.get("/providers", response_model=SSOProvidersResponse)
async def list_providers() -> Any:
    """List all registered SSO providers."""
    sso = _get_sso()
    return SSOProvidersResponse(
        providers=sso.registered_providers,
        configured=bool(sso.registered_providers),
    )


@router.get("/authorize/{provider}")
async def authorize(
    provider: str,
    redirect: str = Query("", description="Post-login redirect URL"),
) -> RedirectResponse:
    """Redirect user to the IdP authorization page."""
    sso = _get_sso()
    if provider not in sso.registered_providers:
        raise HTTPException(status_code=404, detail=f"Provider '{provider}' not registered")

    auth_url = sso.authorize_url(provider)
    logger.debug("SSO authorize redirect: provider=%s", provider)
    return RedirectResponse(url=auth_url, status_code=302)


@router.get("/callback/{provider}")
async def callback(
    provider: str,
    code: str = Query(..., description="Authorization code from IdP"),
    state: str = Query("", description="OAuth state parameter"),
) -> Any:
    """Handle OAuth callback — exchange code for user info, issue JWT."""
    sso = _get_sso()
    jwt_mgr = _get_jwt()

    if provider not in sso.registered_providers:
        raise HTTPException(status_code=404, detail=f"Provider '{provider}' not registered")

    try:
        user_info, ok = await _guard_sso.call(sso.callback, provider, code=code, state=state)
        if not ok or user_info is None:
            raise ValueError("SSO subsystem degraded — please retry later")
    except ValueError as e:
        logger.warning("SSO callback failed: %s", e)
        raise HTTPException(status_code=400, detail=str(e)) from e

    # Issue JWT
    username = user_info.get("email") or user_info.get("sub", "sso_user")
    access_token = jwt_mgr.create_access_token(username, role=Role.OPERATOR)
    refresh_token = jwt_mgr.create_refresh_token(username)

    # Redirect to UI with token (fragment to avoid server logs)
    redirect_url = (
        f"{_ui_base_url}/auth/callback"
        f"#access_token={access_token}"
        f"&refresh_token={refresh_token}"
        f"&user={username}"
    )
    return RedirectResponse(url=redirect_url, status_code=302)


@router.post("/register", status_code=201)
async def register_provider(
    req: ProviderRegisterRequest,
    user=require_permission("config", "update"),
) -> dict[str, Any]:
    """Register a new SSO provider (admin only)."""
    sso = _get_sso()
    try:
        sso.register(
            provider=req.provider,
            client_id=req.client_id,
            client_secret=req.client_secret,
            redirect_uri=req.redirect_uri,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"status": "registered", "provider": req.provider}


@router.delete("/providers/{provider}")
async def unregister_provider(
    provider: str,
    user=require_permission("config", "update"),
) -> Response:
    """Remove a registered SSO provider (admin only)."""
    sso = _get_sso()
    if provider in sso._providers:
        del sso._providers[provider]
        logger.debug("SSO provider removed: %s", provider)
    else:
        raise HTTPException(status_code=404, detail=f"Provider '{provider}' not found")
    return Response(status_code=204)
