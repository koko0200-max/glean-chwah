"""Plugin-scoped event bus wrapper.

The :class:`PluginEventBus` wraps the core :class:`EventBus` and
automatically namespaces events under ``plugin.{plugin_name}.{event_type}``
so that plugins never collide with system events or each other.

It also auto-publishes lifecycle events when a plugin is loaded or
unloaded, integrating with the plugin manager's activation flow.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from gleanchwah.types import Event

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


Handler = Callable[[Event], None]
"""Type alias for an event handler callback."""


class PluginEventBus:
    """A plugin-scoped wrapper around the core :class:`EventBus`.

    Every event published through this wrapper is automatically
    namespaced: ``plugin.{plugin_name}.{event_type}``.

    Handlers subscribed via this wrapper are automatically unsubscribed
    when the plugin is unloaded, providing clean lifecycle management.

    Usage::

        bus = PluginEventBus("my-plugin", core_event_bus)
        bus.publish("custom.event", {"key": "value"})
        # → publishes Event(type="plugin.my-plugin.custom.event", ...)

        def on_event(event: Event) -> None:
            logger.info(event.data)

        bus.subscribe("custom.event", handler)
        # → subscribes to "plugin.my-plugin.custom.event"
    """

    def __init__(
        self,
        plugin_name: str,
        core_bus: Any,  # core EventBus — duck-typed for flexibility
    ) -> None:
        """Initialise the plugin-scoped event bus.

        Args:
            plugin_name: Name of the plugin that owns this bus instance.
            core_bus: The core :class:`EventBus` instance from GleanChwah.
        """
        self._plugin_name: str = plugin_name
        self._core_bus = core_bus
        self._handlers: dict[str, list[Handler]] = {}
        """Tracks subscriptions made through this wrapper for cleanup."""

    # ── Namespace helpers ───────────────────────────────────────────

    def _ns(self, event_type: str) -> str:
        """Prepend the plugin namespace to an event type.

        Args:
            event_type: A bare event type string (e.g. ``"config.changed"``).

        Returns:
            The namespaced event type string.
        """
        return f"plugin.{self._plugin_name}.{event_type}"

    @staticmethod
    def plugin_event_type(plugin_name: str, event_type: str) -> str:
        """Build a fully-qualified event type for a given plugin.

        Args:
            plugin_name: The plugin name.
            event_type: The bare event type.

        Returns:
            The namespaced event type string.
        """
        return f"plugin.{plugin_name}.{event_type}"

    @staticmethod
    def parse_namespaced_type(namespaced: str) -> tuple[str, str]:
        """Reverse a namespaced event type into its components.

        Args:
            namespaced: A namespaced event type (e.g. ``"plugin.my-plugin.config.changed"``).

        Returns:
            A ``(plugin_name, event_type)`` tuple.

        Raises:
            ValueError: If the string is not a valid plugin-namespaced event type.
        """
        prefix = "plugin."
        if not namespaced.startswith(prefix):
            raise ValueError(
                f"'{namespaced}' is not a plugin-namespaced event type (expected '{prefix}...')",
            )
        rest = namespaced[len(prefix) :]
        dot_idx = rest.find(".")
        if dot_idx == -1:
            raise ValueError(
                f"'{namespaced}' is malformed: missing event type after plugin name",
            )
        plugin_name = rest[:dot_idx]
        event_type = rest[dot_idx + 1 :]
        return plugin_name, event_type

    # ── Publish ─────────────────────────────────────────────────────

    def publish(
        self,
        event_type: str,
        data: dict[str, Any] | None = None,
        **extra: Any,
    ) -> None:
        """Publish a namespaced event through the core bus.

        The event type is automatically prefixed with the plugin
        namespace.

        Args:
            event_type: Bare event type (e.g. ``"custom.event"``).
            data: Event payload dictionary.
            **extra: Additional keyword arguments merged into *data*.
        """
        merged_data: dict[str, Any] = {}
        if data is not None:
            merged_data.update(data)
        merged_data.update(extra)

        event = Event(
            type=self._ns(event_type),
            data=merged_data,
            source=self._plugin_name,
        )
        self._core_bus.publish(event)
        logger.debug("Published %s", event.type)

    # ── Subscribe / Unsubscribe ─────────────────────────────────────

    def subscribe(self, event_type: str, handler: Handler) -> None:
        """Subscribe to a namespaced event type.

        The handler will only receive events published through *this*
        plugin's namespace.

        Args:
            event_type: Bare event type (e.g. ``"custom.event"``).
            handler: Callback accepting an :class:`Event`.
        """
        ns_type = self._ns(event_type)
        self._handlers.setdefault(ns_type, []).append(handler)
        self._core_bus.subscribe(ns_type, handler)

    def subscribe_raw(self, full_event_type: str, handler: Handler) -> None:
        """Subscribe to an *un-namespaced* event type on the core bus.

        Use this when a plugin needs to listen to system-level events
        (e.g. ``Event.INTERACTION_END``) that are not prefixed with its
        namespace.

        Args:
            full_event_type: The exact event type to subscribe to.
            handler: Callback accepting an :class:`Event`.
        """
        self._handlers.setdefault(full_event_type, []).append(handler)
        self._core_bus.subscribe(full_event_type, handler)

    def unsubscribe(self, event_type: str, handler: Handler) -> None:
        """Unsubscribe a handler from a namespaced event type.

        Args:
            event_type: Bare event type.
            handler: The previously registered handler.
        """
        ns_type = self._ns(event_type)
        self._core_bus.unsubscribe(ns_type, handler)
        handlers = self._handlers.get(ns_type, [])
        if handler in handlers:
            handlers.remove(handler)

    # ── Clean-up ────────────────────────────────────────────────────

    def unsubscribe_all(self) -> None:
        """Unsubscribe all handlers registered through this wrapper.

        Idempotent — safe to call multiple times.  Intended for use
        in a plugin's ``on_unload`` hook.
        """
        for full_type, handlers in list(self._handlers.items()):
            for handler in handlers:
                try:
                    self._core_bus.unsubscribe(full_type, handler)
                except ValueError:
                    logger.debug("Non-critical error in event_bus_plugin", exc_info=True)
        self._handlers.clear()
        logger.debug("Unsubscribed all handlers for plugin '%s'.", self._plugin_name)

    # ── Lifecycle auto-publish ──────────────────────────────────────

    def publish_loaded(self) -> None:
        """Publish a ``plugin.loaded`` event for this plugin.

        Called automatically by the plugin manager after successful
        activation.
        """
        self.publish(
            "lifecycle.loaded",
            {"plugin": self._plugin_name, "event": "loaded"},
        )

    def publish_unloaded(self) -> None:
        """Publish a ``plugin.unloaded`` event for this plugin.

        Called automatically by the plugin manager after deactivation.
        """
        self.publish(
            "lifecycle.unloaded",
            {"plugin": self._plugin_name, "event": "unloaded"},
        )
