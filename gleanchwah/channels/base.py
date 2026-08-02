"""多渠道适配层基础抽象。

定义所有渠道适配器共享的抽象基类、消息数据类、注册表与异常。
参考 nanobot 的渠道架构思想（统一 connect/send/on_message 生命周期、
以注册表管理多渠道），但不复制其代码，仅吸收其分层设计。

设计约束：
- 仅使用标准库（urllib），不新增任何硬依赖。
- 入站消息通过回调注册（on_message），入站/出站解耦，便于事件桥接。
"""

from __future__ import annotations

import json
import logging
import time
import urllib.request
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

# ── 消息类型常量 ──────────────────────────────────────────────────────────
MSG_TEXT: str = "text"
MSG_MARKDOWN: str = "markdown"
MSG_IMAGE: str = "image"
MSG_EVENT: str = "event"


class ChannelNotConfigured(Exception):
    """渠道所需凭据缺失或无效时抛出。

    调用方应据此判断是否需要引导用户配置环境变量或构造参数。
    """

    def __init__(self, channel: str, detail: str = "") -> None:
        self.channel = channel
        self.detail = detail
        msg = f"Channel '{channel}' is not configured"
        if detail:
            msg += f": {detail}"
        super().__init__(msg)


@dataclass
class InboundMessage:
    """从渠道收到、进入拾遗的消息。"""

    channel: str
    """渠道标识（与 ChannelAdapter.name 对应）。"""

    user_id: str
    """发送方用户标识。"""

    content: str
    """消息正文。"""

    msg_type: str = MSG_TEXT
    """消息类型，见 MSG_* 常量。"""

    raw: dict[str, Any] | None = None
    """渠道原始负载，便于透传扩展字段。"""

    timestamp: float = field(default_factory=time.time)
    """接收时间戳（秒）。"""


@dataclass
class OutboundMessage:
    """从拾遗发出、送往渠道的消息。"""

    channel: str
    user_id: str
    content: str
    msg_type: str = MSG_TEXT
    raw: dict[str, Any] | None = None


class ChannelAdapter(ABC):
    """渠道适配器抽象基类。

    子类实现 connect/disconnect/send/health 四个生命周期与状态方法，
    通过 on_message 注册入站回调。connect 之前调用 send 视为未就绪。
    """

    name: str = ""
    """渠道唯一名（注册表键）。子类必须覆盖。"""

    channel_type: str = ""
    """渠道大类（如 wecom/feishu），用于区分协议族。"""

    def __init__(self) -> None:
        self._handlers: list[Callable[[InboundMessage], Any]] = []
        self._connected: bool = False

    # ── 生命周期（抽象） ──────────────────────────────────────────────────

    @abstractmethod
    def connect(self) -> None:
        """建立渠道连接（校验凭据、建立长轮询/监听）。

        Raises:
            ChannelNotConfigured: 凭据缺失时。
        """

    @abstractmethod
    def disconnect(self) -> None:
        """关闭渠道连接并释放资源。"""

    @abstractmethod
    def send(self, message: OutboundMessage) -> None:
        """发送一条出站消息到渠道。

        Raises:
            ChannelNotConfigured: 渠道未配置时。
        """

    @abstractmethod
    def health(self) -> dict[str, Any]:
        """返回渠道健康状态字典（connected/configured/mode 等）。"""

    # ── 入站回调注册 ──────────────────────────────────────────────────────

    def on_message(self, handler: Callable[[InboundMessage], Any]) -> None:
        """注册入站消息回调，可多次调用注册多个处理器。"""
        self._handlers.append(handler)

    def _dispatch(self, message: InboundMessage) -> None:
        """将入站消息分发给所有已注册回调（错误隔离）。"""
        for h in self._handlers:
            try:
                h(message)
            except Exception as _exc:
                logger.exception("Channel %s handler failed", self.name)

    @property
    def connected(self) -> bool:
        return self._connected


class ChannelRegistry:
    """渠道适配器注册表。

    以 name 为键保存适配器实例，支持注册、查询与枚举。
    作为进程内多渠道的中枢，供事件桥与插件统一访问。
    """

    def __init__(self) -> None:
        self._registry: dict[str, ChannelAdapter] = {}

    def register(self, adapter: ChannelAdapter) -> None:
        """注册一个适配器；name 为空则拒绝。"""
        if not adapter.name:
            raise ValueError("ChannelAdapter.name must be set before register()")
        self._registry[adapter.name] = adapter
        logger.info("Channel registered: %s", adapter.name)

    def get(self, name: str) -> ChannelAdapter | None:
        """按 name 取适配器，不存在返回 None。"""
        return self._registry.get(name)

    def list(self) -> list[str]:
        """返回所有已注册渠道名。"""
        return list(self._registry.keys())

    def __contains__(self, name: str) -> bool:
        return name in self._registry


def http_json(
    url: str,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """标准库发起 JSON HTTP 请求并返回解析后的字典。

    仅依赖 urllib，便于在测试中通过 mock urllib.request.urlopen 隔离。

    Args:
        url: 目标地址。
        method: HTTP 方法。
        body: 请求体字典（自动 JSON 序列化）。
        headers: 额外请求头。
        timeout: 超时秒数。

    Returns:
        解析后的 JSON 字典。
    """
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if headers:
        for key, value in headers.items():
            req.add_header(key, value)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw)
