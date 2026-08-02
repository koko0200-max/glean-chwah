"""Regression tests for the token-bucket rate limiter (§5.7)."""

from gleanchwah.multi_tenant.rate_limit import RateLimiter, TokenBucket


def test_token_bucket_allows_within_capacity():
    b = TokenBucket(rate=10, capacity=5)
    assert all(b.consume(1) for _ in range(5))
    assert b.consume(1) is False  # exhausted


def test_token_bucket_refills():
    b = TokenBucket(rate=100, capacity=2)
    assert b.consume(2) is True
    assert b.consume(1) is False
    import time

    time.sleep(0.05)  # ~5 tokens refilled at 100/s
    assert b.consume(1) is True


def test_rate_limiter_limits_after_exhaustion():
    limiter = RateLimiter(default_rate=2, default_period=1000, burst_multiplier=1.0)
    assert limiter.check("u") is True
    assert limiter.check("u") is True
    assert limiter.check("u") is False  # capacity 2 exhausted


def test_rate_limiter_fresh_bucket_per_key():
    limiter = RateLimiter(default_rate=5, default_period=1000, burst_multiplier=1.0)
    assert limiter.check("user:1") is True
    assert limiter.check("user:2") is True  # independent bucket
    assert limiter.remaining("user:1") == 4
