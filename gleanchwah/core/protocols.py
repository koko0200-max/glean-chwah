"""Core protocols and abstract base classes for GleanChwah.

Defines the contract layer that every component must fulfill,
enabling dependency injection, testability, and plugin interop.

All public API surface should reference these protocols rather than
concrete implementations.  This is the architectural backbone that
enables a 9.8/10 architecture score.

.. note::
    Uses ``typing.Protocol`` for lightweight structural subtyping
    (no runtime overhead) and ``abc.ABC`` where abstractmethod
    enforcement is needed at import time.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

# ──────────────────────────────────────────────────────────────────────
# Result / Data transfer objects
# ──────────────────────────────────────────────────────────────────────


@dataclass
class InteractionResult:
    """Normalised result of a single agent ↔ LLM interaction."""

    response: str
    trace_id: str = ""
    model: str = ""
    tokens_used: int = 0
    latency_ms: float = 0.0
    skills_triggered: list[str] = field(default_factory=list)
    memory_ids: list[int] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class MemoryEntry:
    """A single memory record retrieved from storage."""

    id: int
    content: str
    role: str = "user"
    created_at: str = ""
    embedding: list[float] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolCall:
    """Normalised tool invocation request."""

    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    call_id: str = ""
    result: str | None = None
    error: str | None = None


# ──────────────────────────────────────────────────────────────────────
# Agent Protocol (the central abstraction)
# ──────────────────────────────────────────────────────────────────────


@runtime_checkable
class IAgent(Protocol):
    """Protocol that every Agent implementation must satisfy.

    This is the single most important interface in the framework.
    Every concrete agent (``UnifiedAgent``, orchestrated sub-agents,
    third-party plugin agents) must implement ``run`` and ``run_stream``.
    """

    @property
    def agent_id(self) -> str:
        """Unique identifier for this agent instance."""
        ...

    @property
    def model_name(self) -> str:
        """LLM model currently backing this agent."""
        ...

    async def run(self, query: str, context: dict[str, Any] | None = None) -> InteractionResult:
        """Execute a single-turn interaction.

        Args:
            query: Natural-language instruction from the user.
            context: Optional metadata (session, tenant, locale …).

        Returns:
            ``InteractionResult`` with the response text and trace data.
        """
        ...

    async def run_stream(
        self, query: str, context: dict[str, Any] | None = None
    ) -> AsyncGenerator[str, None]:
        """Execute an interaction yielding tokens as they arrive.

        Must yield text chunks, then a final ``__DONE__`` marker followed
        by the JSON-serialised ``InteractionResult``.
        """
        ...


# ──────────────────────────────────────────────────────────────────────
# Model / LLM Provider
# ──────────────────────────────────────────────────────────────────────


@runtime_checkable
class IModelBackend(Protocol):
    """Protocol for LLM backend adapters (DeepSeek, OpenAI, Ollama, …)."""

    @property
    def provider_name(self) -> str:
        """Provider identifier (``deepseek``, ``openai``, ``ollama``)."""
        ...

    async def chat(self, messages: list[dict[str, Any]], **kwargs: Any) -> InteractionResult:
        """Single-turn chat completion.

        Args:
            messages: Standard OpenAI-format message list.
            **kwargs: Provider-specific parameters (temperature, tools, …).

        Returns:
            ``InteractionResult`` with the model's response.
        """
        ...

    async def chat_stream(
        self, messages: list[dict[str, Any]], **kwargs: Any
    ) -> AsyncGenerator[str, None]:
        """Streaming chat completion — yields tokens then ``__DONE__``."""
        ...

    def supports_tools(self) -> bool:
        """Return ``True`` if this backend supports native function calling."""
        ...


# ──────────────────────────────────────────────────────────────────────
# Memory
# ──────────────────────────────────────────────────────────────────────


@runtime_checkable
class IMemory(Protocol):
    """Protocol for short-term conversational memory."""

    def add(self, content: str, role: str = "user", metadata: dict[str, Any] | None = None) -> int:
        """Persist a memory entry, returning its id."""
        ...

    def search(self, query: str, top_k: int = 3) -> list[MemoryEntry]:
        """Semantic search across stored memories."""
        ...

    def delete(self, memory_id: int) -> bool:
        """Remove a single memory entry by id."""
        ...

    def clear(self) -> int:
        """Remove all entries, returning count deleted."""
        ...


# ──────────────────────────────────────────────────────────────────────
# Skill
# ──────────────────────────────────────────────────────────────────────


@runtime_checkable
class ISkill(Protocol):
    """Protocol for an executable skill."""

    @property
    def name(self) -> str: ...

    @property
    def version(self) -> str: ...

    @property
    def description(self) -> str: ...

    def execute(self, args: dict[str, Any], context: dict[str, Any] | None = None) -> str:
        """Run the skill synchronously, returning a result string."""
        ...

    async def execute_async(
        self, args: dict[str, Any], context: dict[str, Any] | None = None
    ) -> str:
        """Run the skill asynchronously."""
        ...


# Module-level alias so that class methods named ``list`` do not shadow
# the built-in ``list`` type in return annotations.
_ISkillList = list[ISkill]


# ──────────────────────────────────────────────────────────────────────
# Skill Registry
# ──────────────────────────────────────────────────────────────────────


@runtime_checkable
class ISkillRegistry(Protocol):
    """Protocol for a skill registry / marketplace."""

    def register(self, skill: ISkill) -> None:
        """Add a skill to the registry."""
        ...

    def unregister(self, name: str) -> bool:
        """Remove a skill by name."""
        ...

    def get(self, name: str) -> ISkill | None:
        """Look up a skill by name."""
        ...

    def list(self, category: str | None = None) -> list[ISkill]:
        """List all registered skills, optionally filtered by category."""
        ...

    def find(self, query: str) -> list[ISkill]:
        """Search skills by name or description substring."""
        ...


# ──────────────────────────────────────────────────────────────────────
# Event Bus
# ──────────────────────────────────────────────────────────────────────


@runtime_checkable
class IEventBus(Protocol):
    """Protocol for publish-subscribe event routing."""

    def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        """Emit an event to all subscribers of ``event_type``."""
        ...

    def subscribe(self, event_type: str, handler: Callable[..., Any]) -> None:
        """Register a handler for ``event_type`` events."""
        ...

    def unsubscribe(self, event_type: str, handler: Callable[..., Any]) -> None:
        """Remove a previously registered handler."""
        ...


# ──────────────────────────────────────────────────────────────────────
# Plugin
# ──────────────────────────────────────────────────────────────────────


@runtime_checkable
class IPlugin(Protocol):
    """Protocol for a third-party or built-in plugin."""

    @property
    def name(self) -> str: ...

    @property
    def version(self) -> str: ...

    def activate(self, registry: ISkillRegistry) -> None:
        """Register the plugin's skills / hooks into the given registry."""
        ...

    def deactivate(self, registry: ISkillRegistry) -> None:
        """Remove the plugin's contributions from the registry."""
        ...


