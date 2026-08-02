"""Security response headers middleware.

Adds best-practice HTTP security headers to every response,
improving the OWASP Top 10 posture.  Headers are configured
once at app startup and applied by Starlette middleware.

Headers applied (configurable):
    - ``Strict-Transport-Security`` (HSTS) — force HTTPS
    - ``X-Content-Type-Options`` — prevent MIME sniffing
    - ``X-Frame-Options`` — prevent clickjacking
    - ``X-XSS-Protection`` — legacy XSS filter
    - ``Content-Security-Policy`` — restrict resource origins
    - ``Referrer-Policy`` — control referrer leakage
    - ``Permissions-Policy`` — restrict browser features

Usage::

    from gleanchwah.enterprise.security_headers import SecurityHeadersMiddleware
    app.add_middleware(SecurityHeadersMiddleware)
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger(__name__)

# ── Default header values (industry best-practices, OWASP ASVS L2) ──

_DEFAULT_HEADERS: dict[str, str] = {
    # HSTS — 1 year, include subdomains (set max-age=0 for development)
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    # Block MIME-type sniffing
    "X-Content-Type-Options": "nosniff",
    # Prevent clickjacking (use frame-ancestors in CSP for finer control)
    "X-Frame-Options": "DENY",
    # Legacy XSS auditor (redundant with CSP but defense-in-depth)
    "X-XSS-Protection": "1; mode=block",
    # Referrer policy — send only same-origin
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # Content-Security-Policy — default deny, allow self
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "font-src 'self' data:; "
        "connect-src 'self' https:; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    ),
    # Permissions-Policy — disable everything by default
    "Permissions-Policy": ("camera=(), microphone=(), geolocation=(), interest-cohort=()"),
}

# Relaxed CSP for local/desktop usage
_DEV_HEADERS: dict[str, str] = {
    **_DEFAULT_HEADERS,
    "Strict-Transport-Security": "max-age=0",
    "Content-Security-Policy": (
        "default-src 'self' 'unsafe-inline' 'unsafe-eval'; "
        "connect-src *; "
        "img-src * data:; "
        "frame-ancestors 'none'"
    ),
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Inject OWASP-recommended security headers into every response.

    Args:
        app: Next ASGI application in the middleware chain.
        headers: Custom header overrides (merged with defaults).
        development: If True, use relaxed CSP suitable for local dev.
    """

    def __init__(
        self,
        app: Callable[..., Any],
        headers: dict[str, str] | None = None,
        development: bool = False,
    ) -> None:
        super().__init__(app)
        base = _DEV_HEADERS if development else _DEFAULT_HEADERS
        self._headers = {**base, **(headers or {})}
        logger.info(
            "Security headers middleware active (%d headers, dev=%s)",
            len(self._headers),
            development,
        )

    async def dispatch(self, request: Request, call_next: Callable[..., Any]) -> Response:
        response: Response = await call_next(request)
        for name, value in self._headers.items():
            response.headers.setdefault(name, value)
        return response
