"""LLM provider fallback router (P2, OmniRoute-style resilience).

The double-loop's crystallization / reflection stages will eventually call an
LLM. To keep the loop robust against a single provider outage, this module
provides a small *provider fallback* layer:

* ``LLMProvider`` — a backend that turns a prompt into text. Injectable, so it
  is fully testable offline and providers can be swapped at runtime.
* ``LLMRouter`` — orders providers by priority and, on failure, retries the
  same provider a few times (exponential backoff) then falls back to the next
  one. A simple circuit breaker temporarily ejects a provider after repeated
  failures so a dead endpoint does not slow every call.
* No hard dependencies: a built-in ``MockProvider`` guarantees the loop can run
  with zero LLM configuration; real backends (OpenAI / Anthropic / DashScope /
  ...) are registered by the caller via an injectable ``complete`` callable and
  may lazily import their SDK only when invoked.

This is a forward-looking resilience building block. L0/L1 today are rule- and
sandbox-driven and do not require an LLM, but the router is ready to be wired
into the crystallization reflection step without touching the rest of the code.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """Raised when an LLM provider fails to produce a completion."""


class AllProvidersFailed(Exception):
    """Raised when every configured provider failed."""


@dataclass
class LLMProvider:
    """A pluggable LLM backend.

    ``complete(prompt, **kwargs) -> str`` turns a prompt into text and may raise
    on failure. ``weight`` is a soft priority hint (higher tried first);
    ``name`` identifies the provider in logs / circuit-breaker state.
    """

    name: str
    complete: Callable[..., str]
    weight: int = 1

    def __call__(self, prompt: str, **kwargs) -> str:
        return self.complete(prompt, **kwargs)


class MockProvider:
    """Deterministic provider for tests / zero-LLM fallback.

    Returns a canned response and can be told to fail a fixed number of times
    before succeeding, to exercise retry / backoff / circuit-breaking.
    """

    def __init__(self, name: str = "mock", response: str = "ok", fail_times: int = 0) -> None:
        self.name = name
        self._response = response
        self._fail_left = fail_times
        self.calls = 0

    def complete(self, prompt: str, **kwargs) -> str:
        self.calls += 1
        if self._fail_left > 0:
            self._fail_left -= 1
            raise LLMError(f"{self.name} simulated failure")
        return prompt if self._response == "<prompt>" else self._response


class LLMRouter:
    """Tries providers in priority order with fallback + resilience guards.

    Args:
        backoff_base: seconds for exponential backoff between retries of the
            *same* provider on transient failure (0 disables sleeping).
        breaker_threshold: a provider is temporarily ejected after this many
            consecutive failures (0 disables the breaker).
        breaker_cooldown: seconds a tripped provider stays ejected.
        max_attempts: per-provider retry budget before falling back.
    """

    def __init__(
        self,
        backoff_base: float = 0.0,
        breaker_threshold: int = 0,
        breaker_cooldown: float = 30.0,
        max_attempts: int = 3,
    ) -> None:
        self._providers: list[LLMProvider] = []
        self._backoff = backoff_base
        self._breaker_threshold = breaker_threshold
        self._breaker_cooldown = breaker_cooldown
        self._max_attempts = max_attempts
        self._consecutive: dict[str, int] = {}
        self._tripped_until: dict[str, float] = {}

    def add(self, provider: LLMProvider) -> LLMRouter:
        self._providers.append(provider)
        self._providers.sort(key=lambda p: p.weight, reverse=True)
        return self

    def _available(self, now: float) -> list[LLMProvider]:
        out = [
            p
            for p in self._providers
            if p.name not in self._tripped_until or self._tripped_until[p.name] <= now
        ]
        return out or list(self._providers)

    def complete(self, prompt: str, max_attempts: int | None = None, **kwargs) -> str:
        budget = max_attempts or self._max_attempts
        now = time.monotonic()
        available = self._available(now)
        last_err: Exception | None = None
        for provider in available:
            for attempt in range(budget):
                try:
                    return provider(prompt, **kwargs)
                except Exception as exc:  # any failure -> retry / next provider
                    logger.warning("llm provider %s failed: %s", provider.name, exc)
                    last_err = exc
                    self._on_fail(provider.name, now)
                    if self._backoff and attempt < budget - 1:
                        time.sleep(self._backoff * (2**attempt))
        raise AllProvidersFailed(
            f"all {len(available)} llm providers failed",
        ) from last_err

    def _on_fail(self, name: str, now: float) -> None:
        self._consecutive[name] = self._consecutive.get(name, 0) + 1
        if self._breaker_threshold and self._consecutive[name] >= self._breaker_threshold:
            self._tripped_until[name] = now + self._breaker_cooldown
            logger.warning("llm provider %s tripped (breaker)", name)

    def _on_success(self, name: str) -> None:
        self._consecutive[name] = 0
        self._tripped_until.pop(name, None)


def build_router(
    providers: list[LLMProvider] | None = None, include_mock: bool = True
) -> LLMRouter:
    """Build a router.

    If ``providers`` is given they are registered (no network is touched). By
    default a ``MockProvider`` is appended so the loop can run with zero LLM
    configuration. Callers register real providers (OpenAI / Anthropic /
    DashScope / ...) via ``LLMProvider(name=..., complete=...)`` with a lazily
    imported backend, keeping this module dependency-free.
    """
    router = LLMRouter()
    for p in providers or []:
        router.add(p)
    if include_mock and not any(p.name == "mock" for p in router._providers):
        router.add(LLMProvider(name="mock", complete=MockProvider().complete))
    return router
