"""Observability package — tracing, metrics, logging, connection pool.

Zero mandatory external dependencies.  All features degrade gracefully:
    - prometheus_client missing → /metrics returns 404-style text
    - opentelemetry-api missing → no-op spans with log-based timing
    - Structured logging always available (stdlib only)
    - Connection pool always available (stdlib sqlite3)
"""

from gleanchwah.observability.degradation import (
    DegradationGuard,
    DegradationManager,
    HealthState,
    SubsystemHealth,
    degradation_manager,
)
from gleanchwah.observability.logging import (
    RequestIDFilter,
    StructuredFormatter,
    get_request_id,
    set_request_id,
    setup_logging,
)
from gleanchwah.observability.metrics import (
    metrics_response,
    mount_metrics,
    record_agent,
    record_anomaly,
    record_http,
    record_llm,
    record_tool,
    set_agents_count,
    set_memory_entries,
    set_skills_count,
    set_tokens_used,
)
from gleanchwah.observability.pool import ConnectionPool, get_connection_pooled
from gleanchwah.observability.tracing import extract_request_id, trace, trace_span


def init_observability_adapter() -> None:
    """Initialize observability adapter (LangFuse/Phoenix) if available.

    Gracefully no-ops when optional dependencies are not installed.
    """
    try:
        from gleanchwah.observability.langfuse_adapter import init_langfuse

        init_langfuse()
    except Exception as _exc:
        pass


def observability_adapter_enabled() -> bool:
    """Check if an external observability adapter is active."""
    try:
        from gleanchwah.observability.langfuse_adapter import is_enabled

        return is_enabled()
    except Exception as _exc:
        return False


__all__ = [
    # Logging
    "setup_logging",
    "get_request_id",
    "set_request_id",
    "StructuredFormatter",
    "RequestIDFilter",
    # Metrics
    "record_http",
    "record_llm",
    "record_tool",
    "record_agent",
    "record_anomaly",
    "set_skills_count",
    "set_agents_count",
    "set_memory_entries",
    "set_tokens_used",
    "mount_metrics",
    "metrics_response",
    # Tracing
    "trace",
    "trace_span",
    "extract_request_id",
    # Pool
    "ConnectionPool",
    "get_connection_pooled",
    # Degradation
    "DegradationGuard",
    "DegradationManager",
    "HealthState",
    "SubsystemHealth",
    "degradation_manager",
    # Observability adapter
    "init_observability_adapter",
    "observability_adapter_enabled",
]
