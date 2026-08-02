"""
LangFuse / Phoenix 可观测性适配层（P2-1）

解决评测报告 P2-1「接入 LangFuse/Phoenix」：
原有 observability/ 已具备 tracing / metrics / logging / degradation
四件套，本模块作为**可选依赖适配层**，在不破坏「零强制依赖、优雅降级」
原则下，将现有 trace / record_* 事件桥接到 LangFuse 或 Phoenix (Arize)。

设计原则（与现有模块一致）：
    - langfuse / arize-phoenix 缺失 → 完全 no-op，不报错
    - 仅在环境变量启用时才初始化（避免意外外发）
    - 不引入新的强制依赖（放入 pyproject optional-dependencies)

启用方式（二选一）：
    # LangFuse
    export GLEANCHWAH_LANGFUSE_ENABLED=1
    export GLEANCHWAH_LANGFUSE_PUBLIC_KEY=pk-...
    export GLEANCHWAH_LANGFUSE_SECRET_KEY=sk-...
    export GLEANCHWAH_LANGFUSE_HOST=https://cloud.langfuse.com

    # Phoenix (Arize)
    export GLEANCHWAH_PHOENIX_ENABLED=1
    export GLEANCHWAH_PHOENIX_ENDPOINT=http://localhost:6006

桥接点：
    from gleanchwah.observability import trace, record_llm
    # 当启用后，以上调用会自动同步到 LangFuse/Phoenix
"""

from __future__ import annotations

import logging
import os
from typing import Any

from gleanchwah.config import _env_get

logger = logging.getLogger(__name__)

_BACKEND: str | None = None
_CLIENT = None
_ENABLED = False


def is_enabled() -> bool:
    """返回适配层是否启用（环境变量 + 依赖齐全）"""
    return _ENABLED


def get_backend() -> str | None:
    """返回当前生效的后端名称：'langfuse' | 'phoenix' | None"""
    return _BACKEND


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip() in ("1", "true", "True", "yes")


def init() -> None:
    """初始化适配层（幂等）。由应用启动时调用一次即可。

    自动探测优先级：LangFuse → Phoenix。
    任一后端依赖缺失或环境变量未启用时，降级为 no-op。
    """
    global _ENABLED, _BACKEND, _CLIENT

    if _ENABLED:
        return

    # ── LangFuse ──
    if _env_flag("GLEANCHWAH_LANGFUSE_ENABLED"):
        try:
            from langfuse import Langfuse

            _CLIENT = Langfuse(
                public_key=_env_get("GLEANCHWAH_LANGFUSE_PUBLIC_KEY", ""),
                secret_key=_env_get("GLEANCHWAH_LANGFUSE_SECRET_KEY", ""),
                host=_env_get("GLEANCHWAH_LANGFUSE_HOST", "https://cloud.langfuse.com"),
            )
            _BACKEND = "langfuse"
            _ENABLED = True
            logger.info("LangFuse observability adapter enabled")
            return
        except ImportError:
            logger.warning("GLEANCHWAH_LANGFUSE_ENABLED but 'langfuse' not installed; falling back")
        except Exception as e:  # noqa: BLE001
            logger.warning("LangFuse init failed: %s", e)

    # ── Phoenix (Arize) ──
    if _env_flag("GLEANCHWAH_PHOENIX_ENABLED"):
        try:
            # Phoenix 通过 OpenInference 自动埋点；这里仅做可达性探测
            import phoenix as px  # noqa: F401

            _BACKEND = "phoenix"
            _CLIENT = px
            _ENABLED = True
            logger.info(
                "Phoenix observability adapter enabled (collector=%s)",
                _env_get("GLEANCHWAH_PHOENIX_ENDPOINT", "http://localhost:6006"),
            )
            return
        except ImportError:
            logger.warning(
                "GLEANCHWAH_PHOENIX_ENABLED but 'arize-phoenix' not installed; falling back"
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("Phoenix init failed: %s", e)

    # ── 均未启用 → no-op ──
    _ENABLED = False
    logger.debug("Observability adapter disabled (no backend enabled)")


def _safe_flush() -> None:
    """安全 flush（避免进程退出时丢事件）"""
    if not _ENABLED or _CLIENT is None:
        return
    if _BACKEND == "langfuse":
        try:
            _CLIENT.flush()
        except Exception as e:  # noqa: BLE001
            logger.debug("Langfuse flush skipped: %s", e)


def span(name: str, metadata: dict[str, Any] | None = None, **kwargs: Any) -> _SpanCtx:
    """返回一个上下文管理器，包裹一次 trace 并桥接后端。

    Args:
        name: 操作名（如 "agent.run"）
        metadata: 附加属性
    """
    return _SpanCtx(name, metadata or {}, **kwargs)


class _SpanCtx:
    """轻量 span 上下文，兼容现有 trace() 用法"""

    def __init__(self, name: str, metadata: dict[str, Any], **kwargs: Any) -> None:
        self._name = name
        self._meta = metadata
        self._kwargs = kwargs
        self._t0: float = 0.0

    def __enter__(self) -> _SpanCtx:
        if not _ENABLED:
            return self
        self._t0 = __import__("time").perf_counter()
        if _BACKEND == "langfuse" and _CLIENT is not None:
            try:
                self._trace = _CLIENT.trace(name=self._name, metadata=self._meta)
            except Exception as _exc:  # noqa: BLE001
                self._trace = None
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if not _ENABLED:
            return
        dur = (__import__("time").perf_counter() - self._t0) * 1000
        if _BACKEND == "langfuse" and _CLIENT is not None:
            try:
                _CLIENT.event(
                    trace_id=getattr(self, "_trace", None) and self._trace.id,
                    name=self._name,
                    metadata={**self._meta, "duration_ms": round(dur, 2)},
                )
            except Exception as _exc:  # noqa: BLE001
                pass
        _safe_flush()


def record_llm(model: str, prompt_tokens: int, completion_tokens: int, **meta: Any) -> None:
    """桥接 LLM 用量记录到后端（对应 observability.metrics.record_llm）"""
    if not _ENABLED or _BACKEND != "langfuse" or _CLIENT is None:
        return
    try:
        _CLIENT.generation(
            model=model,
            usage={"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
            metadata=meta or None,
        )
        _safe_flush()
    except Exception as e:  # noqa: BLE001
        logger.debug("Langfuse generation record skipped: %s", e)


def shutdown() -> None:
    """进程退出时调用，确保缓冲事件上送"""
    _safe_flush()
    if _BACKEND == "langfuse" and _CLIENT is not None:
        try:
            _CLIENT.flush()
        except Exception as _exc:  # noqa: BLE001
            pass


__all__ = ["init", "is_enabled", "get_backend", "span", "record_llm", "shutdown"]