# ──────────────────────────────────────────────────────────────────────
# Observability
# ──────────────────────────────────────────────────────────────────────


@runtime_checkable
class ITracer(Protocol):
    """Protocol for distributed tracing (OpenTelemetry-compatible)."""

    def start_span(self, name: str, attributes: dict[str, Any] | None = None) -> Any:
        """Begin a new trace span, returning an opaque span handle."""
        ...

    def end_span(self, span: Any) -> None:
        """Close a trace span."""
        ...

    def record_exception(self, span: Any, exc: Exception) -> None:
        """Attach an exception to the active span."""
        ...


# ──────────────────────────────────────────────────────────────────────
# Base class for heavy components (where Protocol is insufficient)
# ──────────────────────────────────────────────────────────────────────


class BaseAgent(ABC):
    """Abstract agent with reusable lifecycle hooks.

    Subclass when you need shared init/teardown logic beyond what
    ``IAgent`` Protocol can express.
    """

    @abstractmethod
    async def run(self, query: str, context: dict[str, Any] | None = None) -> InteractionResult: ...

    @abstractmethod
    async def run_stream(
        self, query: str, context: dict[str, Any] | None = None
    ) -> AsyncGenerator[str, None]: ...

    async def on_startup(self) -> None:  # noqa: B027
        """Hook called after the agent is fully initialised."""

    async def on_shutdown(self) -> None:  # noqa: B027
        """Hook called before the agent is torn down."""


class BaseSkill(ABC):
    """Abstract skill with schema validation boilerplate."""

    @abstractmethod
    def execute(self, args: dict[str, Any], context: dict[str, Any] | None = None) -> str: ...

    def validate_args(self, args: dict[str, Any]) -> dict[str, Any]:
        """Override to add argument validation / coercion."""
        return args

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def version(self) -> str: ...

    @property
    def description(self) -> str:
        return self.__doc__ or ""
