"""Quota enforcement middleware — blocks LLM calls when quota is exhausted.

Intercepts /api/chat and /api/agents/*/chat endpoints. Before the request
reaches the LLM, checks if the org has remaining token quota. If not,
returns HTTP 429 with a clear message.

Usage::

    from gleanchwah.enterprise.quota_middleware import QuotaMiddleware
    app.add_middleware(QuotaMiddleware, billing_manager=bm)
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from gleanchwah.enterprise.billing import BillingManager

logger = logging.getLogger(__name__)

# Endpoints that consume LLM tokens
_LLM_PATHS: tuple[str, ...] = (
    "/api/chat",
    "/api/agents/",
)

# Minimum tokens needed for a single LLM call
_MIN_TOKENS_PER_CALL = 100


class QuotaMiddleware(BaseHTTPMiddleware):
    """Pre-checks token quota before LLM-consuming requests.

    Does not block non-LLM endpoints. On quota exhaustion returns 429.
    """

    def __init__(
        self,
        app: Callable,
        billing_manager: BillingManager,
        enabled: bool = True,
        min_tokens_per_call: int = _MIN_TOKENS_PER_CALL,
    ) -> None:
        super().__init__(app)
        self._billing = billing_manager
        self._enabled = enabled
        self._min_tokens = min_tokens_per_call

    def _is_llm_call(self, method: str, path: str) -> bool:
        """Check if this request will consume LLM tokens."""
        if method != "POST":
            return False
        for prefix in _LLM_PATHS:  # noqa: SIM110
            if path.startswith(prefix) and "chat" in path:
                return True
        return False

    def _get_org_id(self, request: Request) -> int:
        """Extract org_id from request state (set by auth middleware)."""
        return getattr(request.state, "org_id", 1)

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        if not self._enabled:
            return await call_next(request)

        if not self._is_llm_call(request.method, request.url.path):
            return await call_next(request)

        org_id = self._get_org_id(request)

        try:
            if not self._billing.check_quota(org_id, self._min_tokens):
                quota = self._billing.get_quota(org_id)
                logger.warning(
                    "Quota exhausted: org=%d used=%d limit=%d",
                    org_id,
                    quota["used"],
                    quota["limit"],
                )
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Token quota exceeded",
                        "quota": quota,
                        "upgrade_url": "/settings/billing",
                    },
                    headers={"Retry-After": "3600"},
                )
        except Exception as e:
            # If billing check fails, log but don't block (fail open)
            logger.debug("Quota check failed (fail open): %s", e)

        return await call_next(request)
