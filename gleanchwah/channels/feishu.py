"""飞书（Lark）渠道适配器。

采用自建应用模式：以 app_id/app_secret 获取 tenant_access_token（缓存并过期
刷新），再通过 im/v1/messages 发送消息。仅使用 urllib 标准库，无新增依赖。

凭据来源优先级：构造参数 > 环境变量
（GLEANCHWAH_FEISHU_APP_ID / GLEANCHWAH_FEISHU_APP_SECRET）。
未配置时 connect/send 抛出 ChannelNotConfigured。
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

from gleanchwah.channels.base import (
    MSG_MARKDOWN,
    MSG_TEXT,
    ChannelAdapter,
    ChannelNotConfigured,
    OutboundMessage,
    http_json,
)

logger = logging.getLogger(__name__)

_FEISHU_API = "https://open.feishu.cn/open-apis"
_TOKEN_URL = f"{_FEISHU_API}/auth/v3/tenant_access_token/internal"
_MSG_URL = f"{_FEISHU_API}/im/v1/messages"


class FeishuAdapter(ChannelAdapter):
    """飞书自建应用适配器。"""

    name = "feishu"
    channel_type = "feishu"

    def __init__(
        self,
        app_id: str | None = None,
        app_secret: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        """构造飞书适配器。

        Args:
            app_id: 应用 App ID，缺省读 GLEANCHWAH_FEISHU_APP_ID。
            app_secret: 应用 App Secret，缺省读 GLEANCHWAH_FEISHU_APP_SECRET。
            timeout: HTTP 超时秒数。
        """
        super().__init__()
        self._app_id = app_id or os.environ.get("GLEANCHWAH_FEISHU_APP_ID")
        self._app_secret = app_secret or os.environ.get("GLEANCHWAH_FEISHU_APP_SECRET")
        self._timeout = timeout
        self._token: str | None = None
        self._token_expire_at: float = 0.0

    def _configured(self) -> bool:
        return bool(self._app_id and self._app_secret)

    def _require_config(self) -> None:
        if not self._configured():
            raise ChannelNotConfigured(
                self.name,
                "provide app_id/app_secret or "
                "GLEANCHWAH_FEISHU_APP_ID/GLEANCHWAH_FEISHU_APP_SECRET",
            )

    # ── 生命周期 ──────────────────────────────────────────────────────────

    def connect(self) -> None:
        self._require_config()
        self._connected = True
        logger.info("FeishuAdapter connected")

    def disconnect(self) -> None:
        self._connected = False
        self._token = None
        self._token_expire_at = 0.0

    # ── tenant_access_token ───────────────────────────────────────────────

    def _ensure_token(self, force: bool = False) -> str:
        now = time.time()
        if not force and self._token and now < self._token_expire_at - 60:
            return self._token
        self._require_config()
        data = http_json(
            _TOKEN_URL,
            method="POST",
            body={"app_id": self._app_id, "app_secret": self._app_secret},
            timeout=self._timeout,
        )
        if data.get("code", 0) != 0:
            raise ChannelNotConfigured(self.name, f"tenant_access_token failed: {data.get('msg')}")
        self._token = data["tenant_access_token"]
        # 飞书 expire 单位秒；提前 60 秒缓冲。
        self._token_expire_at = now + float(data.get("expire", 7200))
        return self._token

    # ── 消息体构造 ────────────────────────────────────────────────────────

    def _build_content(self, message: OutboundMessage) -> str:
        """飞书 content 必须是 JSON 字符串。"""
        if message.msg_type == MSG_MARKDOWN:
            return json.dumps({"zh_cn": {"content": [[{"tag": "text", "text": message.content}]]}})
        return json.dumps({"text": message.content})

    def _build_body(self, message: OutboundMessage) -> dict[str, Any]:
        return {
            "receive_id": message.user_id,
            "msg_type": "text" if message.msg_type == MSG_TEXT else "interactive",
            "content": self._build_content(message),
        }

    # ── 发送 ──────────────────────────────────────────────────────────────

    def send(self, message: OutboundMessage) -> None:
        self._require_config()
        token = self._ensure_token()
        headers = {"Authorization": f"Bearer {token}"}
        url = f"{_MSG_URL}?receive_id_type=user_id"
        data = http_json(
            url,
            method="POST",
            body=self._build_body(message),
            headers=headers,
            timeout=self._timeout,
        )
        if data.get("code", 0) != 0:
            # token 失效（99991663/10003）刷新一次重试。
            if data.get("code") in (99991663, 10003):
                token = self._ensure_token(force=True)
                headers = {"Authorization": f"Bearer {token}"}
                data = http_json(
                    url,
                    method="POST",
                    body=self._build_body(message),
                    headers=headers,
                    timeout=self._timeout,
                )
            if data.get("code", 0) != 0:
                raise ChannelNotConfigured(self.name, f"im/v1/messages failed: {data.get('msg')}")

    # ── 健康 ──────────────────────────────────────────────────────────────

    def health(self) -> dict[str, Any]:
        return {
            "channel": self.name,
            "connected": self._connected,
            "configured": self._configured(),
            "token_cached": self._token is not None,
        }
