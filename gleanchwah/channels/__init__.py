"""多渠道适配层包入口。

导出抽象基类、消息数据类、注册表、异常，以及企业微信/飞书适配器与事件桥。
"""

from __future__ import annotations

from gleanchwah.channels.base import (
    MSG_EVENT,
    MSG_IMAGE,
    MSG_MARKDOWN,
    MSG_TEXT,
    ChannelAdapter,
    ChannelNotConfigured,
    ChannelRegistry,
    InboundMessage,
    OutboundMessage,
    http_json,
)
from gleanchwah.channels.bridge import ChannelBridge
from gleanchwah.channels.feishu import FeishuAdapter
from gleanchwah.channels.wecom import WeComAdapter

__all__ = [
    "ChannelAdapter",
    "ChannelNotConfigured",
    "ChannelRegistry",
    "InboundMessage",
    "OutboundMessage",
    "MSG_TEXT",
    "MSG_MARKDOWN",
    "MSG_IMAGE",
    "MSG_EVENT",
    "http_json",
    "WeComAdapter",
    "FeishuAdapter",
    "ChannelBridge",
]
