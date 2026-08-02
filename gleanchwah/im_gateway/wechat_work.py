"""WeChat Work (企业微信) adapter — webhook callback + message push.

Protocol docs: https://developer.work.weixin.qq.com/document/path/90236
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET  # noqa: N817
from typing import Any

from .base import (
    GatewayError,
    IMAdapter,
    IncomingMessage,
    MessageType,
    OutgoingMessage,
    PlatformConfig,
)

logger = logging.getLogger(__name__)


class WeChatWorkAdapter(IMAdapter):
    """企业微信回调 + 主动推送适配器。

    Supports:
      - URL verification (GET with msg_signature/timestamp/nonce/echostr)
      - Incoming message callback (POST XML)
      - Outgoing message push (webhook or app-message API)
    """

    platform = "wechat_work"

    def __init__(self, config: PlatformConfig) -> None:
        super().__init__(config)
        self._webhook_key: str = ""
        if config.webhook_url:
            # Extract key from webhook URL: ...?key=<hex>
            import re

            m = re.search(r"[?&]key=([a-f0-9-]+)", config.webhook_url)
            if m:
                self._webhook_key = m.group(1)

    # ── Incoming (webhook callback) ─────────────────────────────────

    def verify_url(
        self,
        msg_signature: str,
        timestamp: str,
        nonce: str,
        echostr: str,
    ) -> str:
        """Verify webhook URL ownership (step 1 of callback setup).

        Returns the decrypted *echostr* that must be echoed back to WeChat.
        """
        # Placeholder — full WXBizMsgCrypt integration requires pycryptodome
        # which is a heavy dependency.  The skeleton accepts the signature
        # and returns echostr as-is for local dev (real verification needs
        # corp_secret + encoding_aes_key).
        logger.info(
            "verify_url  msg_signature=%s  timestamp=%s  nonce=%s",
            msg_signature[:16],
            timestamp,
            nonce[:8],
        )
        if not self.config.token or not self.config.encoding_aes_key:
            raise GatewayError(
                "WeChatWorkAdapter.verify_url requires token + encoding_aes_key in PlatformConfig"
            )
        return echostr  # TODO: WXBizMsgCrypt.VerifyURL(msg_signature, timestamp, nonce, echostr)

    def handle_callback(self, xml_body: str) -> str | None:
        """Parse incoming XML callback and route to GleanChwah.

        Returns an optional reply XML string (for passive reply mode).
        """
        try:
            # defusedxml hardens against XXE / billion-laughs in webhook XML
            from defusedxml.ElementTree import fromstring as _defused_fromstring

            root = _defused_fromstring(xml_body)
        except ET.ParseError as exc:
            logger.warning("Invalid XML callback: %s", exc)
            return None

        root.findtext("MsgType", "text")
        sender = root.findtext("FromUserName", "unknown")
        chat_id = root.findtext("FromUserName", "")
        content = root.findtext("Content", "")
        event = root.findtext("Event", "")

        incoming = IncomingMessage(
            platform=self.platform,
            sender_id=sender,
            chat_id=chat_id,
            content=content or event,
            msg_type=MessageType.TEXT,
            raw_payload={child.tag: child.text for child in root},
        )
        self._fire(incoming)
        return None  # use active-push reply instead of passive XML reply

    # ── Outgoing (active push via webhook) ──────────────────────────

    def send(self, msg: OutgoingMessage) -> bool:
        if not self._webhook_key:
            raise GatewayError("WeChatWorkAdapter.send: no webhook_key configured")
        import json
        import urllib.request

        payload: dict[str, Any] = {
            "msgtype": "text",
            "text": {"content": msg.content},
        }
        if msg.mentions:
            payload["text"]["mentioned_list"] = msg.mentions

        url = f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={self._webhook_key}"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            resp = urllib.request.urlopen(req, timeout=10)  # noqa: S310
            result = json.loads(resp.read())
            ok = result.get("errcode") == 0
            if not ok:
                logger.error("WeChat webhook failed: %s", result)
            return ok
        except Exception as exc:
            raise GatewayError(f"WeChatWorkAdapter.send: {exc}") from exc

    # ── Lifecycle ───────────────────────────────────────────────────

    def start(self) -> None:
        logger.info("WeChatWorkAdapter started (webhook mode)")

    def stop(self) -> None:
        logger.info("WeChatWorkAdapter stopped")
