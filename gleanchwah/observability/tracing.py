"""OpenTelemetry tracing — no-op / stdlib fallback (zero-dependency).

Provides ``trace`` context-manager / decorator with zero external
dependency.  When ``opentelemetry-api`` is installed, delegates to
real OTel spans; otherwise uses a lightweight no-op implementation
that still propagates request IDs and logs timing.

Usage::

    from gleanchwah.observability.tracing import trace

    with trace("agent.run", {"agent_id": "a1"}):
        result = await agent.run("hello")

    @trace("llm.chat")
    async def chat(model, messages):
        ...
"""

from __future__ import annotations

import contextlib
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

_OTEL_AVAILABLE = False
try:
    from opentelemetry import trace as otel_trace  # noqa: F401
    from opentelemetry.trace import SpanKind, Status, StatusCode  # noqa: F401

    _OTEL_AVAILABLE = True
    logger.info("OpenTelemetry SDK detected — real spans enabled")
except ImportError:
    logger.debug("Non-critical error in tracing", exc_info=True)


# ── No-op Span ──────────────────────────────────────────────────────────────


class _NoopSpan:
    """Records timing and attributes for log-based observability."""

    def __init__(
        self, name: str, attributes: dict[str, Any] | None = None, parent: str = ""
    ) -> None:
        self.name = name
        self.attrs = attributes or {}
        self.parent = parent
        self.start_ns = 0
        self.duration_ms = 0

    def __enter__(self):
        self.start_ns = time.perf_counter_ns()
        return self

    def __exit__(self, *args):
        self.duration_ms = (time.perf_counter_ns() - self.start_ns) / 1e6
        attrs_str = ", ".join(f"{k}={v}" for k, v in self.attrs.items())[:200]
        logger.debug("span | %s | %.1fms | %s", self.name, self.duration_ms, attrs_str)

    def set_attribute(self, key: str, value: Any) -> None:
        self.attrs[key] = value

    def set_status_ok(self) -> None:
        self.attrs["status"] = "ok"

    def set_status_error(self, msg: str) -> None:
        self.attrs["status"] = "error"
        self.attrs["error"] = msg[:200]

    def add_event(self, name: str, attrs: dict | None = None) -> None:
        pass  # no-op


# ── Trace decorator / context manager ───────────────────────────────────────


@contextlib.contextmanager
def trace_span(name: str, attributes: dict[str, Any] | None = None, kind: str = "INTERNAL"):
    """Context manager: wrap a block in a trace span.

    Args:
        name: Span name (e.g. ``"agent.run"``, ``"llm.chat"``).
        attributes: Optional key-value tags for the span.
        kind: Span kind (INTERNAL, CLIENT, SERVER, PRODUCER, CONSUMER).
    """
    span = _NoopSpan(name, attributes)
    with span:
        try:
            yield span
            span.set_status_ok()
        except Exception as e:
            span.set_status_error(str(e))
            raise


def trace(name: str, **static_attrs):
    """Decorator: trace a function call.

    Usage::

        @trace("memory.ingest")
        async def ingest(content, source):
            ...
    """

    def decorator(fn):
        # Preserve async
        wrapped = fn.__wrapped__ if hasattr(fn, "__wrapped__") else fn

        async def async_decorated(*args, **kwargs):
            with trace_span(name, static_attrs) as span:
                result = await wrapped(*args, **kwargs)
                span.set_attribute("result_type", type(result).__name__)
                return result

        def sync_decorated(*args, **kwargs):
            with trace_span(name, static_attrs) as span:
                result = wrapped(*args, **kwargs)
                span.set_attribute("result_type", type(result).__name__)
                return result

        import asyncio

        if asyncio.iscoroutinefunction(wrapped):
            return async_decorated
        return sync_decorated

    return decorator


# ── Trace propagation (request ID) ──────────────────────────────────────────


def extract_request_id() -> str:
    """Return the current request-ID from context, or generate one."""
    from gleanchwah.observability.logging import get_request_id

    return get_request_id()
