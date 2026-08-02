"""事件桥：在渠道消息与拾遗 EventBus 之间转发。

将 InboundMessage 转投为 channel.inbound 事件，将 OutboundMessage 经对应渠道
发送并（可选）广播为 channel.outbound 事件。event_bus 为可选依赖，缺失时仅
记录告警，不阻断渠道本身的工作。
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from gleanchwah.channels.base import (
    ChannelRegistry,
    InboundMessage,
    OutboundMessage,
)
from gleanchwah.types import Event

if TYPE_CHECKING:
    from gleanchwah.core.event_bus import EventBus

logger = logging.getLogger(__name__)

EVENT_CHANNEL_INBOUND: str = "channel.inbound"
EVENT_CHANNEL_OUTBOUND: str = "channel.outbound"


class ChannelBridge:
    """将 ChannelRegistry 中的渠道与 EventBus 连接。"""

    def __init__(self, registry: ChannelRegistry, bus: EventBus | None = None) -> None:
        """构造事件桥。

        Args:
            registry: 已注册渠道的注册表。
            bus: 拾遗事件总线（可稍后 bind_bus 注入）。
        """
        self._registry = registry
        self._bus = bus

    def bind_bus(self, bus: EventBus) -> None:
        """注入事件总线（延迟绑定场景）。"""
        self._bus = bus

    # ── 入站桥接 ──────────────────────────────────────────────────────────

    def wire_inbound(self, channel_name: str) -> None:
        """把一个渠道的入站消息桥接进 event_bus。

        Raises:
            KeyError: 渠道未注册时。
        """
        adapter = self._registry.get(channel_name)
        if adapter is None:
            raise KeyError(f"Unknown channel: {channel_name}")
        adapter.on_message(self._on_inbound)
        logger.info("ChannelBridge: wired inbound for %s", channel_name)

    def _on_inbound(self, msg: InboundMessage) -> None:
        if self._bus is None:
            logger.warning(
                "ChannelBridge: no event_bus bound, dropping inbound from %s",
                msg.channel,
            )
            return
        self._bus.publish(
            Event(
                type=EVENT_CHANNEL_INBOUND,
                data={
                    "channel": msg.channel,
                    "user_id": msg.user_id,
                    "content": msg.content,
                    "msg_type": msg.msg_type,
                    "raw": msg.raw,
                },
                source=msg.channel,
            )
        )

    # ── 出站桥接 ──────────────────────────────────────────────────────────

    def publish_outbound(self, message: OutboundMessage) -> None:
        """把出站消息投送到对应渠道，并在 event_bus 上广播。"""
        adapter = self._registry.get(message.channel)
        if adapter is None:
            logger.warning("ChannelBridge: unknown outbound channel %s", message.channel)
            return
        adapter.send(message)
        if self._bus is not None:
            self._bus.publish(
                Event(
                    type=EVENT_CHANNEL_OUTBOUND,
                    data={
                        "channel": message.channel,
                        "user_id": message.user_id,
                        "content": message.content,
                    },
                    source=message.channel,
                )
            )

    def handle_event(self, event: Event) -> None:
        """订阅 event_bus 的通用回调：把含 channel 字段的出站事件转投渠道。

        可直接 bus.subscribe(EVENT_CHANNEL_OUTBOUND, bridge.handle_event)。
        """
        data: dict[str, Any] = event.data or {}
        channel = data.get("channel")
        user_id = data.get("user_id")
        content = data.get("content")
        if channel and user_id and content is not None:
            self.publish_outbound(
                OutboundMessage(channel=channel, user_id=user_id, content=content)
            )
