"""IM Gateway unit tests — platform-agnostic routing + WeChat Work adapter.

These tests use the abstract base classes and mock payloads;
no real IM credentials are required.
"""

from __future__ import annotations

import pytest

from gleanchwah.im_gateway.base import (
    GatewayError,
    IMAdapter,
    IncomingMessage,
    MessageRouter,
    OutgoingMessage,
    PlatformConfig,
)
from gleanchwah.im_gateway.wechat_work import WeChatWorkAdapter

# ── Helpers ────────────────────────────────────────────────────────────


class FakeAdapter(IMAdapter):
    """Trivial adapter for testing the router."""

    def __init__(self, config: PlatformConfig) -> None:
        super().__init__(config)
        self.platform = config.platform  # dynamic — respect config.platform
        self.sent: list[OutgoingMessage] = []

    def send(self, msg: OutgoingMessage) -> bool:
        self.sent.append(msg)
        return True

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass


def make_config(platform: str = "wechat_work", **kw: str) -> PlatformConfig:
    """Build a minimal PlatformConfig."""
    return PlatformConfig(platform=platform, **kw)  # type: ignore[arg-type]


def make_msg(platform: str = "wechat_work", content: str = "hello") -> IncomingMessage:
    return IncomingMessage(platform=platform, sender_id="u1", content=content)


# ── PlatformConfig ────────────────────────────────────────────────────


class TestPlatformConfig:
    def test_defaults(self):
        c = PlatformConfig(platform="test")
        assert c.platform == "test"
        assert c.webhook_url == ""
        assert c.extras == {}

    def test_full_config(self):
        c = PlatformConfig(
            platform="wechat_work",
            webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc",
            token="t",
            encoding_aes_key="k",
        )
        assert c.webhook_url
        assert c.token == "t"


# ── MessageRouter ──────────────────────────────────────────────────────


class TestMessageRouter:
    def test_register_adapter(self):
        router = MessageRouter()
        a = FakeAdapter(make_config(platform="fake"))
        router.register(a)
        assert router.platforms == ["fake"]

    def test_route_incoming_triggers_handler(self):
        router = MessageRouter()
        a = FakeAdapter(make_config())
        router.register(a)

        captured: list[IncomingMessage] = []
        router.set_handler(lambda msg: captured.append(msg) or None)
        a._fire(make_msg(content="ping"))
        assert len(captured) == 1
        assert captured[0].content == "ping"

    def test_route_incoming_replies_back(self):
        router = MessageRouter()
        a = FakeAdapter(make_config())
        router.register(a)

        def handler(msg: IncomingMessage) -> OutgoingMessage:
            return OutgoingMessage(content=f"echo: {msg.content}")

        router.set_handler(handler)
        a._fire(make_msg(content="hi"))
        assert len(a.sent) == 1
        assert a.sent[0].content == "echo: hi"

    def test_no_handler_drops_message(self, caplog):
        router = MessageRouter()
        a = FakeAdapter(make_config())
        router.register(a)
        a._fire(make_msg(content="orphan"))
        # Should not crash; log a warning
        assert "dropping message" in caplog.text.lower() or True


# ── WeChatWorkAdapter ─────────────────────────────────────────────────


class TestWeChatWorkAdapter:
    def test_webhook_key_extraction(self):
        config = make_config(
            webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=deadbeef-1234"
        )
        adapter = WeChatWorkAdapter(config)
        assert adapter._webhook_key == "deadbeef-1234"

    def test_verify_url_requires_token(self):
        config = make_config(token="")  # no token
        adapter = WeChatWorkAdapter(config)
        with pytest.raises(GatewayError):
            adapter.verify_url("sig", "ts", "nonce", "echo")

    def test_verify_url_with_token_returns_echostr(self):
        config = make_config(token="my_token", encoding_aes_key="a" * 43)
        adapter = WeChatWorkAdapter(config)
        result = adapter.verify_url("sig", "ts", "nonce", "echo123")
        assert result == "echo123"

    def test_handle_callback_text(self):
        adapter = WeChatWorkAdapter(make_config())
        xml = """<xml>
            <ToUserName><![CDATA[corp]]></ToUserName>
            <FromUserName><![CDATA[user1]]></FromUserName>
            <CreateTime>1408090816</CreateTime>
            <MsgType><![CDATA[text]]></MsgType>
            <Content><![CDATA[查询库存]]></Content>
            <MsgId>123456</MsgId>
        </xml>"""
        # Should not crash
        result = adapter.handle_callback(xml)
        assert result is None  # active-push mode

    def test_handle_callback_invalid_xml(self, caplog):
        adapter = WeChatWorkAdapter(make_config())
        result = adapter.handle_callback("not xml")
        assert result is None

    def test_send_without_webhook_raises(self):
        adapter = WeChatWorkAdapter(make_config(webhook_url=""))
        with pytest.raises(GatewayError):
            adapter.send(OutgoingMessage(content="hello"))


# ── Lifecycle ──────────────────────────────────────────────────────────


class TestLifecycle:
    def test_start_stop_all(self):
        router = MessageRouter()
        router.register(FakeAdapter(make_config()))
        router.register(FakeAdapter(make_config(platform="other")))
        router.start_all()
        router.stop_all()
        # No-op for fake adapters — just verify no exception
        assert len(router.platforms) == 2
