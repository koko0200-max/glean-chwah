"""Enterprise features integration — wires SSO, billing, audit, rate limit into FastAPI.

Call ``setup_enterprise(app)`` at startup to register all enterprise routes
and middleware.  Each component is optional and gracefully degrades.

Usage::

    from fastapi import FastAPI
    from gleanchwah.enterprise.setup import setup_enterprise

    app = FastAPI()
    setup_enterprise(app)
"""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import FastAPI

from gleanchwah.enterprise.audit_middleware import AuditMiddleware
from gleanchwah.enterprise.billing import BillingManager
from gleanchwah.enterprise.billing_routes import init_billing_routes
from gleanchwah.enterprise.billing_routes import router as billing_router
from gleanchwah.enterprise.quota_middleware import QuotaMiddleware
from gleanchwah.enterprise.rate_limit_middleware import RateLimitMiddleware
from gleanchwah.enterprise.sso import SSOManager
from gleanchwah.enterprise.sso_routes import init_sso_routes
from gleanchwah.enterprise.sso_routes import router as sso_router
from gleanchwah.security.jwt import JWTManager

logger = logging.getLogger(__name__)


def _init_sso_manager() -> SSOManager:
    sso_manager = SSOManager()
    for provider in ["wecom", "feishu", "google", "microsoft"]:
        client_id = os.getenv(f"GLEANCHWAH_SSO_{provider.upper()}_CLIENT_ID", "")
        client_secret = os.getenv(f"GLEANCHWAH_SSO_{provider.upper()}_CLIENT_SECRET", "")
        redirect_uri = os.getenv(f"GLEANCHWAH_SSO_{provider.upper()}_REDIRECT_URI", "")
        if client_id and client_secret:
            sso_manager.register(provider, client_id, client_secret, redirect_uri)
            logger.debug("SSO provider registered from env: %s", provider)
    return sso_manager


def _add_middleware(
    app: FastAPI,
    billing_manager: BillingManager,
    enable_rate_limit: bool,
    enable_quota: bool,
    enable_audit: bool,
) -> None:
    if enable_rate_limit:
        app.add_middleware(
            RateLimitMiddleware,
            enabled=os.getenv("GLEANCHWAH_RATE_LIMIT", "true").lower() == "true",
        )
        logger.debug("Rate limit middleware enabled")
    if enable_quota:
        app.add_middleware(QuotaMiddleware, billing_manager=billing_manager, enabled=True)
        logger.debug("Quota middleware enabled")
    if enable_audit:
        app.add_middleware(
            AuditMiddleware,
            audit_db_path=os.getenv(
                "GLEANCHWAH_AUDIT_DB",
                str(__import__("pathlib").Path.home() / ".gleanchwah" / "data" / "audit.db"),
            ),
        )
        logger.debug("Audit middleware enabled")


def setup_enterprise(
    app: FastAPI,
    *,
    jwt_manager: JWTManager | None = None,
    sso_manager: SSOManager | None = None,
    billing_manager: BillingManager | None = None,
    ui_base_url: str = "http://localhost:5173",
    enable_audit: bool = True,
    enable_rate_limit: bool = True,
    enable_quota: bool = True,
) -> dict[str, Any]:
    """Register all enterprise routes and middleware on the FastAPI app.

    All parameters are optional — if a manager is None, the corresponding
    feature is skipped with a warning.  This allows incremental rollout.

    Returns:
        A dict of initialized components for further use.
    """
    components: dict[str, Any] = {}

    if jwt_manager is None:
        jwt_manager = JWTManager()
        logger.debug("Auto-initialized JWTManager")
    components["jwt_manager"] = jwt_manager

    if sso_manager is None:
        sso_manager = _init_sso_manager()
    init_sso_routes(sso_manager, jwt_manager, ui_base_url)
    app.include_router(sso_router)
    components["sso_manager"] = sso_manager
    logger.debug("SSO routes registered: %s", sso_manager.registered_providers)

    if billing_manager is None:
        billing_manager = BillingManager()
    init_billing_routes(billing_manager)
    app.include_router(billing_router)
    components["billing_manager"] = billing_manager
    logger.debug("Billing routes registered")

    _add_middleware(app, billing_manager, enable_rate_limit, enable_quota, enable_audit)

    return components
