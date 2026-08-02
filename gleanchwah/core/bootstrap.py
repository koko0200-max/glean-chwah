"""Shared bootstrap — single source of truth for initializing the GleanChwah stack.

Used by both ``gleanchwah.cli`` and ``desktop.server.api`` to avoid ~50 lines of
duplicated init code that previously caused the 5 P0 NameError bugs.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gleanchwah.config import load_config
from gleanchwah.core import EventBus, ModelFactory, OrchestratorAgent, SkillSystem, UnifiedMemory
from gleanchwah.core.agent_manager import AgentManager
from gleanchwah.core.expert_kits import ExpertKits
from gleanchwah.core.permissions import PermissionGate, PermissionMode
from gleanchwah.core.plugin_manager import PluginManager
from gleanchwah.core.providers import build_base_url_map
from gleanchwah.data import SEED_BASES, SEED_PRODUCTS, Repository, auto_migrate
from gleanchwah.learning import Crystallizer, Evaluator, LearningLoop, Nudge, Reflector, Tracker
from gleanchwah.observability.degradation import DegradationGuard, degradation_manager

logger = logging.getLogger(__name__)


@dataclass
class AppContext:
    """All initialized GleanChwah subsystems in one container."""

    config: dict[str, Any]
    event_bus: EventBus
    memory: UnifiedMemory
    model_factory: ModelFactory
    skill_system: SkillSystem
    agent_manager: AgentManager
    expert_kits: ExpertKits
    plugin_manager: PluginManager
    learning_loop: LearningLoop
    tracker: Tracker
    repo: Repository
    orchestrator: OrchestratorAgent
    permission_gate: PermissionGate

    # DegradationGuard instances for core subsystems
    guard_memory: DegradationGuard = field(init=False)
    guard_llm: DegradationGuard = field(init=False)
    guard_skills: DegradationGuard = field(init=False)
    guard_rag: DegradationGuard = field(init=False)
    guard_olap: DegradationGuard = field(init=False)
    guard_sso: DegradationGuard = field(init=False)
    guard_mcp: DegradationGuard = field(init=False)

    # Convenience refs
    nudge: Nudge = field(init=False)

    def __post_init__(self) -> None:
        self.nudge = self.learning_loop.nudge

        # ── Initialize DegradationGuards for core subsystems ──
        self.guard_memory = DegradationGuard("memory", timeout_s=5, max_errors=3, cooldown_s=30)
        self.guard_llm = DegradationGuard("llm", timeout_s=60, max_errors=3, cooldown_s=60)
        self.guard_skills = DegradationGuard("skills", timeout_s=10, max_errors=3, cooldown_s=30)
        self.guard_rag = DegradationGuard("rag", timeout_s=10, max_errors=3, cooldown_s=30)
        self.guard_olap = DegradationGuard("olap", timeout_s=15, max_errors=3, cooldown_s=30)
        self.guard_sso = DegradationGuard("sso", timeout_s=10, max_errors=3, cooldown_s=30)
        self.guard_mcp = DegradationGuard("mcp", timeout_s=10, max_errors=3, cooldown_s=30)

        # Register all guards with the global degradation_manager
        for guard in (
            self.guard_memory,
            self.guard_llm,
            self.guard_skills,
            self.guard_rag,
            self.guard_olap,
            self.guard_sso,
            self.guard_mcp,
        ):
            degradation_manager.register(guard)

    def close(self) -> None:
        """Synchronously close all subsystems that have a ``close()`` method.

        Call this when the application or CLI session is shutting down to
        ensure SQLite WAL files are checkpointed and file handles are
        released.  Safe to call multiple times — each subsystem's
        ``close()`` is idempotent.
        """
        if hasattr(self, "repo") and self.repo:
            self.repo.close()
        if hasattr(self, "tracker") and self.tracker:
            self.tracker.close()
        if hasattr(self, "nudge") and self.nudge:
            self.nudge.close()
        if hasattr(self, "agent_manager") and self.agent_manager:
            self.agent_manager.close()
        if hasattr(self, "skill_system") and self.skill_system:
            self.skill_system.close()
        if hasattr(self, "memory") and self.memory:
            self.memory.close()

    async def aclose(self) -> None:
        """Async close — calls ``close()`` for sync subsystems, then
        awaits ``model_factory.aclose()`` if present.

        Call ``await context.aclose()`` from async contexts such as
        FastAPI shutdown handlers.
        """
        self.close()
        if hasattr(self, "model_factory") and self.model_factory:
            await self.model_factory.aclose()

    def __enter__(self) -> AppContext:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    async def __aenter__(self) -> AppContext:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()


def _init_learning(data_dir: Path, skill_system: Any = None) -> LearningLoop:
    tracker = Tracker(db_path=str(data_dir / "data" / "traces.db"))
    evaluator = Evaluator()
    reflector = Reflector()
    crystallizer = Crystallizer(skills_dir=str(data_dir / "skills" / "crystallized"))
    nudge = Nudge(db_path=str(data_dir / "data" / "nudge.db"))
    return LearningLoop(
        tracker=tracker,
        evaluator=evaluator,
        reflector=reflector,
        crystallizer=crystallizer,
        nudge=nudge,
        skill_system=skill_system,
    )


def _init_business_db(data_dir: Path) -> Repository:
    business_db = str(data_dir / "data" / "business.db")
    ver = auto_migrate(business_db)
    repo = Repository(business_db)
    bases_row = repo.query_one("SELECT COUNT(*) as cnt FROM bases")
    if bases_row is not None and bases_row.get("cnt") == 0:
        repo.insert_rows("bases", SEED_BASES)
    products_row = repo.query_one("SELECT COUNT(*) as cnt FROM products")
    if products_row is not None and products_row.get("cnt") == 0:
        repo.insert_rows("products", SEED_PRODUCTS)
    logger.debug("Business DB v%d ready (%d tables)", ver, len(repo.tables()))
    return repo


def bootstrap(data_dir: Path | None = None) -> AppContext:
    """Create and wire all core GleanChwah components.

    Args:
        data_dir: Root for persistent data (~/.gleanchwah/). Defaults to
                  ``Path.home() / \".gleanchwah\"``.

    Returns:
        ``AppContext`` with all subsystems ready to use.
    """
    cfg = load_config()

    if data_dir is None:
        data_dir = Path.home() / ".gleanchwah"

    for sub in ["data", "memories", "documents", "logs", "plugins", "skills/crystallized"]:
        (data_dir / sub).mkdir(parents=True, exist_ok=True)

    llm = cfg["llm"]
    provider = llm.get("provider", "deepseek")

    event_bus = EventBus()
    memory = UnifiedMemory(memory_dir=str(data_dir / "memories"))
    model_factory = ModelFactory(
        api_keys={provider: llm.get("api_key", "")},
        base_urls=build_base_url_map(),
    )
    skill_system = SkillSystem(db_path=str(data_dir / "data" / "skills.db"))
    agent_manager = AgentManager(db_path=str(data_dir / "data" / "agents.db"))
    expert_kits = ExpertKits()
    expert_kits.scan_directory()
    plugin_manager = PluginManager()

    learning_loop = _init_learning(data_dir, skill_system=skill_system)

    orchestrator = OrchestratorAgent(
        agents=agent_manager,
        skill_registry=skill_system,
        model_factory=model_factory,
        memory=memory,
        event_bus=event_bus,
        learning_loop=learning_loop,
    )

    pmode = PermissionMode(cfg.get("permission_mode", "interactive"))
    permission_gate = PermissionGate(mode=pmode)

    skills_root = Path(__file__).resolve().parent.parent / "skills" / "builtin"
    if skills_root.is_dir():
        loaded = skill_system.scan_directory(skills_root)
        logger.debug("Loaded %d built-in skills from %s", loaded, skills_root)

    repo = _init_business_db(data_dir)

    return AppContext(
        config=cfg,
        event_bus=event_bus,
        memory=memory,
        model_factory=model_factory,
        skill_system=skill_system,
        agent_manager=agent_manager,
        expert_kits=expert_kits,
        plugin_manager=plugin_manager,
        learning_loop=learning_loop,
        tracker=learning_loop.tracker,
        repo=repo,
        orchestrator=orchestrator,
        permission_gate=permission_gate,
    )
