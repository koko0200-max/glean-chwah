"""MultiChannelGateway — B10 多频道消息网关。

借鉴 Coze / Dify 的多渠道部署模式：
统一接口分发到 Web/API/IM/语音/邮件等多渠道。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class ChannelType(Enum):
    WEB = "web"
    API = "api"
    WECHAT = "wechat"
    DINGTALK = "dingtalk"
    FEISHU = "feishu"
    EMAIL = "email"
    SMS = "sms"
    VOICE = "voice"


@dataclass
class ChannelConfig:
    """渠道配置。"""

    type: ChannelType
    name: str
    enabled: bool = True
    config: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChannelMessage:
    """跨渠道消息。"""

    channel: ChannelType
    content: str
    target: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class MultiChannelGateway:
    """多频道网关：统一管理 + 路由 + 分发。

    Usage::

        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web-ui"))
        gw.send(ChannelMessage(channel=ChannelType.WEB, content="Hello"))
    """

    def __init__(self) -> None:
        self._channels: dict[ChannelType, ChannelConfig] = {}
        self._handlers: dict[ChannelType, Any] = {}
        self._sent_count: int = 0
        self._failed_count: int = 0

    def register_channel(
        self,
        config: ChannelConfig,
        handler: Any = None,
    ) -> None:
        self._channels[config.type] = config
        if handler:
            self._handlers[config.type] = handler

    def unregister_channel(self, channel_type: ChannelType) -> None:
        self._channels.pop(channel_type, None)
        self._handlers.pop(channel_type, None)

    def enable_channel(self, channel_type: ChannelType) -> bool:
        ch = self._channels.get(channel_type)
        if ch:
            ch.enabled = True
            return True
        return False

    def disable_channel(self, channel_type: ChannelType) -> bool:
        ch = self._channels.get(channel_type)
        if ch:
            ch.enabled = False
            return True
        return False

    def is_registered(self, channel_type: ChannelType) -> bool:
        return channel_type in self._channels

    def is_enabled(self, channel_type: ChannelType) -> bool:
        ch = self._channels.get(channel_type)
        return ch is not None and ch.enabled

    def send(self, message: ChannelMessage) -> dict[str, Any]:
        """发送消息到指定渠道。"""
        channel = self._channels.get(message.channel)
        if not channel:
            self._failed_count += 1
            return {"status": "error", "reason": f"Channel {message.channel} not registered"}
        if not channel.enabled:
            self._failed_count += 1
            return {"status": "error", "reason": f"Channel {message.channel} disabled"}
        handler = self._handlers.get(message.channel)
        if handler:
            try:
                result = handler(message)
                self._sent_count += 1
                return {"status": "sent", "result": result}
            except Exception as e:
                self._failed_count += 1
                logger.warning("Send failed on %s: %s", message.channel, e)
                return {"status": "error", "reason": str(e)}
        self._sent_count += 1
        return {"status": "sent", "channel": message.channel.value}

    def broadcast(
        self,
        content: str,
        target: str = "",
        exclude: list[ChannelType] | None = None,
    ) -> list[dict[str, Any]]:
        """广播到所有已启用的渠道。"""
        exclude_set = set(exclude) if exclude else set()
        results: list[dict[str, Any]] = []
        for ch_type, ch_config in self._channels.items():
            if not ch_config.enabled or ch_type in exclude_set:
                continue
            msg = ChannelMessage(channel=ch_type, content=content, target=target)
            results.append(self.send(msg))
        return results

    def list_channels(self) -> list[ChannelConfig]:
        return list(self._channels.values())

    def list_enabled_channels(self) -> list[ChannelConfig]:
        return [ch for ch in self._channels.values() if ch.enabled]

    @property
    def channel_count(self) -> int:
        return len(self._channels)

    @property
    def sent_count(self) -> int:
        return self._sent_count

    @property
    def failed_count(self) -> int:
        return self._failed_count


__all__ = [
    "ChannelType",
    "ChannelConfig",
    "ChannelMessage",
    "MultiChannelGateway",
]
