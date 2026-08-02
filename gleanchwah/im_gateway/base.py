"""IM Gateway base classes — platform-agnostic message routing.

Each platform adapter must implement IMAdapter, and the MessageRouter
dispatches incoming messages to the GleanChwah agent pipeline.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)


# ── Errors ────────────────────────────────────────────────────────────


class GatewayError(Exception):
    """Base error for any IM gateway failure."""


class PlatformNotConfigured(GatewayError):
    """Raised when a platform adapter is used before being configured."""


class MessageDeliveryError(GatewayError):
    """Failed to deliver an outgoing message."""


# ── Data models ────────────────────────────────────────────────────────


class MessageType(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    FILE = "file"
    MARKDOWN = "markdown"
    RICH_TEXT = "rich_text"


@dataclass
class PlatformConfig:
    """Credentials and settings for one IM platform."""

    platform: str  # e.g. "wechat_work", "dingtalk", "feishu"
    webhook_url: str = ""
    corp_id: str = ""
    corp_secret: str = ""
    agent_id: str = ""
    app_id: str = ""
    app_secret: str = ""
    token: str = ""
    encoding_aes_key: str = ""
    extras: dict[str, str] = field(default_factory=dict)


@dataclass
class IncomingMessage:
    """Normalised representation of an incoming IM message."""

    platform: str
    sender_id: str
    sender_name: str = ""
    chat_id: str = ""  # group / channel / single-chat id
    chat_type: str = "single"  # single | group | channel
    content: str = ""
    msg_type: MessageType = MessageType.TEXT
    raw_payload: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class OutgoingMessage:
    """Normalised representation of an outgoing reply."""

    content: str
    msg_type: MessageType = MessageType.TEXT
    target_chat_id: str = ""
    reply_to_msg_id: str = ""
    mentions: list[str] = field(default_factory=list)


# ── Adapter interface ──────────────────────────────────────────────────


class IMAdapter(ABC):
    """Abstract base for any IM platform integration.

    Sub-classes must implement:
      - `send()` — deliver one message to the platform
      - `poll()` / `setup_webhook()` — receive messages (at least one)
    """

    platform: str  # set by sub-class

    def __init__(self, config: PlatformConfig) -> None:
        self.config = config
        self._callbacks: list[Callable[[IncomingMessage], None]] = []

    # ── Outgoing ───────────────────────────────────────────────────

    @abstractmethod
    def send(self, msg: OutgoingMessage) -> bool:
        """Deliver *msg* to the platform. Return True on success."""

    # ── Incoming ───────────────────────────────────────────────────

    def on_message(self, callback: Callable[[IncomingMessage], None]) -> None:
        """Register a handler for every incoming message."""
        self._callbacks.append(callback)

    def _fire(self, msg: IncomingMessage) -> None:
        for cb in self._callbacks:
            try:
                cb(msg)
            except Exception as _exc:
                logger.exception("Callback for %s message failed", self.platform)

    @abstractmethod
    def start(self) -> None:
        """Begin listening for incoming messages (webhook / polling / etc.)."""

    @abstractmethod
    def stop(self) -> None:
        """Graceful shutdown."""


# ── Router ─────────────────────────────────────────────────────────────


class MessageRouter:
    """Multiplexes messages between adapters and the agent pipeline.

    Usage::

        router = MessageRouter()
        router.register(wechat_adapter)
        router.register(dingtalk_adapter)
        router.set_handler(lambda msg: agent_pipeline.process(msg))
        router.start_all()
    """

    def __init__(self) -> None:
        self._adapters: dict[str, IMAdapter] = {}
        self._handler: Callable[[IncomingMessage], OutgoingMessage | None] | None = None

    def register(self, adapter: IMAdapter) -> None:
        self._adapters[adapter.platform] = adapter
        adapter.on_message(self._on_incoming)

    def set_handler(self, handler: Callable[[IncomingMessage], OutgoingMessage | None]) -> None:
        self._handler = handler

    def _on_incoming(self, msg: IncomingMessage) -> None:
        if self._handler is None:
            logger.warning("No handler set — dropping message from %s", msg.platform)
            return
        try:
            reply = self._handler(msg)
            if reply is not None and msg.platform in self._adapters:
                reply.target_chat_id = reply.target_chat_id or msg.chat_id
                self._adapters[msg.platform].send(reply)
        except Exception as _exc:
            logger.exception("Handler failed for %s message", msg.platform)

    def start_all(self) -> None:
        for adapter in self._adapters.values():
            adapter.start()

    def stop_all(self) -> None:
        for adapter in self._adapters.values():
            adapter.stop()

    @property
    def platforms(self) -> list[str]:
        return sorted(self._adapters.keys())
