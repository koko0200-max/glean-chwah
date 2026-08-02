"""Offline tests for the LLM provider fallback router (P2)."""

import time

import pytest

from gleanchwah.core.llm_fallback import (
    AllProvidersFailed,
    LLMProvider,
    LLMRouter,
    MockProvider,
    build_router,
)


def _prov(name: str, response: str = "r", fail: int = 0, weight: int = 1):
    return LLMProvider(
        name=name,
        weight=weight,
        complete=MockProvider(name=name, response=response, fail_times=fail).complete,
    )


def test_first_success_returns_without_trying_others():
    r = LLMRouter()
    a = MockProvider(name="a", response="A")
    b = MockProvider(name="b", response="B")
    r.add(LLMProvider(name="a", complete=a.complete))
    r.add(LLMProvider(name="b", complete=b.complete))
    assert r.complete("hi") == "A"
    assert a.calls == 1 and b.calls == 0


def test_fallback_on_failure():
    r = LLMRouter()
    r.add(_prov("a", fail=99))
    r.add(_prov("b", "B"))
    assert r.complete("hi") == "B"


def test_all_fail_raises():
    r = LLMRouter()
    r.add(_prov("a", fail=99))
    r.add(_prov("b", fail=99))
    with pytest.raises(AllProvidersFailed):
        r.complete("hi")


def test_priority_by_weight():
    r = LLMRouter()
    r.add(_prov("low", "LOW"))
    r.add(_prov("high", "HIGH", weight=10))
    assert r.complete("hi") == "HIGH"


def test_retries_same_provider_until_success():
    r = LLMRouter()
    a = MockProvider(name="a", response="WIN", fail_times=2)
    r.add(LLMProvider(name="a", complete=a.complete))
    assert r.complete("hi") == "WIN"
    assert a.calls == 3  # 2 transient fails + 1 success within max_attempts


def test_circuit_breaker_trips_after_threshold():
    r = LLMRouter(breaker_threshold=2, breaker_cooldown=100.0)
    r.add(_prov("a", fail=99, weight=10))
    r.add(_prov("b", "B"))
    assert r.complete("x") == "B"
    assert r.complete("x") == "B"
    # provider a failed >= threshold and was tripped.
    assert r._consecutive["a"] >= 2
    # on the second call a was excluded (breaker), so b served it directly.
    assert [p.name for p in r._available(time.monotonic())] == ["b"]


def test_build_router_includes_mock_by_default():
    r = build_router()
    assert any(p.name == "mock" for p in r._providers)
    assert r.complete("hi") == "ok"
