"""MultiChannelGateway 测试 — B10 多频道网关。"""

from __future__ import annotations

from gleanchwah.im_gateway.multi_channel import (
    ChannelConfig,
    ChannelMessage,
    ChannelType,
    MultiChannelGateway,
)


class TestMultiChannelGateway:
    def test_register_channel(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web"))
        assert gw.channel_count == 1

    def test_unregister_channel(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web"))
        gw.unregister_channel(ChannelType.WEB)
        assert gw.channel_count == 0

    def test_enable_disable(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web"))
        assert gw.disable_channel(ChannelType.WEB)
        assert not gw.is_enabled(ChannelType.WEB)
        assert gw.enable_channel(ChannelType.WEB)
        assert gw.is_enabled(ChannelType.WEB)

    def test_is_registered(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web"))
        assert gw.is_registered(ChannelType.WEB)
        assert not gw.is_registered(ChannelType.API)

    def test_send_success(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web"))
        result = gw.send(ChannelMessage(channel=ChannelType.WEB, content="hello"))
        assert result["status"] == "sent"
        assert gw.sent_count == 1

    def test_send_not_registered(self):
        gw = MultiChannelGateway()
        result = gw.send(ChannelMessage(channel=ChannelType.WEB, content="hello"))
        assert result["status"] == "error"
        assert gw.failed_count == 1

    def test_send_disabled(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web", enabled=False))
        result = gw.send(ChannelMessage(channel=ChannelType.WEB, content="hello"))
        assert result["status"] == "error"

    def test_send_with_handler(self):
        gw = MultiChannelGateway()
        gw.register_channel(
            ChannelConfig(type=ChannelType.WEB, name="web"),
            handler=lambda msg: f"handled: {msg.content}",
        )
        result = gw.send(ChannelMessage(channel=ChannelType.WEB, content="hello"))
        assert result["status"] == "sent"
        assert "handled" in result["result"]

    def test_broadcast(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web"))
        gw.register_channel(ChannelConfig(type=ChannelType.API, name="api"))
        results = gw.broadcast(content="announcement")
        assert len(results) == 2
        assert all(r["status"] == "sent" for r in results)

    def test_broadcast_with_exclude(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web"))
        gw.register_channel(ChannelConfig(type=ChannelType.API, name="api"))
        results = gw.broadcast(content="msg", exclude=[ChannelType.API])
        assert len(results) == 1

    def test_list_channels(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web"))
        gw.register_channel(ChannelConfig(type=ChannelType.API, name="api"))
        assert len(gw.list_channels()) == 2

    def test_list_enabled_channels(self):
        gw = MultiChannelGateway()
        gw.register_channel(ChannelConfig(type=ChannelType.WEB, name="web"))
        gw.register_channel(ChannelConfig(type=ChannelType.API, name="api", enabled=False))
        assert len(gw.list_enabled_channels()) == 1

    def test_channel_config_defaults(self):
        config = ChannelConfig(type=ChannelType.WEB, name="web")
        assert config.enabled
        assert config.config == {}

    def test_channel_message_defaults(self):
        msg = ChannelMessage(channel=ChannelType.WEB, content="hello")
        assert msg.target == ""
        assert msg.metadata == {}
