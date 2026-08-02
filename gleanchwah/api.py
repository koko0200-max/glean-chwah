"""
拾遗 (GleanChwah) — 统一 API 入口

本模块是 ``desktop/server/factory.py`` 的薄包装：
  1. 提供 ``app`` 对象（FastAPI 实例），由 canonical factory 构建
  2. 提供 ``build_app()`` 与 ``serve()`` 作为 SDK/CLI 入口
  3. 根据环境自动选择 headless（默认）或 desktop 模式

使用方式：
    from gleanchwah.api import app  # 供 uvicorn 引用
    # 或
    gleanchwah-api                   # CLI 启动（headless 模式）
    # 或
    GLEANCHWAH_DESKTOP=1 gleanchwah-api  # 强制 desktop 模式
"""

from __future__ import annotations

import logging
import os
from typing import Any

try:
    from desktop.server.factory import build_core_app
    from fastapi import FastAPI
except ImportError as e:
    raise ImportError(
        "FastAPI 未安装。请运行 `pip install -e .` 或 `pip install fastapi uvicorn`"
    ) from e

from gleanchwah import __version__

__all__ = ["app", "serve", "build_app", "detect_desktop_mode"]

logger = logging.getLogger("gleanchwah.api")


def detect_desktop_mode() -> bool:
    """自动检测是否应以桌面模式启动。

    桌面模式会在存在以下任一信号时启用：
      - 环境变量 ``GLEANCHWAH_DESKTOP=1``
      - 命令行以 ``desktop/server/api.py`` 形式被引用（由 uvicorn 的 ``APP`` 推断）
    """
    if os.environ.get("GLEANCHWAH_DESKTOP", "").strip() == "1":
        return True
    # When the desktop Electron wrapper invokes the server module directly,
    # sys.argv[0] contains desktop/server/api.py.
    import sys

    main_module = getattr(sys.modules.get("__main__"), "__file__", "")
    return "desktop/server/api.py" in main_module


def build_app(
    title: str = "拾遗 (GleanChwah) API",
    version: str = __version__,
    cors_origins: list[str] | None = None,
    desktop: bool | None = None,
) -> FastAPI:
    """构建并返回聚合后的 FastAPI 应用实例。

    Args:
        title: OpenAPI 文档标题。
        version: API 版本号（保留参数以兼容旧调用，实际使用 ``__version__``）。
        cors_origins: 保留参数以兼容旧签名；实际通过 ``GLEANCHWAH_CORS_ORIGINS`` 控制。
        desktop: 是否使用桌面模式。为 ``None`` 时自动检测。

    Returns:
        FastAPI 应用实例。
    """
    if cors_origins is not None:
        logger.warning("cors_origins is deprecated; set GLEANCHWAH_CORS_ORIGINS instead")
    if desktop is None:
        desktop = detect_desktop_mode()
    app = build_core_app(
        title=title,
        desktop=desktop,
        include_health=True,
    )

    @app.get("/", tags=["元信息"], summary="API 根信息")
    async def root() -> dict[str, Any]:
        return {
            "name": title,
            "version": __version__,
            "mode": "desktop" if desktop else "headless",
            "docs": "/docs",
            "openapi": "/openapi.json",
        }

    return app


# 模块级单例：供 `uvicorn gleanchwah.api:app` 直接引用
app: FastAPI = build_app()


def serve(
    host: str = "0.0.0.0",  # nosec B104 — server framework default; configurable via CLI/env
    port: int = 8000,
    reload: bool = False,
    log_level: str = "info",
) -> None:
    """启动 FastAPI 服务（CLI 入口，由 gleanchwah-api 命令调用）。

    自动选择 headless/desktop 模式并打印到日志，无需用户手动选择入口。

    Args:
        host: 监听地址
        port: 监听端口
        reload: 是否启用热重载（开发模式）
        log_level: 日志级别
    """
    try:
        import uvicorn
    except ImportError as e:
        raise ImportError("uvicorn 未安装。请运行 `pip install uvicorn`") from e

    desktop = detect_desktop_mode()
    mode = "desktop" if desktop else "headless"
    logger.info("Starting GleanChwah API (%s mode) on %s:%d (reload=%s)", mode, host, port, reload)
    uvicorn.run(
        "gleanchwah.api:app",
        host=host,
        port=port,
        reload=reload,
        log_level=log_level,
    )


if __name__ == "__main__":  # pragma: no cover
    serve()
