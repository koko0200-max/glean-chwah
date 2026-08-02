"""企业微信渠道适配器。

支持两种发送模式：
1. 群机器人 webhook：仅需 webhook key，标准 POST，无需 access_token。
2. 应用消息 API：需 corpid/secret/agentid，自动获取 access_token 并缓存、
   过期刷新（默认 7200 秒，提前 60 秒视为过期以留缓冲）。

凭据来源优先级：构造参数 > 环境变量
（GLEANCHWAH_WECOM_CORPID / GLEANCHWAH_WECOM_SECRET / GLEANCHWAH_WECOM_AGENTID）。
无任一可用模式凭据时，connect/send 抛出 ChannelNotConfigured。

仅使用 urllib 标准库，不新增依赖。
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any

from gleanchwah.channels.base import (
    MSG_MARKDOWN,
    ChannelAdapter,
    ChannelNotConfigured,
    OutboundMessage,
    http_json,
)

logger = logging.getLogger(__name__)

_WECOM_API = "https://qyapi.weixin.qq.com/cgi-bin"
_WEBHOOK_URL = f"{_WECOM_API}/webhook/send"
_TOKEN_URL = f"{_WECOM_API}/gettoken"
_APP_MSG_URL = f"{_WECOM_API}/message/send"


class WeComAdapter(ChannelAdapter):
    """企业微信适配器。"""

    name = "wecom"
    channel_type = "wecom"

    def __init__(
        self,
        webhook_key: str | None = None,
        corpid: str | None = None,
        secret: str | None = None,
        agentid: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        """构造企业微信适配器。

        Args:
            webhook_key: 群机器人 webhook key（优先用于发送）。
            corpid: 企业 ID，缺省读 GLEANCHWAH_WECOM_CORPID。
            secret: 应用 Secret，缺省读 GLEANCHWAH_WECOM_SECRET。
            agentid: 应用 AgentId，缺省读 GLEANCHWAH_WECOM_AGENTID。
            timeout: HTTP 超时秒数。
        """
        super().__init__()
        self._webhook_key = webhook_key
        self._corpid = corpid or os.environ.get("GLEANCHWAH_WECOM_CORPID")
        self._secret = secret or os.environ.get("GLEANCHWAH_WECOM_SECRET")
        self._agentid = agentid or os.environ.get("GLEANCHWAH_WECOM_AGENTID")
        self._timeout = timeout
        self._token: str | None = None
        self._token_expire_at: float = 0.0

    # ── 配置校验 ──────────────────────────────────────────────────────────

    def _configured_mode(self) -> str:
        if self._webhook_key:
            return "webhook"
        if self._corpid and self._secret and self._agentid:
            return "app"
        return "none"

    def _require_config(self) -> None:
        if self._configured_mode() == "none":
            raise ChannelNotConfigured(
                self.name,
                "provide webhook_key or GLEANCHWAH_WECOM_CORPID/SECRET/AGENTID",
            )

    # ── 生命周期 ──────────────────────────────────────────────────────────

    def connect(self) -> None:
        self._require_config()
        # webhook 为无状态 POST，无需真实握手；app 模式可选择预取 token。
        self._connected = True
        logger.info("WeComAdapter connected (mode=%s)", self._configured_mode())

    def disconnect(self) -> None:
        self._connected = False
        self._token = None
        self._token_expire_at = 0.0

    # ── access_token（应用模式） ──────────────────────────────────────────

    def _ensure_token(self, force: bool = False) -> str:
        """获取并缓存 access_token；临近过期自动刷新。"""
        now = time.time()
        if not force and self._token and now < self._token_expire_at - 60:
            return self._token
        if not (self._corpid and self._secret):
            raise ChannelNotConfigured(self.name, "CORPID and SECRET required for app message API")
        data = http_json(
            f"{_TOKEN_URL}?corpid={self._corpid}&corpsecret={self._secret}",
            method="GET",
            timeout=self._timeout,
        )
        if data.get("errcode", 0) != 0:
            raise ChannelNotConfigured(self.name, f"gettoken failed: {data.get('errmsg')}")
        self._token = data["access_token"]
        self._token_expire_at = now + float(data.get("expires_in", 7200))
        return self._token

    # ── 请求体构造 ────────────────────────────────────────────────────────

    def _build_webhook_body(self, message: OutboundMessage) -> dict[str, Any]:
        if message.msg_type == MSG_MARKDOWN:
            return {"msgtype": "markdown", "markdown": {"content": message.content}}
        return {"msgtype": "text", "text": {"content": message.content}}

    def _build_app_body(self, message: OutboundMessage) -> dict[str, Any]:
        return {
            "touser": message.user_id,
            "msgtype": "text",
            "agentid": int(self._agentid),
            "text": {"content": message.content},
        }

    # ── 发送 ──────────────────────────────────────────────────────────────

    def send(self, message: OutboundMessage) -> None:
        self._require_config()
        mode = self._configured_mode()
        if mode == "webhook":
            self._send_via_webhook(message)
        else:
            self._send_via_app(message)

    def _send_via_webhook(self, message: OutboundMessage) -> dict[str, Any]:
        url = f"{_WEBHOOK_URL}?key={self._webhook_key}"
        return http_json(
            url,
            method="POST",
            body=self._build_webhook_body(message),
            timeout=self._timeout,
        )

    def _send_via_app(self, message: OutboundMessage) -> dict[str, Any]:
        token = self._ensure_token()
        url = f"{_APP_MSG_URL}?access_token={token}"
        data = http_json(
            url,
            method="POST",
            body=self._build_app_body(message),
            timeout=self._timeout,
        )
        # token 失效（40014/42001）时刷新一次并复重。
        if data.get("errcode") in (40014, 42001):
            token = self._ensure_token(force=True)
            url = f"{_APP_MSG_URL}?access_token={token}"
            data = http_json(
                url,
                method="POST",
                body=self._build_app_body(message),
                timeout=self._timeout,
            )
        if data.get("errcode", 0) != 0:
            raise ChannelNotConfigured(self.name, f"message/send failed: {data.get('errmsg')}")
        return data

    # ── 健康 ──────────────────────────────────────────────────────────────

    def health(self) -> dict[str, Any]:
        return {
            "channel": self.name,
            "connected": self._connected,
            "mode": self._configured_mode(),
            "configured": self._configured_mode() != "none",
            "token_cached": self._token is not None,
        }
