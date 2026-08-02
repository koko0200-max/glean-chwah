"""Health check and readiness probe endpoints.

Provides:
    - GET /api/health      — liveness probe (always 200 if process is alive)
    - GET /api/ready       — readiness probe (checks DB, LLM, critical deps)
    - GET /api/health/full — detailed health for dashboards

Usage::

    from gleanchwah.enterprise.health import setup_health_routes
    setup_health_routes(app, billing_manager=bm, sso_manager=sso)
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

_START_TIME = time.time()


class HealthResponse(BaseModel):
    status: str
    uptime_seconds: float
    version: str


class ReadinessResponse(BaseModel):
    ready: bool
    checks: dict[str, dict[str, Any]]


def _check_sqlite(db_path: str | Path) -> dict[str, Any]:
    """Check SQLite database connectivity."""
    try:
        import sqlite3

        db_path = Path(db_path).expanduser()
        if not db_path.exists():
            return {"status": "skip", "reason": "db not created yet"}
        conn = sqlite3.connect(str(db_path), timeout=2)
        conn.execute("SELECT 1")
        conn.close()
        return {"status": "ok"}
    except Exception as e:
        return {"status": "fail", "error": str(e)}


def _check_llm() -> dict[str, Any]:
    """Check LLM API key presence (does not make a real call)."""
    from gleanchwah.config import _env_get

    api_key = _env_get("GLEANCHWAH_LLM_API_KEY", "") or _env_get("GLEANCHWAH_DEEPSEEK_API_KEY", "")
    if not api_key:
        return {"status": "warn", "reason": "no API key configured"}
    return {"status": "ok", "provider": _env_get("GLEANCHWAH_LLM_PROVIDER", "deepseek")}


def _check_disk_space() -> dict[str, Any]:
    """Check available disk space for data directory."""
    try:
        data_dir = Path.home() / ".gleanchwah" / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        usage = os.statvfs(str(data_dir)) if hasattr(os, "statvfs") else None
        if usage:
            free_mb = (usage.f_bavail * usage.f_frsize) / (1024 * 1024)
            return {"status": "ok" if free_mb > 100 else "warn", "free_mb": round(free_mb, 1)}
        return {"status": "ok", "note": "disk check not available on this platform"}
    except Exception as e:
        return {"status": "warn", "error": str(e)}


def _run_readiness_checks(
    billing_manager: Any = None, sso_manager: Any = None
) -> dict[str, dict[str, Any]]:
    checks: dict[str, dict[str, Any]] = {}
    checks["sqlite_app"] = _check_sqlite(Path.home() / ".gleanchwah" / "data" / "app.db")
    checks["sqlite_billing"] = _check_sqlite(
        Path.home() / ".gleanchwah" / "data" / "usage_billing.db"
    )
    checks["sqlite_audit"] = _check_sqlite(Path.home() / ".gleanchwah" / "data" / "audit.db")
    checks["llm"] = _check_llm()
    checks["disk"] = _check_disk_space()
    if sso_manager is not None:
        checks["sso"] = {
            "status": "ok" if sso_manager.registered_providers else "warn",
            "providers": sso_manager.registered_providers,
        }
    if billing_manager is not None:
        try:
            billing_manager.get_quota(org_id=1)
            checks["billing"] = {"status": "ok"}
        except Exception as e:
            checks["billing"] = {"status": "fail", "error": str(e)}
    return checks


def setup_health_routes(
    app: FastAPI,
    billing_manager: Any = None,
    sso_manager: Any = None,
    version: str = "0.5.0",
) -> None:
    """Register health and readiness routes on the app."""

    @router.get("/api/health", response_model=HealthResponse)
    async def health() -> Any:
        """Liveness probe — always returns 200 if the process is alive."""
        return HealthResponse(
            status="ok",
            uptime_seconds=round(time.time() - _START_TIME, 1),
            version=version,
        )

    @router.get("/api/ready", response_model=ReadinessResponse)
    async def readiness() -> Any:
        """Readiness probe — checks all critical dependencies."""
        checks = _run_readiness_checks(billing_manager, sso_manager)
        all_ok = all(c.get("status") in ("ok", "skip", "warn") for c in checks.values())
        return ReadinessResponse(ready=all_ok, checks=checks)

    @router.get("/api/health/full")
    async def full_health() -> dict[str, Any]:
        """Detailed health information for dashboards."""
        import platform

        from gleanchwah.config import _env_get

        return {
            "status": "ok",
            "uptime_seconds": round(time.time() - _START_TIME, 1),
            "version": version,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "checks": {"llm": _check_llm(), "disk": _check_disk_space()},
            "env": {
                "LLM_PROVIDER": _env_get("GLEANCHWAH_LLM_PROVIDER", "deepseek"),
                "AUTH_ENABLED": os.getenv("GLEANCHWAH_AUTH_ENABLED", "false"),
                "RATE_LIMIT": os.getenv("GLEANCHWAH_RATE_LIMIT", "true"),
                "AUDIT": os.getenv("GLEANCHWAH_AUDIT", "true"),
                "DB_TYPE": os.getenv("GLEANCHWAH_DB_TYPE", os.getenv("DB_TYPE", "sqlite")),
            },
        }

    app.include_router(router)
    logger.info("Health routes registered")
