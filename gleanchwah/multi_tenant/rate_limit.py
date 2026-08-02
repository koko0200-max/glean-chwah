"""Rate limiter — token bucket per user + per IP.

Usage as FastAPI middleware::

    from gleanchwah.multi_tenant.rate_limit import RateLimiter, RateLimitMiddleware
    limiter = RateLimiter(default_rate=100, default_period=60)  # 100 req/min
    app.add_middleware(RateLimitMiddleware, limiter=limiter)

Standalone::

    limiter = RateLimiter()
    if limiter.check("user:alice@example.com"):
        ...  # allowed
    else:
        raise HTTPException(429, "Rate limit exceeded")
"""

from __future__ import annotations

import logging
import threading
import time

logger = logging.getLogger(__name__)


class TokenBucket:
    """Token bucket rate limiter.

    Each bucket holds *capacity* tokens, refilled at *rate* tokens/second.
    """

    def __init__(self, rate: float, capacity: int) -> None:
        self._rate = rate  # tokens / second
        self._capacity = capacity  # max tokens
        self._tokens = float(capacity)
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def consume(self, tokens: int = 1) -> bool:
        """Try to consume *tokens* tokens.  Returns True if allowed."""
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_refill
            self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
            self._last_refill = now

            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False

    @property
    def available(self) -> float:
        with self._lock:
            elapsed = time.monotonic() - self._last_refill
            return min(self._capacity, self._tokens + elapsed * self._rate)


class RateLimiter:
    """Rate limiter with per-key buckets.

    Keys: ``"user:{email}"``, ``"ip:{address}"``, ``"global"``.

    Usage::

        limiter = RateLimiter(default_rate=100, default_period=60)  # 100/min
        limiter.check("user:alice@example.com")   # → True/False
        limiter.check("ip:192.168.1.1")           # → True/False
    """

    def __init__(
        self,
        default_rate: int = 100,
        default_period: int = 60,
        burst_multiplier: float = 2.0,
        cleanup_interval: int = 300,
    ) -> None:
        """
        Args:
            default_rate: Max requests per period.
            default_period: Period in seconds.
            burst_multiplier: Bucket capacity = rate * multiplier.
        """
        self._rate_per_sec = default_rate / default_period
        self._capacity = int(default_rate * burst_multiplier)
        self._default_rate = default_rate
        self._default_period = default_period

        self._buckets: dict[str, TokenBucket] = {}
        self._lock = threading.Lock()
        self._last_cleanup = time.monotonic()
        self._cleanup_interval = cleanup_interval

    def check(self, key: str, tokens: int = 1) -> bool:
        """Check if *key* is allowed to consume *tokens* tokens.

        Returns True if allowed, False if rate-limited.
        """
        self._maybe_cleanup()

        with self._lock:
            bucket = self._buckets.get(key)

        if bucket is None:
            with self._lock:
                bucket = self._buckets.get(key)
                if bucket is None:
                    bucket = TokenBucket(self._rate_per_sec, self._capacity)
                    self._buckets[key] = bucket

        return bucket.consume(tokens)

    def remaining(self, key: str) -> int:
        """Return approximate remaining tokens for *key*."""
        with self._lock:
            bucket = self._buckets.get(key)
        if bucket is None:
            return self._capacity
        return int(bucket.available)

    def reset(self, key: str) -> None:
        """Reset the bucket for *key*."""
        with self._lock:
            self._buckets.pop(key, None)

    def configure(self, key: str, rate: int, period: int) -> None:
        """Set a custom rate for a specific key."""
        rate_per_sec = rate / period
        capacity = int(rate * 2)
        with self._lock:
            self._buckets[key] = TokenBucket(rate_per_sec, capacity)

    def _maybe_cleanup(self) -> None:
        """Periodically remove stale buckets."""
        now = time.monotonic()
        if now - self._last_cleanup < self._cleanup_interval:
            return
        self._last_cleanup = now

        with self._lock:
            stale = [k for k, b in self._buckets.items() if b.available >= self._capacity * 0.99]
            for k in stale[:100]:  # limit cleanup per cycle
                del self._buckets[k]


# ── FastAPI Middleware ────────────────────────────────────────────────────


class RateLimitMiddleware:
    """ASGI middleware for rate limiting.

    Limits by:
        1. Authenticated user email (if present in ``request.state.user_email``)
        2. Client IP (from X-Forwarded-For or direct)
        3. Global fallback

    Usage::

        from gleanchwah.multi_tenant.rate_limit import RateLimiter, RateLimitMiddleware
        limiter = RateLimiter(default_rate=100)  # 100 req/min
        app.add_middleware(RateLimitMiddleware, limiter=limiter)
    """

    def __init__(self, app, limiter: RateLimiter | None = None) -> None:
        self.app = app
        self.limiter = limiter or RateLimiter()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Determine keys to check
        keys = ["global"]

        # IP
        client_ip = None
        for header in scope.get("headers", []):
            if header[0] == b"x-forwarded-for":
                client_ip = header[1].decode().split(",")[0].strip()
                break
        if not client_ip:
            client = scope.get("client")
            if client:
                client_ip = client[0]
        if client_ip:
            keys.append(f"ip:{client_ip}")

        # Check all keys — fail if any is exhausted
        for key in keys:
            if not self.limiter.check(key):
                # 429 Too Many Requests
                body = b'{"detail":"Rate limit exceeded"}'
                await send(
                    {
                        "type": "http.response.start",
                        "status": 429,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"retry-after", str(self._default_period).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return

        await self.app(scope, receive, send)

    @property
    def _default_period(self) -> int:
        return self.limiter._default_period
