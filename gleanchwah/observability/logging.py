"""Structured JSON logging with request-ID propagation.

Provides:
    - ``setup_logging()`` — one-call init: JSON format, request-ID injection
    - ``get_request_id()`` — extract or generate a correlation ID
    - ``RequestIDFilter`` — injects request_id into every log record
    - ``StructuredFormatter`` — emits JSON logs (one line per record)

Usage::

    from gleanchwah.observability.logging import setup_logging
    setup_logging()   # call once at startup

Then all loggers emit JSON::

    {"timestamp":"2026-07-25T00:30:00.123","level":"INFO","logger":"gleanchwah.api",
     "request_id":"a1b2c3","message":"Starting server on :8765"}
"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import uuid
from datetime import UTC, datetime
from typing import Any

# ── Context variable for request ID ─────────────────────────────────────────

_request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id",
    default="",
)


def get_request_id() -> str:
    """Return the current request ID, or generate one if missing."""
    rid = _request_id_var.get()
    if not rid:
        rid = uuid.uuid4().hex[:12]
        _request_id_var.set(rid)
    return rid


def set_request_id(rid: str) -> None:
    """Set the request ID for the current context."""
    _request_id_var.set(rid)


class RequestIDFilter(logging.Filter):
    """Inject request_id into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id_var.get() or "-"
        return True


# ── JSON Formatter ──────────────────────────────────────────────────────────


class StructuredFormatter(logging.Formatter):
    """Emit one JSON object per log line."""

    def __init__(self, *, include_extra: bool = True) -> None:
        super().__init__()
        self._include_extra = include_extra

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "message": record.getMessage(),
        }
        if record.exc_info and record.exc_info[1]:
            data["exception"] = str(record.exc_info[1])

        if self._include_extra:
            for key in dir(record):
                if key.startswith("otel_"):
                    data[key] = getattr(record, key)

        return json.dumps(data, ensure_ascii=False, default=str)


# ── One-call setup ──────────────────────────────────────────────────────────


def setup_logging(level: int = logging.INFO, json_output: bool = True) -> None:
    """Configure root logger for structured JSON output.

    Args:
        level: Log level (default INFO).
        json_output: If True, use StructuredFormatter (JSON). If False,
                     use a human-readable format suitable for terminal.
    """
    root = logging.getLogger()
    root.setLevel(level)

    # Remove existing handlers
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(level)

    if json_output:
        handler.setFormatter(StructuredFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s [%(request_id)s]: %(message)s",
                datefmt="%Y-%m-%dT%H:%M:%S",
            )
        )

    handler.addFilter(RequestIDFilter())
    root.addHandler(handler)

    # Silence noisy libs
    for noisy in ("urllib3", "httpx", "chromadb", "matplotlib"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    root.info(
        "Structured logging initialised (json=%s, level=%s)",
        json_output,
        logging.getLevelName(level),
    )
