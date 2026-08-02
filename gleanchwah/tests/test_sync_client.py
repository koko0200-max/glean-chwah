"""测试 gleanchwah.core.sync_client — 跨设备同步客户端。"""

from __future__ import annotations

from unittest.mock import MagicMock

from gleanchwah.core.sync_client import SyncClient, SyncHub

# ── SyncClient 初始化 ─────────────────────────────────────────────────────


def test_sync_client_initial_state():
    """测试 SyncClient 初始状态。"""
    client = SyncClient()
    assert client.connected is False
    assert client.device_id is not None


def test_sync_client_custom_device_id():
    """测试自定义设备 ID。"""
    client = SyncClient(device_id="my-device-001")
    assert client.device_id == "my-device-001"


def test_sync_client_default_device_id():
    """测试未指定设备 ID 时自动生成。"""
    client = SyncClient()
    assert len(client.device_id) == 12  # uuid4 hex[:12]


def test_sync_client_custom_hub_url():
    """测试自定义 Hub URL。"""
    client = SyncClient(hub_url="ws://192.168.1.100:9000")
    assert client._hub_url == "ws://192.168.1.100:9000"


def test_sync_client_custom_namespace():
    """测试自定义命名空间。"""
    client = SyncClient(namespace="production")
    assert client._namespace == "production"


# ── 发布/订阅 ─────────────────────────────────────────────────────────────


def test_publish_when_disconnected():
    """测试未连接时发布返回 False。"""
    client = SyncClient()
    result = client.publish("topic", {"data": "value"})
    assert result is False


def test_subscribe_handler():
    """测试订阅事件处理器。"""
    client = SyncClient()
    handler = MagicMock()
    client.subscribe("memory_update", handler)
    assert len(client._handlers["memory_update"]) == 1


def test_unsubscribe_handler():
    """测试取消订阅。"""
    client = SyncClient()
    handler = MagicMock()
    client.subscribe("memory_update", handler)
    client.unsubscribe("memory_update", handler)
    assert handler not in client._handlers["memory_update"]


def test_unsubscribe_nonexistent():
    """测试取消未注册的处理器不报错。"""
    client = SyncClient()
    handler = MagicMock()
    client.unsubscribe("memory_update", handler)  # 不应抛出异常


# ── 消息处理 ──────────────────────────────────────────────────────────────


def test_on_message_ignores_system_messages():
    """测试忽略系统消息（ack, ping, pong）。"""
    client = SyncClient()
    handler = MagicMock()
    client.subscribe("topic", handler)

    client._on_message('{"type":"ack","device_id":"other"}')
    client._on_message('{"type":"ping"}')
    client._on_message('{"type":"pong"}')
    handler.assert_not_called()


def test_on_message_ignores_own_messages():
    """测试忽略自己发出的消息。"""
    client = SyncClient()
    handler = MagicMock()
    client.subscribe("topic", handler)

    msg = f'{{"device_id":"{client.device_id}","topic":"topic","data":{{}}}}'
    client._on_message(msg)
    handler.assert_not_called()


def test_on_message_dispatches_to_handler():
    """测试将消息分发给处理器。"""
    client = SyncClient()
    handler = MagicMock()
    client.subscribe("memory_update", handler)

    msg = '{"device_id":"other-device","topic":"memory_update","data":{"id":1}}'
    client._on_message(msg)
    handler.assert_called_once_with({"id": 1})


def test_on_message_multiple_handlers():
    """测试同一主题多个处理器。"""
    client = SyncClient()
    h1 = MagicMock()
    h2 = MagicMock()
    client.subscribe("topic", h1)
    client.subscribe("topic", h2)

    msg = '{"device_id":"other","topic":"topic","data":"test"}'
    client._on_message(msg)
    h1.assert_called_once()
    h2.assert_called_once()


def test_on_message_handler_error_does_not_crash():
    """测试处理器抛出异常不影响其他处理器。"""
    client = SyncClient()
    failing = MagicMock(side_effect=RuntimeError("boom"))
    succeeding = MagicMock()
    client.subscribe("topic", failing)
    client.subscribe("topic", succeeding)

    msg = '{"device_id":"other","topic":"topic","data":"test"}'
    client._on_message(msg)  # 不应抛出异常
    failing.assert_called_once()
    succeeding.assert_called_once()


def test_on_message_invalid_json():
    """测试无效 JSON 消息不崩溃。"""
    client = SyncClient()
    client._on_message("not valid json")  # 不应抛出异常


# ── SyncHub ───────────────────────────────────────────────────────────────


def test_sync_hub_initialization():
    """测试 SyncHub 初始化。"""
    hub = SyncHub(host="127.0.0.1", port=9999)
    assert hub._host == "127.0.0.1"
    assert hub._port == 9999
    assert len(hub._clients) == 0


def test_sync_hub_defaults():
    """测试 SyncHub 默认参数。"""
    hub = SyncHub()
    assert hub._host == "0.0.0.0"
    assert hub._port == 8390
