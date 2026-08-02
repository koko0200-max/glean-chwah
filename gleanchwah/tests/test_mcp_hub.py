"""MCPHub 测试 — B5 MCP 中控台。"""

from __future__ import annotations

from gleanchwah.integrations.mcp_hub import MCPHub, MCPServerConfig, MCPTool


class TestMCPHub:
    def test_register_server(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        assert hub.server_count == 1

    def test_unregister_server(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        hub.unregister_server("fs")
        assert hub.server_count == 0

    def test_register_tool(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        assert hub.register_tool(MCPTool(name="read", server="fs"))
        assert hub.tool_count == 1

    def test_register_tool_no_server(self):
        hub = MCPHub()
        assert not hub.register_tool(MCPTool(name="read", server="nonexistent"))

    def test_unregister_server_removes_tools(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        hub.register_tool(MCPTool(name="read", server="fs"))
        hub.unregister_server("fs")
        assert hub.tool_count == 0

    def test_find_tool(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        hub.register_tool(MCPTool(name="read", server="fs"))
        tool = hub.find_tool("read")
        assert tool is not None
        assert tool.server == "fs"

    def test_find_tool_nonexistent(self):
        hub = MCPHub()
        assert hub.find_tool("nonexistent") is None

    def test_list_tools_by_server(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        hub.register_server(MCPServerConfig(name="db"))
        hub.register_tool(MCPTool(name="read", server="fs"))
        hub.register_tool(MCPTool(name="query", server="db"))
        fs_tools = hub.list_tools(server="fs")
        assert len(fs_tools) == 1

    def test_connect(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        assert hub.connect("fs")
        assert hub.is_connected("fs")

    def test_connect_disabled(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs", enabled=False))
        assert not hub.connect("fs")

    def test_disconnect(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        hub.connect("fs")
        assert hub.disconnect("fs")
        assert not hub.is_connected("fs")

    def test_route_call_success(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        hub.register_tool(MCPTool(name="read", server="fs"))
        hub.connect("fs")
        result = hub.route_call("read", args={"path": "/tmp"})
        assert result["status"] == "routed"

    def test_route_call_not_connected(self):
        hub = MCPHub()
        hub.register_server(MCPServerConfig(name="fs"))
        hub.register_tool(MCPTool(name="read", server="fs"))
        result = hub.route_call("read")
        assert result["status"] == "error"

    def test_route_call_tool_not_found(self):
        hub = MCPHub()
        result = hub.route_call("nonexistent")
        assert result["status"] == "error"
