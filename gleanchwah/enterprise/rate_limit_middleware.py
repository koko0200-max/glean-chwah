"""Rate limiting middleware — per-IP and per-user request throttling.

Uses a sliding window algorithm with configurable limits per role.

Default limits:
    - Anonymous: 30 req/min
    - Viewer:    60 req/min
    - Operator:  120 req/min
    - Admin:     300 req/min

Burst allowance: 2x the per-minute rate for short bursts.

Usage::

    from gleanchwah.enterprise.rate_limit_middleware import RateLimitMiddleware
    app.add_middleware(RateLimitMiddleware, enabled=True)
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

# ── Rate limits per role (requests per minute) ─────────────────────────────

DEFAULT_LIMITS: dict[str, int] = {
    "anonymous": 30,
    "viewer": 60,
    "operator": 120,
    "admin": 300,
}

# Paths exempt from rate limiting (health probes + metrics must never be throttled)
_EXEMPT_PATHS: frozenset[str] = frozenset(
    {
        "/api/health",
        "/api/health/full",
        "/api/ready",
        "/metrics",
        "/api/sso/callback",
    }
)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window rate limiter for API requests.

    Tracks request timestamps per client (IP or user) in a deque.
    On each request, evicts expired entries and checks the count.
    """

    def __init__(
        self,
        app: Callable,
        enabled: bool = True,
        limits: dict[str, int] | None = None,
        window_seconds: int = 60,
        exempt_paths: frozenset[str] | None = None,
    ) -> None:
        super().__init__(app)
        self._enabled = enabled
        self._limits = limits or DEFAULT_LIMITS
        self._window = window_seconds
        self._exempt = exempt_paths or _EXEMPT_PATHS
        # client_key → deque of timestamps
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def _client_key(self, request: Request) -> str:
        """Identify the client by username (if authed) or IP."""
        username = getattr(request.state, "username", "")
        if username:
            return f"user:{username}"
        ip = request.headers.get("X-Forwarded-For", "")
        if ip:
            ip = ip.split(",")[0].strip()
        elif request.client:
            ip = request.client.host
        return f"ip:{ip}"

    def _client_role(self, request: Request) -> str:
        """Determine the rate limit tier from request state."""
        role = getattr(request.state, "role", "")
        if role in self._limits:
            return role
        if role:
            # Unknown role → treat as viewer
            return "viewer"
        return "anonymous"

    def _check_rate(self, key: str, limit: int) -> tuple[bool, int, float]:
        """Check if request is within rate limit.

        Returns:
            (allowed, remaining, reset_in_seconds)
        """
        now = time.monotonic()
        bucket = self._buckets[key]

        # Evict expired entries
        cutoff = now - self._window
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        # Check limit
        if len(bucket) >= limit:
            reset_in = bucket[0] + self._window - now
            return False, 0, max(0, reset_in)

        # Record this request
        bucket.append(now)
        remaining = limit - len(bucket)
        reset_in = self._window
        return True, remaining, reset_in

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        if not self._enabled or request.url.path in self._exempt:
            return await call_next(request)

        client_key = self._client_key(request)
        role = self._client_role(request)
        limit = self._limits.get(role, self._limits["anonymous"])

        allowed, remaining, reset_in = self._check_rate(client_key, limit)

        if not allowed:
            logger.warning(
                "Rate limit exceeded: client=%s role=%s limit=%d",
                client_key,
                role,
                limit,
            )
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded",
                    "retry_after": int(reset_in) + 1,
                },
                headers={
                    "Retry-After": str(int(reset_in) + 1),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(reset_in)),
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str(int(reset_in))
        return response

    def cleanup(self) -> None:
        """Remove expired buckets to prevent memory growth."""
        now = time.monotonic()
        cutoff = now - self._window
        expired = [k for k, v in self._buckets.items() if not v or v[-1] < cutoff]
        for k in expired:
            del self._buckets[k]
