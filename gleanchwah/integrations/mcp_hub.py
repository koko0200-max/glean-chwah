"""MCPHub — B5 MCP 中控台。

借鉴 MCP (Model Context Protocol) 生态：
统一管理多个 MCP Server 连接，动态注册/注销工具，按需路由。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class MCPServerConfig:
    """MCP Server 配置。"""

    name: str
    transport: str = "stdio"  # stdio / sse / websocket
    command: str = ""
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    enabled: bool = True


@dataclass
class MCPTool:
    """MCP 工具描述。"""

    name: str
    server: str
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)


class MCPHub:
    """MCP 中控台：管理多 Server 连接 + 工具注册 + 路由。

    Usage::

        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs", command="mcp-fs"))
        hub.register_tool(MCPTool(name="read_file", server="fs"))
        tool = hub.find_tool("read_file")
    """

    def __init__(self) -> None:
        self._servers: dict[str, MCPServerConfig] = {}
        self._tools: dict[str, MCPTool] = {}
        self._connections: dict[str, bool] = {}

    def register_server(self, config: MCPServerConfig) -> None:
        self._servers[config.name] = config
        self._connections[config.name] = False

    def unregister_server(self, name: str) -> None:
        self._servers.pop(name, None)
        self._connections.pop(name, None)
        for tool_name in list(self._tools):
            if self._tools[tool_name].server == name:
                del self._tools[tool_name]

    def register_tool(self, tool: MCPTool) -> bool:
        if tool.server not in self._servers:
            logger.warning("Server %s not registered", tool.server)
            return False
        self._tools[tool.name] = tool
        return True

    def unregister_tool(self, name: str) -> None:
        self._tools.pop(name, None)

    def find_tool(self, name: str) -> MCPTool | None:
        return self._tools.get(name)

    def list_tools(self, server: str | None = None) -> list[MCPTool]:
        if server:
            return [t for t in self._tools.values() if t.server == server]
        return list(self._tools.values())

    def list_servers(self) -> list[MCPServerConfig]:
        return list(self._servers.values())

    def connect(self, name: str) -> bool:
        if name not in self._servers:
            return False
        config = self._servers[name]
        if not config.enabled:
            logger.warning("Server %s is disabled", name)
            return False
        self._connections[name] = True
        return True

    def disconnect(self, name: str) -> bool:
        if name not in self._connections:
            return False
        self._connections[name] = False
        return True

    def is_connected(self, name: str) -> bool:
        return self._connections.get(name, False)

    def route_call(self, tool_name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        """路由工具调用到对应 Server。"""
        tool = self._tools.get(tool_name)
        if not tool:
            return {"status": "error", "reason": f"Tool {tool_name} not found"}
        if not self.is_connected(tool.server):
            return {"status": "error", "reason": f"Server {tool.server} not connected"}
        return {
            "status": "routed",
            "tool": tool_name,
            "server": tool.server,
            "args": args or {},
        }

    @property
    def server_count(self) -> int:
        return len(self._servers)

    @property
    def tool_count(self) -> int:
        return len(self._tools)


__all__ = ["MCPServerConfig", "MCPTool", "MCPHub"]
