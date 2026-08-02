"""Event bus — publish/subscribe with interceptors and error isolation.

Central nervous system for the GleanChwah framework.  Components
communicate through typed ``Event`` objects without direct coupling.
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from collections.abc import Callable

from gleanchwah.types import Event

logger = logging.getLogger(__name__)

Handler = Callable[[Event], None]
Interceptor = Callable[[Event], Event]


class EventBus:
    """Thread-safe publish/subscribe event bus with before/after hooks.

    Typical usage::

        bus = EventBus()
        bus.subscribe(Event.INTERACTION_END, my_handler)
        bus.publish(Event(type=Event.INTERACTION_END, data={"query": "..."}))
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._handlers: dict[str, list[Handler]] = defaultdict(list)
        self._before_interceptors: list[Interceptor] = []
        self._after_interceptors: list[Interceptor] = []

    # ── Subscription management ───────────────────────────────────────────

    def subscribe(self, event_type: str, handler: Handler) -> None:
        """Register a handler for a specific event type.

        Args:
            event_type: The event type string (e.g. ``Event.INTERACTION_END``).
            handler: A callable that accepts an ``Event`` instance.
        """
        with self._lock:
            self._handlers[event_type].append(handler)
        logger.debug(
            "Handler %s subscribed to %s", getattr(handler, "__name__", "handler"), event_type
        )

    def unsubscribe(self, event_type: str, handler: Handler) -> None:
        """Remove a previously registered handler.

        Args:
            event_type: The event type string.
            handler: The handler to remove.

        Raises:
            ValueError: If the handler is not registered for this type.
        """
        with self._lock:
            try:
                self._handlers[event_type].remove(handler)
            except ValueError:
                raise ValueError(
                    f"Handler {getattr(handler, '__name__', 'handler')!r} not found for {event_type!r}",
                ) from None
        logger.debug(
            "Handler %s unsubscribed from %s", getattr(handler, "__name__", "handler"), event_type
        )

    # ── Publishing ────────────────────────────────────────────────────────

    def publish(self, event: Event) -> None:
        """Publish an event to all subscribed handlers.

        *Error isolation* — each handler runs in a try/except so a single
        failing handler never blocks others.

        *Before/after interceptors* — registered interceptors can mutate
        the event before and after handler dispatch.

        Args:
            event: The ``Event`` instance to publish.
        """
        # ── Before interceptors ────────────────────────────────────────────
        maybe_event = self._run_interceptors(self._before_interceptors, event)
        if maybe_event is None:
            # Interceptor returned None → signal that the event should be dropped
            return
        event = maybe_event

        # ── Dispatch ───────────────────────────────────────────────────────
        with self._lock:
            handlers = list(self._handlers.get(event.type, []))
            # Also dispatch to wildcard "*" handlers
            handlers.extend(self._handlers.get("*", []))

        for handler in handlers:
            try:
                handler(event)
            except Exception as _exc:
                logger.exception(
                    "Handler %s failed for event %s",
                    getattr(handler, "__name__", "handler"),
                    event.type,
                )

        # ── After interceptors ─────────────────────────────────────────────
        self._run_interceptors(self._after_interceptors, event)

    # ── Interceptors ──────────────────────────────────────────────────────

    def add_before_interceptor(self, interceptor: Interceptor) -> None:
        """Register a pre-dispatch interceptor.

        The interceptor receives the event and may return a modified copy.
        """
        with self._lock:
            self._before_interceptors.append(interceptor)
        logger.debug(
            "Before-interceptor %s registered", getattr(interceptor, "__name__", "interceptor")
        )

    def remove_before_interceptor(self, interceptor: Interceptor) -> None:
        """Remove a pre-dispatch interceptor.

        Raises:
            ValueError: If the interceptor is not registered.
        """
        with self._lock:
            try:
                self._before_interceptors.remove(interceptor)
            except ValueError:
                raise ValueError(
                    f"Interceptor {getattr(interceptor, '__name__', 'interceptor')!r} not found",
                ) from None

    def add_after_interceptor(self, interceptor: Interceptor) -> None:
        """Register a post-dispatch interceptor."""
        with self._lock:
            self._after_interceptors.append(interceptor)
        logger.debug(
            "After-interceptor %s registered", getattr(interceptor, "__name__", "interceptor")
        )

    def remove_after_interceptor(self, interceptor: Interceptor) -> None:
        """Remove a post-dispatch interceptor."""
        with self._lock:
            try:
                self._after_interceptors.remove(interceptor)
            except ValueError:
                raise ValueError(
                    f"Interceptor {getattr(interceptor, '__name__', 'interceptor')!r} not found",
                ) from None

    # ── Internal ──────────────────────────────────────────────────────────

    @staticmethod
    def _run_interceptors(
        interceptors: list[Interceptor],
        event: Event,
    ) -> Event | None:
        """Run interceptors sequentially. If any returns None, return None
        to signal the event should be dropped."""
        for interceptor in interceptors:
            try:
                result = interceptor(event)
                if result is None:
                    return None  # interceptor signals: drop the event
                event = result
            except Exception as _exc:
                logger.exception(
                    "Interceptor %s failed", getattr(interceptor, "__name__", "interceptor")
                )
        return event
