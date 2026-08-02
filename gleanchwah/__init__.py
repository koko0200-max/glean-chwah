"""GleanChwah — Universal AI Agent Framework."""

__version__ = "0.9.2"
__author__ = "GleanChwah Project"
__license__ = "MIT"

from .core.agent import UnifiedAgent
from .core.memory import UnifiedMemory
from .core.orchestrator import OrchestratorAgent as Orchestrator
from .core.skills import SkillSystem
from .observability import init_observability_adapter, observability_adapter_enabled


# P2-2: SDK 便捷入口——pip install gleanchwah 后可直接 import 使用，
# 无需深入内部模块路径。
def serve_api(host: str = "0.0.0.0", port: int = 8000, reload: bool = False) -> None:  # nosec B104 — server default; configurable
    """启动统一 FastAPI 服务（P1-4 入口的 SDK 包装）。

    会在启动时自动初始化可观测性适配层（LangFuse/Phoenix，若启用）。
    """
    init_observability_adapter()
    from .api import serve as _serve

    _serve(host=host, port=port, reload=reload)


__all__ = [
    "Orchestrator",
    "SkillSystem",
    "UnifiedAgent",
    "UnifiedMemory",
    "serve_api",
    "init_observability_adapter",
    "observability_adapter_enabled",
]
