"""SDK for writing GleanChwah plugins.

Defines the base class all plugins inherit from, the plugin context
injected at load time, and the plugin manifest metadata structure.
"""

from __future__ import annotations

import logging
from abc import ABC
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from gleanchwah.types import Event

if TYPE_CHECKING:
    # Forward references — these subsystems will be defined elsewhere
    # in the GleanChwah project.
    class SkillSystem:
        """Skill management subsystem (forward reference)."""

    class UnifiedMemory:
        """Unified memory subsystem (forward reference)."""

    class EventBus:
        """Core event bus (forward reference)."""

        def publish(self, event: Event, sync: bool = False) -> None: ...

    class ModelFactory:
        """LLM model factory (forward reference)."""


logger = logging.getLogger(__name__)


# ── Plugin Context ────────────────────────────────────────────────────────


@dataclass
class PluginContext:
    """Context injected into a plugin when it is loaded.

    Provides access to GleanChwah subsystems and a data directory
    that is unique to this plugin.
    """

    config: dict[str, Any]
    """Plugin-specific configuration dictionary."""

    skill_system: SkillSystem
    """Reference to the GleanChwah skill management subsystem."""

    memory: UnifiedMemory
    """Reference to the unified memory subsystem."""

    event_bus: EventBus
    """Reference to the core event bus for publishing/subscribing."""

    model_factory: ModelFactory
    """Reference to the LLM model factory."""

    data_dir: str
    """Filesystem path to a data directory owned by this plugin.

    The directory is created automatically before the plugin is loaded.
    Use it to store plugin-local state, caches, or assets.
    """


# ── Plugin Manifest ───────────────────────────────────────────────────────


@dataclass
class PluginManifest:
    """Declared metadata for a plugin package.

    This manifest is parsed from the plugin's entry point or
    from a ``plugin.yaml`` / ``plugin.json`` shipped with the plugin.
    """

    name: str
    """Unique name of the plugin (e.g. ``web-search``)."""

    version: str
    """Semantic version string (e.g. ``1.2.0``)."""

    description: str = ""
    """Human-readable description of what the plugin does."""

    author: str = ""
    """Author or organisation that created the plugin."""

    entry_point: str = ""
    """Dotted path to the plugin class (e.g. ``my_plugin.plugin:MyPlugin``)."""

    dependencies: list[str] = field(default_factory=list)
    """List of pip dependency strings (``package>=version``)."""

    min_gleanchwah_version: str = "0.1.0"
    """Minimum GleanChwah framework version required by this plugin."""


# ── Base Plugin ───────────────────────────────────────────────────────────


class BasePlugin(ABC):  # noqa: B024
    """Abstract base class that all GleanChwah plugins must subclass.

    Plugins implement lifecycle hooks (``on_load``, ``on_unload``)
    and can react to events via ``on_event``.

    Example::

        from gleanchwah.plugin.sdk import BasePlugin, PluginContext, Event

        class MyPlugin(BasePlugin):
            name = "my-plugin"
            version = "1.0.0"
            description = "Does something useful"

            async def on_load(self, ctx: PluginContext) -> None:
                self.ctx = ctx
                ctx.config  # plugin-specific configuration

            async def on_unload(self, ctx: PluginContext) -> None:
                # Clean up resources
                pass

            async def on_event(self, event: Event) -> None:
                if event.type == Event.TOOL_CALL:
                    # React to tool calls
                    pass
    """

    # ── Plugin metadata (override in subclass) ────────────────────────

    name: str = ""
    """Human-readable plugin name. **Must** be overridden."""

    version: str = "0.1.0"
    """Plugin version string."""

    description: str = ""
    """Short description of the plugin's purpose."""

    # ── Hooks ─────────────────────────────────────────────────────────

    async def on_load(self, context: PluginContext) -> None:
        """Called after the plugin has been loaded and activated.

        Use this hook to initialise resources, register event handlers,
        or validate configuration.

        Args:
            context: The plugin context providing access to GleanChwah
                subsystems and a plugin-local data directory.
        """
        logger.debug("Plugin '%s' v%s loaded.", self.name, self.version)

    async def on_unload(self, context: PluginContext) -> None:
        """Called when the plugin is being deactivated or uninstalled.

        Use this hook to release resources, close connections, and
        clean up any state.

        Args:
            context: The same plugin context that was passed to
                :meth:`on_load`.
        """
        logger.debug("Plugin '%s' v%s unloaded.", self.name, self.version)

    async def on_event(self, event: Event) -> None:
        """Handle a system event.

        Subclasses override this to react to events of interest.
        The default implementation is a no-op.

        Args:
            event: The event payload (see :class:`gleanchwah.types.Event`).
        """
        _ = event  # default: no-op
