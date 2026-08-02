"""Multi-AgentManager — lifecycle management for multiple agent instances.

Provides CRUD operations for agent configurations and supports
switching between active agents.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path

from gleanchwah.types import AgentConfig

logger = logging.getLogger(__name__)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS agent_configs (
    id              TEXT PRIMARY KEY,
    name            TEXT    NOT NULL DEFAULT 'default',
    model           TEXT    NOT NULL DEFAULT 'deepseek-chat',
    model_provider  TEXT    NOT NULL DEFAULT 'deepseek',
    system_prompt   TEXT    NOT NULL DEFAULT 'You are a helpful AI assistant.',
    skills          TEXT    NOT NULL DEFAULT '[]',
    expert_kit      TEXT,
    role            TEXT    NOT NULL DEFAULT 'general',
    capabilities    TEXT    NOT NULL DEFAULT '[]',
    workspace       TEXT    NOT NULL DEFAULT './',
    temperature     REAL    NOT NULL DEFAULT 0.7,
    max_tokens      INTEGER NOT NULL DEFAULT 4096,
    learning_enabled INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);
"""


class AgentManager:
    """Thread-safe manager for multi-agent configurations.

    Each agent is identified by a unique ID and stores its configuration
    in a SQLite table.  Exactly one agent may be "current" at any time.

    Typical usage::

        mgr = AgentManager()
        agent = mgr.create(AgentConfig(id="a1", name="coder"))
        mgr.switch("a1")
        current = mgr.current_agent
    """

    def __init__(self, db_path: str | Path = "~/.gleanchwah/data/agents.db") -> None:
        self._lock = threading.Lock()
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._current_id: str | None = None
        self._cache: dict[str, AgentConfig] = {}
        self._dirty = False
        self._conn: sqlite3.Connection | None = None
        self._connect()
        self._load_cache()

    # ── Lifecycle ──────────────────────────────────────────────────────────

    def _connect(self) -> None:
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()
        # Ensure schema has all columns (safe for existing DBs)
        self.migrate_schema()

    def _load_cache(self) -> None:
        rows = self._conn.execute("SELECT * FROM agent_configs").fetchall()  # type: ignore[union-attr]
        for row in rows:
            config = self._row_to_config(row)
            self._cache[config.id] = config
        logger.debug("Loaded %d agent configs", len(self._cache))

    def close(self) -> None:
        """Close the database connection."""
        with self._lock:
            if self._conn:
                self._conn.close()
                self._conn = None

    # ── CRUD ───────────────────────────────────────────────────────────────

    def create(self, config: AgentConfig) -> AgentConfig:
        """Register a new agent configuration.

        If the config's *id* is empty, a UUID is auto-generated.

        Args:
            config: The agent configuration to create.

        Returns:
            The created config (with auto-generated ID if applicable).

        Raises:
            ValueError: If an agent with the same ID already exists.
        """
        if not config.id:
            config = AgentConfig(
                id=uuid.uuid4().hex[:12], **{k: v for k, v in config.__dict__.items() if k != "id"}
            )

        with self._lock:
            if config.id in self._cache:
                raise ValueError(f"Agent {config.id!r} already exists")
            self._cache[config.id] = config
            self._upsert_row(config)
            logger.info("Created agent: %s (%s)", config.name, config.id)
            return config

    def get(self, agent_id: str) -> AgentConfig | None:
        """Retrieve an agent configuration by ID.

        Args:
            agent_id: The agent's unique identifier.

        Returns:
            The ``AgentConfig``, or ``None`` if not found.
        """
        return self._cache.get(agent_id)

    def list(self) -> list[AgentConfig]:
        """Return all registered agent configurations."""
        return list(self._cache.values())

    def update(self, agent_id: str, config: AgentConfig) -> AgentConfig | None:
        """Update an existing agent configuration.

        Only the fields provided in *config* are applied (partial update).

        Args:
            agent_id: The agent to update.
            config: New values (fields set to non-None will be applied).

        Returns:
            The updated config, or ``None`` if not found.
        """
        with self._lock:
            existing = self._cache.get(agent_id)
            if not existing:
                logger.warning("Agent %r not found for update", agent_id)
                return None

            merged = AgentConfig(
                id=agent_id,
                name=config.name if config.name != "default" else existing.name,
                model=config.model if config.model != "deepseek-chat" else existing.model,
                model_provider=config.model_provider
                if config.model_provider != "deepseek"
                else existing.model_provider,
                system_prompt=config.system_prompt
                if config.system_prompt != "You are a helpful AI assistant."
                else existing.system_prompt,
                skills=config.skills if config.skills else existing.skills,
                expert_kit=config.expert_kit if config.expert_kit else existing.expert_kit,
                workspace=config.workspace if config.workspace != "./" else existing.workspace,
                temperature=config.temperature
                if config.temperature != 0.7
                else existing.temperature,
                max_tokens=config.max_tokens if config.max_tokens != 4096 else existing.max_tokens,
                learning_enabled=config.learning_enabled
                if config.learning_enabled != existing.learning_enabled
                else existing.learning_enabled,
                role=config.role if config.role != "general" else existing.role,
                capabilities=config.capabilities if config.capabilities else existing.capabilities,
                use_native_fc=config.use_native_fc
                if config.use_native_fc != existing.use_native_fc
                else existing.use_native_fc,
                max_tool_rounds=config.max_tool_rounds
                if config.max_tool_rounds != 5
                else existing.max_tool_rounds,
                tool_choice=config.tool_choice
                if config.tool_choice != "auto"
                else existing.tool_choice,
            )
            self._cache[agent_id] = merged
            self._upsert_row(merged)
            logger.info("Updated agent: %s", agent_id)
            return merged

    def delete(self, agent_id: str) -> bool:
        """Delete an agent configuration.

        If the deleted agent was the current agent, ``current_agent``
        reverts to ``None``.

        Args:
            agent_id: The agent to delete.

        Returns:
            ``True`` on success, ``False`` if not found.
        """
        with self._lock:
            if agent_id not in self._cache:
                return False
            del self._cache[agent_id]
            self._conn.execute("DELETE FROM agent_configs WHERE id = ?", (agent_id,))  # type: ignore[union-attr]
            self._conn.commit()  # type: ignore[union-attr]
            if self._current_id == agent_id:
                self._current_id = None
            logger.info("Deleted agent: %s", agent_id)
            return True

    def find_by_role(self, role: str) -> list[AgentConfig]:
        """Return all agents matching a role (e.g. 'coder', 'analyst')."""
        return [a for a in self._cache.values() if a.role == role]

    def find_by_capability(self, keyword: str) -> list[AgentConfig]:
        """Return agents whose capabilities list contains *keyword*.

        Matches case-insensitively against the agent's capabilities list
        and skill names.
        """
        kw = keyword.lower()
        matches = []
        for a in self._cache.values():
            caps = [c.lower() for c in a.capabilities]
            if kw in caps:
                matches.append(a)
                continue
            # Also match on skill names
            if any(kw in s.lower() for s in a.skills):
                matches.append(a)
        return matches

    def migrate_schema(self) -> None:
        """Add missing columns for older databases.

        Safe to call on startup; only adds columns that don't exist.
        """
        _columns = {
            "name": "TEXT NOT NULL DEFAULT ''",
            "model": "TEXT NOT NULL DEFAULT 'deepseek-chat'",
            "model_provider": "TEXT NOT NULL DEFAULT 'deepseek'",
            "system_prompt": "TEXT NOT NULL DEFAULT ''",
            "skills": "TEXT NOT NULL DEFAULT '[]'",
            "expert_kit": "TEXT NOT NULL DEFAULT ''",
            "role": "TEXT NOT NULL DEFAULT 'general'",
            "capabilities": "TEXT NOT NULL DEFAULT '[]'",
            "workspace": "TEXT NOT NULL DEFAULT ''",
            "temperature": "REAL NOT NULL DEFAULT 0.7",
            "max_tokens": "INTEGER NOT NULL DEFAULT 4096",
            "learning_enabled": "INTEGER NOT NULL DEFAULT 1",
            "updated_at": "TEXT NOT NULL DEFAULT ''",
        }
        for col, defn in _columns.items():
            try:
                self._conn.execute(f"ALTER TABLE agent_configs ADD COLUMN {col} {defn}")
            except Exception as _exc:
                logger.debug("Non-critical error in agent_manager", exc_info=True)
        try:
            self._conn.commit()
        except AttributeError:
            logger.debug("Non-critical error in agent_manager", exc_info=True)

    # ── Switching ──────────────────────────────────────────────────────────

    def switch(self, agent_id: str) -> AgentConfig | None:
        """Switch the current active agent.

        Args:
            agent_id: The agent to switch to.

        Returns:
            The selected agent config, or ``None`` if not found.
        """
        with self._lock:
            config = self._cache.get(agent_id)
            if not config:
                logger.warning("Cannot switch to unknown agent %r", agent_id)
                return None
            self._current_id = agent_id
            logger.info("Switched to agent: %s (%s)", config.name, agent_id)
            return config

    @property
    def current_agent(self) -> AgentConfig | None:
        """Return the currently active agent configuration."""
        if self._current_id is None:
            return None
        return self._cache.get(self._current_id)

    # ── Persistence helpers ────────────────────────────────────────────────

    def _upsert_row(self, config: AgentConfig) -> None:
        now = datetime.now().isoformat()
        self._conn.execute(  # type: ignore[union-attr]
            """INSERT OR REPLACE INTO agent_configs
            (id, name, model, model_provider, system_prompt, skills, expert_kit,
             role, capabilities,
             workspace, temperature, max_tokens, learning_enabled, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                config.id,
                config.name,
                config.model,
                config.model_provider,
                config.system_prompt,
                json.dumps(config.skills),
                config.expert_kit,
                config.role,
                json.dumps(config.capabilities),
                config.workspace,
                config.temperature,
                config.max_tokens,
                1 if config.learning_enabled else 0,
                now,
            ),
        )
        self._conn.commit()  # type: ignore[union-attr]

    @staticmethod
    def _row_to_config(row: sqlite3.Row) -> AgentConfig:
        skills: list[str] = []
        try:
            skills = json.loads(row["skills"] or "[]")
        except Exception as _exc:
            logger.debug("Non-critical error in agent_manager", exc_info=True)

        capabilities: list[str] = []
        try:
            capabilities = json.loads(row["capabilities"] or "[]")
        except Exception as _exc:
            logger.debug("Non-critical error in agent_manager", exc_info=True)

        return AgentConfig(
            id=row["id"],
            name=row["name"],
            model=row["model"],
            model_provider=row["model_provider"],
            system_prompt=row["system_prompt"],
            skills=skills,
            expert_kit=row["expert_kit"],
            role=row["role"] if "role" in row.keys() else "general",  # noqa: SIM118
            capabilities=capabilities,
            workspace=row["workspace"],
            temperature=row["temperature"],
            max_tokens=row["max_tokens"],
            learning_enabled=bool(row["learning_enabled"]),
        )
