"""MCP Server Manager tests — discovery, config, connect, search, shutdown."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from gleanchwah.plugin.adapters.mcp_adapter import MCPError, MCPTool
from gleanchwah.plugin.mcp_manager import MCPServerConfig, MCPServerManager, MCPServerStatus


def make_tool(name: str, desc: str = "") -> MCPTool:
    return MCPTool(name=name, description=desc)


def fake_adapter_connect(manager: MCPServerManager, name: str, tools: list[MCPTool]) -> None:
    mock = AsyncMock()
    mock.list_tools = AsyncMock(return_value=tools)
    mock.call_tool = AsyncMock(return_value={"ok": True})
    mock.shutdown = AsyncMock()
    manager._adapters[name] = mock
    manager._tools_cache[name] = tools
    st = manager._status.setdefault(
        name,
        MCPServerStatus(config=MCPServerConfig(name=name, command=[], source_file="mock")),
    )
    st.connected = True
    st.tool_count = len(tools)
    st.tools = tools


class TestConfigParsing:
    def test_from_json_minimal(self, tmp_path: Path):
        f = tmp_path / "test.json"
        f.write_text('{"name":"test","description":"desc"}')
        cfg = MCPServerConfig.from_json(f)
        assert cfg.name == "test"

    def test_from_json_with_command(self, tmp_path: Path):
        f = tmp_path / "test.json"
        f.write_text('{"name":"git","command":["python","-m","git_mcp"]}')
        cfg = MCPServerConfig.from_json(f)
        assert cfg.command == ["python", "-m", "git_mcp"]

    def test_from_json_string_command(self, tmp_path: Path):
        f = tmp_path / "test.json"
        f.write_text('{"name":"git","command":"python -m git_mcp"}')
        cfg = MCPServerConfig.from_json(f)
        assert cfg.command == ["python -m git_mcp"]


class TestDiscovery:
    def test_discover_from_community(self):
        mgr = MCPServerManager()
        configs = mgr.discover()
        assert len(configs) >= 5
        names = {c.name for c in configs}
        assert "database" in names
        assert "filesystem" in names
        assert "git" in names
        assert "http-fetch" in names
        assert "web-search" in names

    def test_discover_empty_dir(self, tmp_path: Path):
        mgr = MCPServerManager(discovery_root=tmp_path)
        configs = mgr.discover()
        assert configs == []

    def test_discover_non_existent_dir(self):
        mgr = MCPServerManager(discovery_root=Path("/nonexistent/mcp"))
        configs = mgr.discover()
        assert configs == []


class TestConnection:
    def test_connect_via_mock(self):
        mgr = MCPServerManager()
        mgr._configs["git"] = MCPServerConfig(name="git", command=[], source_file="mock")
        fake_adapter_connect(mgr, "git", [make_tool("git_status"), make_tool("git_commit")])
        assert mgr.status["git"].connected
        assert mgr.status["git"].tool_count == 2

    def test_connect_unknown_raises(self):
        import asyncio

        mgr = MCPServerManager()
        with pytest.raises(MCPError, match="Unknown MCP server"):
            asyncio.run(mgr.connect("nonexistent"))


class TestToolAccess:
    def test_list_all_tools(self):
        mgr = MCPServerManager()
        fake_adapter_connect(mgr, "git", [make_tool("git_status"), make_tool("git_commit")])
        fake_adapter_connect(mgr, "db", [make_tool("db_query")])
        all_tools = mgr.list_all_tools()
        assert len(all_tools) == 2

    def test_search_tools(self):
        mgr = MCPServerManager()
        fake_adapter_connect(mgr, "git", [make_tool("git_status", "show status")])
        fake_adapter_connect(mgr, "db", [make_tool("db_query", "run query")])
        results = mgr.search_tools("status")
        assert "git" in results
        assert "db" not in results

    @pytest.mark.asyncio
    async def test_call_tool(self):
        mgr = MCPServerManager()
        fake_adapter_connect(mgr, "git", [make_tool("git_status")])
        result = await mgr.call("git", "git_status", {"repo": "."})
        assert result == {"ok": True}

    def test_call_disconnected_raises(self):
        import asyncio

        mgr = MCPServerManager()
        with pytest.raises(MCPError, match="not connected"):
            asyncio.run(mgr.call("git", "status", {}))


class TestStatus:
    def test_total_tools(self):
        mgr = MCPServerManager()
        fake_adapter_connect(mgr, "a", [make_tool("a1"), make_tool("a2")])
        fake_adapter_connect(mgr, "b", [make_tool("b1")])
        assert mgr.total_tools == 3

    def test_servers_property(self):
        mgr = MCPServerManager()
        mgr._configs["git"] = MCPServerConfig(name="git", command=[], source_file="mock")
        assert list(mgr.servers.keys()) == ["git"]


class TestShutdown:
    @pytest.mark.asyncio
    async def test_shutdown_clears_state(self):
        mgr = MCPServerManager()
        fake_adapter_connect(mgr, "git", [make_tool("git_status")])
        await mgr.shutdown()
        assert mgr._adapters == {}
        assert mgr._tools_cache == {}
        assert not mgr.status["git"].connected


class TestConnectAll:
    @pytest.mark.asyncio
    async def test_connect_all_runs_discover(self):
        mgr = MCPServerManager()
        mgr._configs["a"] = MCPServerConfig(name="a", command=[], source_file="mock")
        mgr._configs["b"] = MCPServerConfig(name="b", command=[], source_file="mock")
        with patch.object(mgr, "connect", new_callable=AsyncMock) as mock_connect:
            mock_connect.side_effect = lambda name: MCPServerStatus(
                config=mgr._configs[name],
                connected=True,
                tool_count=1,
            )
            results = await mgr.connect_all()
            assert "a" in results
            assert "b" in results
