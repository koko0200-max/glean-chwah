"""GleanChwah core modules."""

from gleanchwah.core.agent import UnifiedAgent  # noqa: I001
from gleanchwah.core.agent_manager import AgentManager
from gleanchwah.core.event_bus import EventBus
from gleanchwah.core.expert_kits import ExpertKits
from gleanchwah.core.memory import UnifiedMemory
from gleanchwah.core.models import ModelFactory
from gleanchwah.core.skills import SkillSystem
from gleanchwah.core.orchestrator import OrchestratorAgent, AgentCapability, Task, HandoffResult
from gleanchwah.core.bootstrap import bootstrap, AppContext

# ── Core protocols (structural subtyping contracts) ─────────────────
from gleanchwah.core.protocols import (
    IAgent,
    IModelBackend,
    IMemory,
    ISkill,
    ISkillRegistry,
    IEventBus,
    IPlugin,
    ITracer,
    InteractionResult,
    MemoryEntry,
    ToolCall,
    BaseAgent,
    BaseSkill,
)

# ── Exception hierarchy ────────────────────────────────────────────
from gleanchwah.core.exceptions import (
    GleanChwahError,
    AgentRunError,
    AgentBusyError,
    ConfigurationError,
    ModelError,
    RateLimitError,
    SkillNotFoundError,
    SkillExecutionError,
    SkillValidationError,
    MemoryStoreError,
    DatabaseError,
    AuthenticationError,
    AuthorizationError,
    TokenExpiredError,
    PluginSecurityError,
    QuotaExceededError,
    TenantNotFoundError,
    DocumentParseError,
)

__all__ = [
    "UnifiedAgent",
    "AgentManager",
    "EventBus",
    "ExpertKits",
    "UnifiedMemory",
    "ModelFactory",
    "SkillSystem",
    "OrchestratorAgent",
    "AgentCapability",
    "Task",
    "HandoffResult",
    "bootstrap",
    "AppContext",
    # Protocols
    "IAgent",
    "IModelBackend",
    "IMemory",
    "ISkill",
    "ISkillRegistry",
    "IEventBus",
    "IPlugin",
    "ITracer",
    "InteractionResult",
    "MemoryEntry",
    "ToolCall",
    "BaseAgent",
    "BaseSkill",
    # Exceptions
    "GleanChwahError",
    "AgentRunError",
    "AgentBusyError",
    "ConfigurationError",
    "ModelError",
    "RateLimitError",
    "SkillNotFoundError",
    "SkillExecutionError",
    "SkillValidationError",
    "MemoryStoreError",
    "DatabaseError",
    "AuthenticationError",
    "AuthorizationError",
    "TokenExpiredError",
    "PluginSecurityError",
    "QuotaExceededError",
    "TenantNotFoundError",
    "DocumentParseError",
]

# ── FSM 三件套（懒加载，避免给 core 增加额外依赖）──────────────
# fsm 子包零外部依赖，但为保证 `import gleanchwah.core` 不受影响，采用懒导出。

_FSM_EXPORTS = {
    "TaskFSM",
    "State",
    "TransitionRecord",
    "InvalidTransitionError",
    "Blackboard",
    "BlackboardEntry",
    "AccessRecord",
    "Puppeteer",
    "ExecutionBackend",
    "APIBackend",
    "GUIBackend",
    "ExecutionPath",
    "ActionStatus",
    "ActionResult",
    "TaskLifecycleBridge",
}


def __getattr__(name: str):
    """懒加载 FSM 三件套导出。"""
    if name in _FSM_EXPORTS:
        from gleanchwah.core import fsm

        return getattr(fsm, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ += sorted(_FSM_EXPORTS)
