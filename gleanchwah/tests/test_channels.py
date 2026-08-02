"""测试：多渠道适配层（注册表、消息类、企业微信/飞书、事件桥）。

全部使用 mock（urllib.request.urlopen），不依赖网络或真实凭据。
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from gleanchwah.channels.base import (
    MSG_MARKDOWN,
    MSG_TEXT,
    ChannelAdapter,
    ChannelNotConfigured,
    ChannelRegistry,
    InboundMessage,
    OutboundMessage,
)
from gleanchwah.channels.bridge import EVENT_CHANNEL_INBOUND, ChannelBridge
from gleanchwah.channels.feishu import FeishuAdapter
from gleanchwah.channels.wecom import WeComAdapter
from gleanchwah.core.event_bus import EventBus
from gleanchwah.types import Event


class _FakeResp:
    """模拟 urllib 响应（上下文管理器 + read）。"""

    def __init__(self, text: str) -> None:
        self._text = text

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *a) -> bool:
        return False

    def read(self) -> bytes:
        return self._text.encode("utf-8")


def _json_resp(obj) -> _FakeResp:
    import json

    return _FakeResp(json.dumps(obj))


# ── 注册表 ────────────────────────────────────────────────────────────────


def test_registry_register_get_list() -> None:
    reg = ChannelRegistry()
    assert reg.list() == []
    adapter = WeComAdapter(webhook_key="KEY")
    reg.register(adapter)
    assert reg.get("wecom") is adapter
    assert "wecom" in reg
    assert "feishu" not in reg
    assert reg.list() == ["wecom"]


def test_registry_rejects_empty_name() -> None:
    reg = ChannelRegistry()

    class _Bad(ChannelAdapter):
        name = ""

        def connect(self) -> None: ...

        def disconnect(self) -> None: ...

        def send(self, m: OutboundMessage) -> None: ...

        def health(self) -> dict:
            return {}

    with pytest.raises(ValueError):
        reg.register(_Bad())


# ── 消息数据类 ────────────────────────────────────────────────────────────


def test_inbound_outbound_dataclass() -> None:
    inc = InboundMessage(channel="wecom", user_id="u1", content="hi", msg_type=MSG_TEXT)
    assert inc.channel == "wecom" and inc.user_id == "u1"
    assert isinstance(inc.timestamp, float)
    out = OutboundMessage(channel="feishu", user_id="ou_1", content="yo", msg_type=MSG_MARKDOWN)
    assert out.msg_type == MSG_MARKDOWN


# ── 企业微信 webhook 请求体 ───────────────────────────────────────────────


def test_wecom_webhook_body_text() -> None:
    a = WeComAdapter(webhook_key="KEY")
    body = a._build_webhook_body(OutboundMessage(channel="wecom", user_id="u", content="hello"))
    assert body == {"msgtype": "text", "text": {"content": "hello"}}


def test_wecom_webhook_body_markdown() -> None:
    a = WeComAdapter(webhook_key="KEY")
    body = a._build_webhook_body(
        OutboundMessage(channel="wecom", user_id="u", content="# t", msg_type=MSG_MARKDOWN)
    )
    assert body == {"msgtype": "markdown", "markdown": {"content": "# t"}}


def test_wecom_webhook_send_post() -> None:
    captured: dict = {}
    a = WeComAdapter(webhook_key="ABC123")

    def fake(req, timeout=None):
        captured["url"] = req.full_url
        captured["data"] = req.data
        captured["method"] = req.method
        return _json_resp({"errcode": 0})

    with patch("urllib.request.urlopen", fake):
        a.send(OutboundMessage(channel="wecom", user_id="u", content="hi"))
    assert "key=ABC123" in captured["url"]
    assert captured["method"] == "POST"
    import json

    assert json.loads(captured["data"]) == {"msgtype": "text", "text": {"content": "hi"}}


# ── 企业微信 token 缓存 / 过期 ────────────────────────────────────────────


def test_wecom_token_cached_then_expired() -> None:
    a = WeComAdapter(corpid="C", secret="S", agentid="1")

    calls: list = []

    def fake(req, timeout=None):
        calls.append(req)
        return _json_resp({"errcode": 0, "access_token": "TOK", "expires_in": 7200})

    with patch("urllib.request.urlopen", fake):
        t1 = a._ensure_token()
        t2 = a._ensure_token()  # 应命中缓存，不再请求
        assert t1 == t2 == "TOK"
        assert len(calls) == 1
        # 强制过期后再次获取应重新请求。
        a._token_expire_at = 0.0
        t3 = a._ensure_token()
        assert t3 == "TOK"
        assert len(calls) == 2


# ── 未配置异常 ────────────────────────────────────────────────────────────


def test_wecom_not_configured(monkeypatch) -> None:
    for v in ("GLEANCHWAH_WECOM_CORPID", "GLEANCHWAH_WECOM_SECRET", "GLEANCHWAH_WECOM_AGENTID"):
        monkeypatch.delenv(v, raising=False)
    a = WeComAdapter()
    with pytest.raises(ChannelNotConfigured):
        a.connect()
    with pytest.raises(ChannelNotConfigured):
        a.send(OutboundMessage(channel="wecom", user_id="u", content="x"))


def test_feishu_not_configured(monkeypatch) -> None:
    for v in ("GLEANCHWAH_FEISHU_APP_ID", "GLEANCHWAH_FEISHU_APP_SECRET"):
        monkeypatch.delenv(v, raising=False)
    f = FeishuAdapter()
    with pytest.raises(ChannelNotConfigured):
        f.connect()
    with pytest.raises(ChannelNotConfigured):
        f.send(OutboundMessage(channel="feishu", user_id="ou_1", content="x"))


# ── 飞书 token + 发送 ─────────────────────────────────────────────────────


def test_feishu_token_and_send(monkeypatch) -> None:
    monkeypatch.setenv("GLEANCHWAH_FEISHU_APP_ID", "APPID")
    monkeypatch.setenv("GLEANCHWAH_FEISHU_APP_SECRET", "SECRET")
    f = FeishuAdapter()
    calls: list = []

    def fake(req, timeout=None):
        calls.append(req)
        if "tenant_access_token" in req.full_url:
            return _json_resp({"code": 0, "tenant_access_token": "T", "expire": 7200})
        return _json_resp({"code": 0, "data": {"message_id": "m1"}})

    with patch("urllib.request.urlopen", fake):
        f.send(OutboundMessage(channel="feishu", user_id="ou_1", content="hi"))
    assert len(calls) == 2
    # 第二次请求携带 Bearer Token。
    assert calls[1].get_header("Authorization") == "Bearer T"


# ── 事件桥 ────────────────────────────────────────────────────────────────


def test_bridge_inbound_to_eventbus() -> None:
    reg = ChannelRegistry()
    a = WeComAdapter(webhook_key="KEY")
    reg.register(a)
    bus = EventBus()
    received: list = []
    bus.subscribe(EVENT_CHANNEL_INBOUND, lambda e: received.append(e))
    bridge = ChannelBridge(reg, bus)
    bridge.wire_inbound("wecom")
    a._dispatch(InboundMessage(channel="wecom", user_id="u9", content="ping"))
    assert len(received) == 1
    ev: Event = received[0]
    assert ev.type == EVENT_CHANNEL_INBOUND
    assert ev.data["user_id"] == "u9" and ev.data["content"] == "ping"


def test_bridge_outbound_publishes() -> None:
    reg = ChannelRegistry()
    a = WeComAdapter(webhook_key="KEY")
    reg.register(a)
    bus = EventBus()
    out_events: list = []
    bus.subscribe("channel.outbound", lambda e: out_events.append(e))
    bridge = ChannelBridge(reg, bus)
    captured: dict = {}

    def fake(req, timeout=None):
        captured["url"] = req.full_url
        return _json_resp({"errcode": 0})

    with patch("urllib.request.urlopen", fake):
        bridge.publish_outbound(OutboundMessage(channel="wecom", user_id="u", content="yo"))
    assert "key=KEY" in captured["url"]
    assert len(out_events) == 1
