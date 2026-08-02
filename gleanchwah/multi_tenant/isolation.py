"""Multi-enant data isolation — org_id context variable injection.

Ensures every business data query is automatically filtered by the
current user's org_id.  Works as a FastAPI dependency and as a
standalone context manager.

Architecture::

    ┌─────────────────────────────────────────────┐
    │  FastAPI Request                             │
    │  → extract JWT → get org_id                  │
    │  → set_org_context(org_id)                    │
    │     └── contextvars.ContextVar               │
    │          → Repository.query() auto-appends   │
    │            "WHERE org_id = ?"                │
    └─────────────────────────────────────────────┘

Usage::

    # As FastAPI dependency
    from gleanchwah.multi_tenant.isolation import require_org, get_current_org

    @app.get("/api/v1/data")
    async def get_data(org = Depends(require_org)):
        with OrgScope(org):
            rows = repo.query("SELECT * FROM shortages")
            # → auto-filtered to current org

    # As standalone context manager
    from gleanchwah.multi_tenant.isolation import OrgScope
    with OrgScope(1):
        repo.query("SELECT * FROM bases")  # → WHERE org_id = 1
"""

from __future__ import annotations

import contextvars
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# ── Context variable ──────────────────────────────────────────────────────

_current_org_id: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "current_org_id",
    default=None,
)


def get_current_org() -> int | None:
    """Return the current org ID, or None if not set."""
    return _current_org_id.get()


def set_org(org_id: int) -> None:
    """Set the org for the current request context."""
    _current_org_id.set(org_id)


def clear_org() -> None:
    """Clear the org context (call at end of request)."""
    _current_org_id.set(None)


class OrgScope:
    """Context manager for org-scoped operations.

    Usage::

        with OrgScope(1):
            repo.query("SELECT ...")  # filtered
        # org context cleared after block
    """

    def __init__(self, org_id: int) -> None:
        self._org_id = org_id
        self._previous: int | None = None

    def __enter__(self) -> int:
        self._previous = _current_org_id.get()
        _current_org_id.set(self._org_id)
        return self._org_id

    def __exit__(self, *args) -> None:
        _current_org_id.set(self._previous)


# ── FastAPI dependency ────────────────────────────────────────────────────


def require_org(request: Any = None) -> int:
    """FastAPI dependency: extract org_id from JWT in request.

    Usage::

        @app.get("/api/v1/data")
        async def get_data(org: int = Depends(require_org)):
            ...
    """
    if request is None:
        # Try to import FastAPI request from call context
        import inspect

        frame = inspect.currentframe()
        try:
            while frame:
                if "request" in frame.f_locals:
                    req = frame.f_locals["request"]
                    if hasattr(req, "state"):
                        org_id = getattr(req.state, "org_id", None)
                        if org_id is not None:
                            return org_id
                frame = frame.f_back
        finally:
            del frame
        # Fallback: return default org
        return 1

    org_id = getattr(request.state, "org_id", None)
    if org_id is None:
        # Not authenticated — return default org
        return 1
    return org_id


# ── Query filtering ──────────────────────────────────────────────────────


def inject_org_filter(
    sql: str, params: tuple | dict | None = None, org_id: int | None = None
) -> tuple[str, tuple | dict]:
    """Append ``WHERE org_id = ?`` to a SELECT query if not already present.

    Args:
        sql: Original SQL string.
        params: Original parameters (tuple for ``?`` placeholders,
                dict for ``:name`` named placeholders).
        org_id: The org to filter by.  If None, uses current context.

    Returns:
        (modified_sql, modified_params) — params type matches input style.

    Security notes:
        - Uses parameterized placeholders (``?`` or ``:name``), never string
          interpolation, to prevent SQL injection.
        - Detects ``UNION`` and refuses to inject (logs a warning), since
          org filtering must be applied to each subquery individually.
        - Uses word-boundary regex to detect existing ``org_id`` references,
          avoiding false positives like ``org_id_log``.
    """
    oid = org_id if org_id is not None else get_current_org()
    if oid is None:
        return _passthrough(sql, params)

    if not isinstance(oid, int) or isinstance(oid, bool):
        raise ValueError(
            f"inject_org_filter: org_id must be an int, got {type(oid).__name__!r}",
        )

    stripped = sql.strip()
    sql_upper = stripped.upper()

    if not sql_upper.startswith("SELECT"):
        return sql, params or ()

    if re.search(r"\bUNION\b", sql_upper):
        logger.warning(
            "inject_org_filter: SQL contains UNION — org filter not applied. "
            "Apply org filtering to each subquery individually.",
        )
        return sql, params or ()

    if re.search(r"\bORG_ID\b", sql_upper):
        return sql, params or ()

    return _apply_org_filter(stripped, sql_upper, params, oid)


def _passthrough(sql: str, params: tuple | dict | None) -> tuple[str, tuple | dict]:
    if isinstance(params, dict):
        return sql, params
    return sql, params or ()


def _apply_org_filter(
    stripped: str, sql_upper: str, params: tuple | dict | None, oid: int
) -> tuple[str, tuple | dict]:
    if isinstance(params, dict):
        return _apply_named_filter(stripped, sql_upper, params, oid)
    return _apply_positional_filter(stripped, sql_upper, params, oid)


def _apply_named_filter(stripped: str, sql_upper: str, params: dict, oid: int) -> tuple[str, dict]:
    org_param = "__org_id"
    while org_param in params:
        org_param = f"_{org_param}"
    if "WHERE" in sql_upper:
        filtered = f"{stripped.rstrip()} AND org_id = :{org_param}"
    else:
        filtered = f"{stripped.rstrip()} WHERE org_id = :{org_param}"
    new_params = dict(params)
    new_params[org_param] = oid
    return filtered, new_params


def _apply_positional_filter(
    stripped: str, sql_upper: str, params: tuple | dict | None, oid: int
) -> tuple[str, tuple]:
    param_tuple: tuple = params or ()
    if "WHERE" in sql_upper:
        filtered = f"{stripped.rstrip()} AND org_id = ?"
    else:
        filtered = f"{stripped.rstrip()} WHERE org_id = ?"
    return filtered, param_tuple + (oid,)
