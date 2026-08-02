"""Shared FastAPI factory for GleanChwah.

This module extracts the core app-building logic that is common to both the
Electron desktop backend (``desktop/server/api.py``) and the headless SDK entry
(``gleanchwah/api.py``). Keeping it in one place guarantees that extensions,
health probes, metrics and CORS evolve together instead of drifting apart.

Usage::

    from desktop.server.factory import build_core_app

    # Headless SDK API
    app = build_core_app(title="拾遗 (GleanChwah) API", desktop=False)

    # Desktop API base (auth/audit/static/routes are added on top)
    app = build_core_app(title="GleanChwah Desktop API", desktop=True)
"""

from __future__ import annotations

import logging
import os
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from gleanchwah import __version__ as _GC_VERSION
from gleanchwah.enterprise.health import setup_health_routes
from gleanchwah.observability.metrics import mount_metrics, record_http
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("gleanchwah.desktop.api")

_START_TIME = time.time()


class MetricsMiddleware(BaseHTTPMiddleware):
    """Record HTTP request latency/status into the metrics registry."""

    async def dispatch(self, request: Request, call_next):
        start = time.time()
        response = await call_next(request)
        duration = time.time() - start
        record_http(request.method, request.url.path, response.status_code, duration)
        return response


def _cors_origins(desktop: bool) -> list[str]:
    """Return CORS origins based on mode and env override.

    In headless/server mode the default is permissive (``*``) for local
    development convenience, but **every production or internal-test
    deployment must override this via GLEANCHWAH_CORS_ORIGINS**.
    A startup warning is emitted when the wildcard default is active.
    """
    env = os.environ.get("GLEANCHWAH_CORS_ORIGINS", "")
    if env.strip():
        return [o.strip() for o in env.split(",") if o.strip()]
    if desktop:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    logger.warning(
        "CORS allows all origins (headless default). "
        "Set GLEANCHWAH_CORS_ORIGINS for production/internal-test deployments."
    )
    return ["*"]


def _build_openapi_tags(desktop: bool) -> list[dict[str, str]]:
    tags = [
        {"name": "health", "description": "健康检查 + 元信息"},
        {"name": "hub", "description": "社区 Hub 生态"},
        {"name": "registry", "description": "社区 Registry"},
        {"name": "multimodal", "description": "多模态网关"},
        {"name": "workflow", "description": "工作流引擎"},
        {"name": "observability", "description": "可观测性"},
        {"name": "dashboard", "description": "Dashboard 聚合指标"},
    ]
    if desktop:
        tags.extend(
            [
                {"name": "auth", "description": "认证/授权"},
                {"name": "chat", "description": "对话接口（流式/同步）"},
                {"name": "agents", "description": "Agent 管理"},
                {"name": "skills", "description": "技能列表"},
                {"name": "kits", "description": "套件（技能合集）"},
                {"name": "plugins", "description": "插件生命周期"},
                {"name": "memory", "description": "长期记忆查询"},
                {"name": "learning", "description": "自学习技能审批"},
                {"name": "admin", "description": "管理员功能（审计/配置）"},
                {"name": "olap", "description": "OLAP 数据分析"},
            ]
        )
    return tags


def build_core_app(
    title: str = "GleanChwah API",
    desktop: bool = False,
    include_health: bool = True,
) -> FastAPI:
    """Build the canonical FastAPI app with shared routers and middleware.

    Args:
        title: OpenAPI document title.
        desktop: When ``True`` use Electron-friendly CORS defaults and tag set;
            when ``False`` use permissive defaults suitable for headless SDK use.
        include_health: When ``True`` register the shared health probes from
            ``enterprise.health``.Callers that define their own ``/api/health``
            (e.g. the desktop backend) can set this to ``False``.

    Returns:
        A FastAPI instance including health, metrics and extension routers.
    """
    description = (
        "拾遗（GleanChwah）统一 API 入口。\n\n"
        "项目：Glean = 拾取，Chwah = 青花；拾取那不可多得的美好。\n\n"
        "本入口聚合健康检查、监控指标以及社区扩展（Hub / Registry / "
        "Multimodal / Workflow / Observability / Dashboard）等公共路由。"
    )
    enable_docs = os.getenv("GLEANCHWAH_ENABLE_DOCS", "1") == "1"
    app = FastAPI(
        title=title,
        version=_GC_VERSION,
        description=description,
        openapi_tags=_build_openapi_tags(desktop),
        docs_url="/docs" if enable_docs else None,
        redoc_url="/redoc" if enable_docs else None,
        openapi_url="/openapi.json" if enable_docs else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(desktop),
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_middleware(MetricsMiddleware)
    mount_metrics(app)

    if include_health:
        setup_health_routes(app, version=_GC_VERSION)

    from desktop.server.extensions import include_extensions

    include_extensions(app)

    logger.info("GleanChwah core API ready (desktop=%s)", desktop)
    return app
