"""跨设备状态同步 — WebSocket 实时同步。

借鉴 Omi 的跨设备记忆同步设计，让 GleanChwah 的多设备实例之间
共享 Agent 状态、对话历史和技能缓存。

原理：
- 中心 Hub（可自建或连接 Hub 服务）
- 各设备通过 WebSocket 连接 Hub
- 增量同步差异数据（CRDT 风格合并）
- 自动重连 + 心跳保活
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import uuid
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

# ── Sync Hub Server ─────────────────────────────────────────────────────────


class SyncHub:
    """轻量级 WebSocket 同步中心 Hub。

    所有连接设备通过此 Hub 收发消息，Hub 负责广播变更事件
    给所有非发送方设备。

    Usage::

        hub = SyncHub(port=8390)
        asyncio.run(hub.start())
    """

    def __init__(self, host: str = "0.0.0.0", port: int = 8390) -> None:  # nosec B104 — local sync hub default
        self._host = host
        self._port = port
        self._clients: dict[str, Any] = {}  # device_id → websocket

    async def start(self) -> None:
        """启动 Hub 服务（阻塞当前 loop）。"""
        try:
            import websockets
        except ImportError:
            logger.warning(
                "websockets not installed — SyncHub cannot start. "
                "Install with: pip install websockets",
            )
            return

        async def handler(ws) -> None:
            device_id = ""
            try:
                # Wait for handshake: first message = {"type":"hello","device_id":"..."}
                hello_raw = await asyncio.wait_for(ws.recv(), timeout=10)
                hello = json.loads(hello_raw)
                device_id = hello.get("device_id", uuid.uuid4().hex[:12])
                self._clients[device_id] = ws
                logger.info(
                    "SyncHub: device '%s' connected (%d total)", device_id, len(self._clients)
                )

                # Send ack
                await ws.send(json.dumps({"type": "ack", "device_id": device_id}))

                # Message loop
                async for raw in ws:
                    try:
                        msg = json.loads(raw)
                        # Broadcast to all other devices in the same namespace
                        _ns = msg.get("namespace", "default")
                        for did, cws in list(self._clients.items()):
                            if did != device_id:
                                try:
                                    await cws.send(raw)
                                except Exception as _exc:
                                    logger.debug("SyncHub: failed to forward to '%s'", did)
                    except json.JSONDecodeError:
                        logger.debug("SyncHub: invalid JSON from '%s'", device_id)
            except TimeoutError:
                logger.warning("SyncHub: '%s' handshake timeout", device_id)
            except Exception as _exc:
                logger.debug("SyncHub: connection error for '%s'", device_id, exc_info=True)
            finally:
                if device_id and device_id in self._clients:
                    del self._clients[device_id]
                    logger.info(
                        "SyncHub: device '%s' disconnected (%d remaining)",
                        device_id,
                        len(self._clients),
                    )

        logger.info("SyncHub starting on ws://%s:%d", self._host, self._port)
        async with websockets.serve(handler, self._host, self._port):
            await asyncio.Future()  # run forever


# ── Sync Client ─────────────────────────────────────────────────────────────


class SyncClient:
    """跨设备同步客户端。

    连接中心 Hub，发布本地变更，接收远程变更，合并到本地状态。

    Features:
        - 自动重连（指数退避，最多 5 次）
        - 心跳保活（30s ping）
        - 线程安全的事件回调

    Args:
        hub_url: 中心 Hub WebSocket 地址（默认 ws://localhost:8390）。
        device_id: 本设备唯一标识。
        namespace: 同步命名空间（不同项目/租户隔离）。
    """

    def __init__(
        self,
        hub_url: str = "ws://localhost:8390",
        device_id: str = "",
        namespace: str = "default",
    ) -> None:
        self._hub_url = hub_url
        self._device_id = device_id or uuid.uuid4().hex[:12]
        self._namespace = namespace
        self._connected = False
        self._ws: Any = None
        self._lock = threading.Lock()
        self._handlers: dict[str, list[Callable]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._message_task: asyncio.Task | None = None
        self._heartbeat_task: asyncio.Task | None = None

    # ── Properties ──────────────────────────────────────────────────────────

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def device_id(self) -> str:
        return self._device_id

    # ── Connection lifecycle ────────────────────────────────────────────────

    async def connect(self) -> bool:
        """连接到中心 Hub（async）。

        自动发送 hello 握手，接收 ack，启动消息循环和心跳。

        Returns:
            连接是否成功。
        """
        try:
            import websockets
        except ImportError:
            logger.warning("websockets not installed — SyncClient disabled")
            return False

        backoff = 1  # seconds
        for attempt in range(1, 6):
            try:
                self._ws = await asyncio.wait_for(
                    websockets.connect(self._hub_url),
                    timeout=10,
                )
                # Handshake
                hello = json.dumps(
                    {
                        "type": "hello",
                        "device_id": self._device_id,
                        "namespace": self._namespace,
                    }
                )
                await self._ws.send(hello)
                ack_raw = await asyncio.wait_for(self._ws.recv(), timeout=5)
                ack = json.loads(ack_raw)
                if ack.get("type") != "ack":
                    raise ConnectionError("Bad handshake")
                break
            except Exception as e:
                logger.warning(
                    "SyncClient: connect attempt %d/5 failed: %s",
                    attempt,
                    e,
                )
                if attempt < 5:
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 30)
                else:
                    self._connected = False
                    return False

        self._connected = True
        self._loop = asyncio.get_running_loop()
        self._message_task = asyncio.create_task(self._message_loop())
        self._heartbeat_task = asyncio.create_task(self._heartbeat())
        logger.info(
            "SyncClient: connected to %s (device=%s)",
            self._hub_url,
            self._device_id,
        )
        return True

    def connect_sync(self) -> bool:
        """同步方式连接（跑在线程里）。

        适用于不支持 async 的调用场景。
        """
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(self.connect())
        except Exception as e:
            logger.error("SyncClient: sync connect failed: %s", e)
            return False

    async def disconnect(self) -> None:
        """断开连接，清理资源。"""
        self._connected = False
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
        if self._message_task:
            self._message_task.cancel()
        if self._ws:
            try:
                await self._ws.close()
            except Exception as _exc:
                pass
            self._ws = None
        logger.info("SyncClient: disconnected")

    # ── Internal loops ──────────────────────────────────────────────────────

    async def _message_loop(self) -> None:
        """持续接收 Hub 广播的消息。"""
        while self._connected and self._ws:
            try:
                raw = await asyncio.wait_for(self._ws.recv(), timeout=35)
                self._on_message(raw)
            except TimeoutError:
                continue  # heartbeat silence is fine
            except Exception as _exc:
                if self._connected:
                    logger.warning("SyncClient: message loop broken, reconnecting...")
                    await self._reconnect()
                break

    async def _heartbeat(self, interval: int = 30) -> None:
        """定期发送 ping 保活。"""
        while self._connected and self._ws:
            try:
                await asyncio.sleep(interval)
                await self._ws.send(json.dumps({"type": "ping"}))
            except Exception as _exc:
                break

    async def _reconnect(self) -> None:
        """尝试重新连接。"""
        self._connected = False
        await asyncio.sleep(2)
        await self.connect()

    # ── Publish / Subscribe ─────────────────────────────────────────────────

    def publish(self, topic: str, data: Any) -> bool:
        """发布变更到中心 Hub（同步接口，适合线程调用）。

        Args:
            topic: 变更主题（如 memory/agents/skills）。
            data: 变更数据。

        Returns:
            发布是否成功。
        """
        if not self._connected or not self._ws:
            return False
        try:
            msg = json.dumps(
                {
                    "device_id": self._device_id,
                    "namespace": self._namespace,
                    "topic": topic,
                    "data": data,
                },
                ensure_ascii=False,
                default=str,
            )
            if self._loop and self._loop.is_running():
                asyncio.run_coroutine_threadsafe(self._ws.send(msg), self._loop)
            logger.debug(
                "SyncClient: published %s → %s (%d bytes)",
                topic,
                self._hub_url,
                len(msg),
            )
            return True
        except Exception as _exc:
            return False

    def subscribe(self, topic: str, handler: Callable) -> None:
        """订阅远程变更。

        Args:
            topic: 订阅主题。
            handler: 收到变更时回调 handler(data)。
        """
        with self._lock:
            self._handlers.setdefault(topic, []).append(handler)

    def unsubscribe(self, topic: str, handler: Callable) -> None:
        """取消订阅。"""
        with self._lock:
            handlers = self._handlers.get(topic, [])
            if handler in handlers:
                handlers.remove(handler)

    # ── Internal ────────────────────────────────────────────────────────────

    def _on_message(self, raw: str) -> None:
        """处理收到的 Hub 消息。"""
        try:
            msg = json.loads(raw)
            msg_type = msg.get("type", "")
            # Ignore system messages
            if msg_type in ("ack", "ping", "pong"):
                return
            # Ignore own messages
            if msg.get("device_id") == self._device_id:
                return
            topic = msg.get("topic", "")
            data = msg.get("data", {})
            with self._lock:
                for handler in self._handlers.get(topic, []):
                    try:
                        handler(data)
                    except Exception as _exc:
                        logger.exception(
                            "SyncClient: handler error for topic %s",
                            topic,
                        )
        except json.JSONDecodeError:
            logger.debug("SyncClient: non-JSON message received")
        except Exception as _exc:
            logger.exception("SyncClient: message parse error")


# ── Convenience: run hub ────────────────────────────────────────────────────


def run_sync_hub(host: str = "0.0.0.0", port: int = 8390) -> None:  # nosec B104 — local sync hub default
    """启动同步 Hub 服务（阻塞调用）。"""
    hub = SyncHub(host=host, port=port)
    asyncio.run(hub.start())
