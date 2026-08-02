"""Prometheus metrics — counters, histograms, gauges for GleanChwah.

Exposes:
    - ``/metrics`` endpoint via ``mount_metrics(app)``
    - Request-level: QPS, latency, error rate (auto-tracked via middleware)
    - Agent-level: inference duration, token usage, tool call count
    - System-level: memory, skills count, active agents

All counters/histograms are lazily created on first access so the
``prometheus_client`` dependency is optional — graceful degradation
to no-op metrics when not installed.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

_PROM_AVAILABLE = False
try:
    import prometheus_client

    _PROM_AVAILABLE = True
except ImportError:
    logger.debug("prometheus_client not installed — metrics endpoint disabled")

# ── Metric definitions (lazy) ───────────────────────────────────────────────

_counters: dict[str, Any] = {}
_histograms: dict[str, Any] = {}
_gauges: dict[str, Any] = {}


def _ensure():
    if not _PROM_AVAILABLE:
        return False
    if not _counters:
        _init()
    return True


def _init():
    """Register all metrics once."""
    _counters["http_requests_total"] = prometheus_client.Counter(
        "gleanchwah_http_requests_total",
        "Total HTTP requests",
        ["method", "path", "status"],
    )
    _counters["llm_calls_total"] = prometheus_client.Counter(
        "gleanchwah_llm_calls_total",
        "Total LLM API calls",
        ["provider", "model", "status"],
    )
    _counters["tool_calls_total"] = prometheus_client.Counter(
        "gleanchwah_tool_calls_total",
        "Total tool calls",
        ["tool_name", "status"],
    )
    _counters["anomalies_detected_total"] = prometheus_client.Counter(
        "gleanchwah_anomalies_detected_total",
        "Total anomalies detected",
        ["severity"],
    )

    _histograms["http_request_duration_seconds"] = prometheus_client.Histogram(
        "gleanchwah_http_request_duration_seconds",
        "HTTP request latency",
        ["method", "path"],
        buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
    )
    _histograms["llm_inference_duration_seconds"] = prometheus_client.Histogram(
        "gleanchwah_llm_inference_duration_seconds",
        "LLM inference latency",
        ["provider", "model"],
        buckets=(0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0),
    )
    _histograms["agent_execution_duration_seconds"] = prometheus_client.Histogram(
        "gleanchwah_agent_execution_duration_seconds",
        "Agent full execution latency",
        ["agent_id"],
        buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
    )

    _gauges["active_skills"] = prometheus_client.Gauge(
        "gleanchwah_active_skills",
        "Number of active skills",
    )
    _gauges["active_agents"] = prometheus_client.Gauge(
        "gleanchwah_active_agents",
        "Number of registered agents",
    )
    _gauges["memory_entries"] = prometheus_client.Gauge(
        "gleanchwah_memory_entries",
        "Total memory entries",
    )
    _gauges["tokens_used_total"] = prometheus_client.Gauge(
        "gleanchwah_tokens_used_total",
        "Token usage (last call, total)",
    )


# ── Public recording API ────────────────────────────────────────────────────


def record_http(method: str, path: str, status: int, duration_s: float) -> None:
    if not _ensure():
        return
    status_group = f"{status // 100}xx"
    _counters["http_requests_total"].labels(
        method=method, path=_normalize(path), status=status_group
    ).inc()
    _histograms["http_request_duration_seconds"].labels(
        method=method, path=_normalize(path)
    ).observe(duration_s)


def record_llm(provider: str, model: str, status: str = "success", duration_s: float = 0.0) -> None:
    if not _ensure():
        return
    _counters["llm_calls_total"].labels(provider=provider, model=model, status=status).inc()
    if duration_s > 0:
        _histograms["llm_inference_duration_seconds"].labels(
            provider=provider, model=model
        ).observe(duration_s)


def record_tool(tool_name: str, status: str = "success") -> None:
    if not _ensure():
        return
    _counters["tool_calls_total"].labels(tool_name=tool_name, status=status).inc()


def record_agent(agent_id: str, duration_s: float) -> None:
    if not _ensure():
        return
    _histograms["agent_execution_duration_seconds"].labels(agent_id=agent_id).observe(duration_s)


def record_anomaly(severity: str) -> None:
    if not _ensure():
        return
    _counters["anomalies_detected_total"].labels(severity=severity).inc()


def set_skills_count(n: int) -> None:
    if not _ensure():
        return
    _gauges["active_skills"].set(n)


def set_agents_count(n: int) -> None:
    if not _ensure():
        return
    _gauges["active_agents"].set(n)


def set_memory_entries(n: int) -> None:
    if not _ensure():
        return
    _gauges["memory_entries"].set(n)


def set_tokens_used(n: int) -> None:
    if not _ensure():
        return
    _gauges["tokens_used_total"].set(n)


def _normalize(path: str) -> str:
    """Collapse dynamic path segments for cardinality control."""
    import re

    # Replace UUIDs, hex IDs, numeric IDs with placeholders
    path = re.sub(r"/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "/{uuid}", path)
    path = re.sub(r"/[0-9a-f]{6,}", "/{id}", path)
    path = re.sub(r"/\d{3,}", "/{num}", path)
    return path


# ── Metrics endpoint ────────────────────────────────────────────────────────


def metrics_response() -> str:
    """Return Prometheus text format metrics."""
    if not _ensure():
        return "# prometheus_client not installed\n"
    from prometheus_client import REGISTRY, generate_latest

    return generate_latest(REGISTRY).decode("utf-8")


def mount_metrics(app: Any, path: str = "/metrics") -> None:
    """Mount the /metrics endpoint on a FastAPI/Starlette app.

    The route is ALWAYS registered so the SPA catch-all never hijacks
    ``/metrics`` (returning HTML instead of Prometheus text). When
    ``prometheus_client`` is not installed, ``metrics_response()`` returns a
    plain comment explaining metrics are disabled.
    """
    from fastapi.responses import PlainTextResponse

    @app.get(path)
    async def metrics_endpoint():
        return PlainTextResponse(metrics_response(), media_type="text/plain; version=0.0.4")

    logger.debug("Prometheus metrics exposed at %s", path)
