"""API authentication middleware for GleanChwah desktop server.

Provides a simple Bearer token check that can be enabled via config::

    # ~/.gleanchwah/config.json
    {
        "desktop": {
            "api_port": 19880,
            "auth": {
                "enabled": true,
                "token": "my-secret-token"
            }
        }
    }

When ``auth.enabled`` is ``true``, all routes except ``/api/health``
require ``Authorization: Bearer <token>``.

When disabled (default), all routes are public — suitable for localhost
use behind Electron.

Security model:
    - Local desktop:  disabled by default (Electron renders the UI, not
                      the user's browser)
    - LAN / remote:   enable auth + set a strong token
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

PUBLIC_PATHS: tuple[str, ...] = ("/api/health",)

_WWW_AUTH_HEADER = {"WWW-Authenticate": "Bearer"}


class AuthMiddleware(BaseHTTPMiddleware):
    """Bearer token validation for non-public routes."""

    def __init__(
        self,
        app: Callable,
        token: str,
        enabled: bool = True,
        public_paths: tuple[str, ...] = PUBLIC_PATHS,
    ) -> None:
        super().__init__(app)
        self._token = token
        self._enabled = enabled
        self._public = public_paths

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        if not self._enabled or request.url.path in self._public:
            return await call_next(request)

        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return JSONResponse(
                {"detail": "Missing Bearer token"},
                status_code=401,
                headers=_WWW_AUTH_HEADER,
            )

        provided = auth[7:]  # strip "Bearer "
        if provided != self._token:
            logger.warning("Invalid API token from %s", request.client)
            return JSONResponse(
                {"detail": "Invalid token"},
                status_code=403,
            )

        return await call_next(request)


def get_auth_config(desktop_cfg: dict[str, Any]) -> dict[str, Any] | None:
    """Extract auth config from desktop settings, or return None if disabled.

    Returns a dict with ``token`` and ``enabled`` keys that can be
    passed directly to ``app.add_middleware(AuthMiddleware, **kwargs)``.
    """
    auth_cfg = desktop_cfg.get("auth", {})
    enabled = auth_cfg.get("enabled", False)
    token = auth_cfg.get("token", "")

    if not enabled or not token:
        logger.debug("API auth disabled — all routes public")
        return None

    logger.info("API auth enabled — Bearer token required")
    return {"token": token, "enabled": True}
