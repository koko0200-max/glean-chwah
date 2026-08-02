"""Audit logging middleware — records every API call to SQLite.

Captures: who, what (method+path), when, status, duration, IP, user agent.
All sensitive fields (passwords, tokens) are redacted before storage.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = logging.getLogger(__name__)

# Fields to redact from request bodies and headers
REDACT_KEYS = {"password", "token", "api_key", "secret", "authorization", "cookie"}
REDACT_VALUE = "***REDACTED***"


class AuditLogger:
    """Thread-safe SQLite audit log with redaction."""

    def __init__(self, db_path: str | Path = "~/.gleanchwah/data/audit.db") -> None:
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._connect()
        logger.debug("Audit log at %s", self.db_path)

    def _connect(self) -> None:
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp   TEXT NOT NULL DEFAULT (datetime('now')),
                method      TEXT NOT NULL,
                path        TEXT NOT NULL,
                status_code INTEGER,
                duration_ms REAL,
                username    TEXT DEFAULT '',
                role        TEXT DEFAULT '',
                ip_address  TEXT DEFAULT '',
                user_agent  TEXT DEFAULT '',
                request_body TEXT DEFAULT '',
                response_summary TEXT DEFAULT ''
            )
        """)
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_log(timestamp)")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(username)")
        self._conn.commit()

    def log(
        self,
        method: str,
        path: str,
        status_code: int,
        duration_ms: float,
        username: str = "",
        role: str = "",
        ip_address: str = "",
        user_agent: str = "",
        request_body: str = "",
        response_summary: str = "",
    ) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO audit_log (method, path, status_code, duration_ms, username, role, ip_address, user_agent, request_body, response_summary) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    method,
                    path[:500],
                    status_code,
                    duration_ms,
                    username,
                    role,
                    ip_address,
                    user_agent[:300],
                    _redact_body(request_body)[:2000],
                    _redact_body(response_summary)[:500],
                ),
            )
            self._conn.commit()

    def query(
        self,
        limit: int = 100,
        username: str = "",
        method: str = "",
        since: str = "",
    ) -> list[dict[str, Any]]:
        with self._lock:
            sql = "SELECT * FROM audit_log WHERE 1=1"
            params: list = []
            if username:
                sql += " AND username = ?"
                params.append(username)
            if method:
                sql += " AND method = ?"
                params.append(method.upper())
            if since:
                sql += " AND timestamp >= ?"
                params.append(since)
            sql += " ORDER BY id DESC LIMIT ?"
            params.append(limit)
            rows = self._conn.execute(sql, params).fetchall()
            return [{k: row[k] for k in row.keys()} for row in rows]  # noqa: SIM118

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def _redact_body(body: str) -> str:
    """Tries to parse JSON and redact sensitive keys."""
    if not body:
        return ""
    try:
        data = json.loads(body)
        if isinstance(data, dict):
            for k in data:
                if k.lower() in REDACT_KEYS:
                    data[k] = REDACT_VALUE
        return json.dumps(data, ensure_ascii=False)
    except (json.JSONDecodeError, TypeError):
        return body[:2000]  # truncate non-JSON bodies


class AuditMiddleware(BaseHTTPMiddleware):
    """Starlette middleware that logs every request."""

    def __init__(self, app, audit: AuditLogger, jwt_manager=None):
        super().__init__(app)
        self._audit = audit
        self._jwt = jwt_manager

    async def dispatch(self, request: Request, call_next):
        start = time.time()
        username = role = ""

        # Extract user from JWT if possible
        if self._jwt:
            auth = request.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                payload = self._jwt.verify(auth[7:])
                if payload:
                    username = payload.sub
                    role = payload.role

        # Capture request body for auditing (redacted)
        body = ""
        if request.method in ("POST", "PUT", "PATCH"):
            try:
                raw = await request.body()
                body = raw.decode("utf-8", errors="replace")
            except Exception as _exc:
                logger.debug("Non-critical error in audit", exc_info=True)

        # Process request
        response = await call_next(request)

        duration_ms = (time.time() - start) * 1000

        # Log
        self._audit.log(
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round(duration_ms, 2),
            username=username,
            role=role,
            ip_address=request.client.host if request.client else "",
            user_agent=request.headers.get("User-Agent", ""),
            request_body=body,
        )

        return response
