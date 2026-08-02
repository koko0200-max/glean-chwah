"""MCP (Model Context Protocol) 适配器 — 与 Goose MCP Server 互通。

MCP 是 Anthropic 提出的 AI 工具互操作标准协议，基于 JSON-RPC 2.0。
本适配器实现 MCP Client 端，将 Goose/GleanChwah 技能系统与 MCP 生态打通。

协议说明：
- 传输层：stdio (子进程) 或 HTTP (SSE 流)
- 消息格式：JSON-RPC 2.0 (method/params/id/jsonrpc)
- 生命周期：initialize → tools/list → tools/call → shutdown

用法::

    adapter = MCPAdapter(server_command=["python", "mcp_server.py"])
    tools = await adapter.list_tools()
    result = await adapter.call_tool("weather", {"city": "Beijing"})
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import uuid
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

# ── Data Models ─────────────────────────────────────────────────────────────


@dataclass
class MCPTool:
    """MCP 工具定义（对应 JSON-RPC tools/list 响应项）。"""

    name: str
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)


@dataclass
class MCPServerInfo:
    """MCP 服务端信息（initialize 响应）。"""

    name: str
    version: str = "0.0.0"
    protocol_version: str = "2024-11-05"


class MCPError(Exception):
    """MCP 协议层错误。"""


# ── Transport ───────────────────────────────────────────────────────────────


class StdioTransport:
    """通过子进程 stdio 与 MCP Server 通信。"""

    def __init__(self, command: list[str], cwd: str | None = None) -> None:
        self._command = command
        self._cwd = cwd
        self._proc: subprocess.Popen | None = None
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        self._proc = subprocess.Popen(
            self._command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=self._cwd,
        )
        logger.info("MCP stdio transport connected: %s", self._command)

    async def disconnect(self) -> None:
        if self._proc:
            self._proc.stdin.close()  # type: ignore[union-attr]
            self._proc.terminate()
            self._proc = None

    async def _read_response(self) -> dict[str, Any]:
        assert self._proc and self._proc.stdout
        loop = asyncio.get_event_loop()
        line = await loop.run_in_executor(None, self._proc.stdout.readline)
        if not line:
            raise MCPError("MCP server closed connection")
        return json.loads(line.decode("utf-8"))

    async def send(self, method: str, params: dict | None = None) -> dict[str, Any]:
        async with self._lock:
            msg = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": str(uuid.uuid4())[:8],
                    "method": method,
                    "params": params or {},
                },
                ensure_ascii=False,
            )
            assert self._proc and self._proc.stdin
            self._proc.stdin.write((msg + "\n").encode("utf-8"))
            self._proc.stdin.flush()
            resp = await self._read_response()
            if "error" in resp:
                raise MCPError(resp["error"].get("message", str(resp["error"])))
            return resp.get("result", {})


# ── MCP Client ──────────────────────────────────────────────────────────────


class MCPAdapter:
    """MCP 协议客户端适配器。

    负责与 MCP Server 建立连接、协商协议版本、列出工具、调用工具。
    支持 stdio 传输（子进程）模式，HTTP/SSE 模式预留。

    Args:
        server_command: 启动 MCP Server 的命令行。
        cwd: 子进程工作目录。
    """

    def __init__(self, server_command: list[str], cwd: str | None = None) -> None:
        self._transport = StdioTransport(server_command, cwd=cwd)
        self._connected = False
        self._server_info: MCPServerInfo | None = None

    async def connect(self) -> MCPServerInfo:
        await self._transport.connect()
        result = await self._transport.send(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "gleanchwah-mcp", "version": "0.5.0"},
            },
        )
        self._server_info = MCPServerInfo(
            name=result.get("serverInfo", {}).get("name", "unknown"),
            version=result.get("serverInfo", {}).get("version", "0.0.0"),
            protocol_version=result.get("protocolVersion", "2024-11-05"),
        )
        self._connected = True
        logger.info("MCP connected: %s v%s", self._server_info.name, self._server_info.version)
        return self._server_info

    async def disconnect(self) -> None:
        self._connected = False
        await self._transport.disconnect()

    async def list_tools(self) -> list[MCPTool]:
        if not self._connected:
            raise MCPError("Not connected")
        result = await self._transport.send("tools/list")
        return [
            MCPTool(
                name=t["name"],
                description=t.get("description", ""),
                input_schema=t.get("inputSchema", {}),
            )
            for t in result.get("tools", [])
        ]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if not self._connected:
            raise MCPError("Not connected")
        result = await self._transport.send("tools/call", {"name": name, "arguments": arguments})
        return result.get("content", result)

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def server_name(self) -> str:
        return self._server_info.name if self._server_info else ""


# ── Plugin Entry Point ─────────────────────────────────────────────────────


class MCPPluginAdapter:
    """将 MCP Server 包装为 GleanChwah 插件。"""

    name = "mcp-adapter"
    version = "0.5.0"
    description = "Bridge GleanChwah skills to MCP ecosystem"

    def __init__(self) -> None:
        self._adapters: dict[str, MCPAdapter] = {}

    async def on_load(self, ctx: Any) -> None:
        servers = ctx.config.get("mcp_servers", [])
        for server_cfg in servers:
            name = server_cfg.get("name", "mcp")
            cmd = server_cfg.get("command", [])
            cwd = server_cfg.get("cwd")
            adapter = MCPAdapter(server_command=cmd, cwd=cwd)
            await adapter.connect()
            tools = await adapter.list_tools()
            for tool in tools:
                ctx.skill_system.register_dynamic(
                    name=f"{name}:{tool.name}",
                    description=tool.description,
                    handler=lambda args, a=adapter, t=tool: asyncio.run(a.call_tool(t.name, args)),
                    category="mcp",
                )
            self._adapters[name] = adapter
            logger.info("MCP server '%s' loaded: %d tools", name, len(tools))

    async def on_unload(self, ctx: Any) -> None:
        for name, adapter in self._adapters.items():
            await adapter.disconnect()
            logger.info("MCP server '%s' disconnected", name)
        self._adapters.clear()
