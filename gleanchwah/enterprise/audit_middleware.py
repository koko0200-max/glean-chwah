"""Audit logging middleware — records all API requests to audit DB.

Captures: timestamp, user, method, path, status, duration, IP, user_agent.
Provides a structured audit trail for compliance and security analysis.

Usage::

    from gleanchwah.enterprise.audit_middleware import AuditMiddleware
    app.add_middleware(AuditMiddleware, audit_db_path="~/.gleanchwah/data/audit.db")
"""

from __future__ import annotations

import logging
import sqlite3
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger(__name__)

DEFAULT_AUDIT_DB = Path.home() / ".gleanchwah" / "data" / "audit.db"

# Paths that are too noisy to audit (health checks, metrics, static assets)
_SKIP_PATHS: frozenset[str] = frozenset(
    {
        "/api/health",
        "/api/metrics",
        "/favicon.ico",
    }
)

_SKIP_PREFIXES: tuple[str, ...] = (
    "/assets/",
    "/static/",
)


class AuditMiddleware(BaseHTTPMiddleware):
    """Records API requests to a SQLite audit database.

    Captures structured audit events for every non-trivial request.
    Sensitive headers (Authorization, Cookie) are never stored.
    """

    def __init__(
        self,
        app: Callable,
        audit_db_path: str | Path = DEFAULT_AUDIT_DB,
        skip_paths: frozenset[str] | None = None,
        skip_prefixes: tuple[str, ...] | None = None,
    ) -> None:
        super().__init__(app)
        self._db_path = Path(audit_db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._skip_paths = skip_paths or _SKIP_PATHS
        self._skip_prefixes = skip_prefixes or _SKIP_PREFIXES
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(
                str(self._db_path),
                check_same_thread=False,
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
        return self._conn

    def _init_db(self) -> None:
        """Create audit table if not exists."""
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp    TEXT NOT NULL DEFAULT (datetime('now')),
                username     TEXT DEFAULT '',
                method       TEXT NOT NULL,
                path         TEXT NOT NULL,
                status       INTEGER NOT NULL DEFAULT 0,
                duration_ms  INTEGER NOT NULL DEFAULT 0,
                ip           TEXT DEFAULT '',
                user_agent   TEXT DEFAULT '',
                org_id       INTEGER DEFAULT 1,
                request_id   TEXT DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_audit_timestamp
                ON audit_log(timestamp);
            CREATE INDEX IF NOT EXISTS idx_audit_username
                ON audit_log(username);
            CREATE INDEX IF NOT EXISTS idx_audit_path
                ON audit_log(path);
        """)
        self.conn.commit()

    def _should_skip(self, path: str) -> bool:
        if path in self._skip_paths:
            return True
        for prefix in self._skip_prefixes:  # noqa: SIM110
            if path.startswith(prefix):
                return True
        return False

    def _extract_user(self, request: Request) -> str:
        """Extract username from request state (set by auth middleware)."""
        return getattr(request.state, "username", "") or ""

    def _extract_ip(self, request: Request) -> str:
        """Extract client IP, respecting X-Forwarded-For."""
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
        if request.client:
            return request.client.host
        return ""

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        if self._should_skip(request.url.path):
            return await call_next(request)

        start = time.monotonic()
        response: Response = await call_next(request)
        duration_ms = int((time.monotonic() - start) * 1000)

        try:
            self.conn.execute(
                "INSERT INTO audit_log "
                "(timestamp, username, method, path, status, duration_ms, "
                "ip, user_agent, org_id, request_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    datetime.now(UTC).isoformat(),
                    self._extract_user(request),
                    request.method,
                    request.url.path[:500],
                    response.status_code,
                    duration_ms,
                    self._extract_ip(request),
                    request.headers.get("User-Agent", "")[:300],
                    getattr(request.state, "org_id", 1),
                    getattr(request.state, "request_id", ""),
                ),
            )
            self.conn.commit()
        except Exception as e:
            logger.debug("Audit write failed: %s", e)

        return response

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
