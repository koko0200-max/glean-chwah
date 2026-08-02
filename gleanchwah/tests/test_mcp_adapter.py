"""MCP Adapter unit tests with mocked stdio transport.

Covers:
- JSON-RPC 2.0 message encoding/decoding
- StdioTransport response parsing
- MCPAdapter lifecycle (initialize → tools/list → tools/call → shutdown)
- Error handling (protocol errors, timeouts, broken pipes)
- MCPPluginAdapter plugin entry point
"""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Make the project importable when pytest is invoked from the project root.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from gleanchwah.plugin.adapters.mcp_adapter import (  # noqa: E402
    MCPAdapter,
    MCPError,
    MCPPluginAdapter,
    MCPServerInfo,
    MCPTool,
    StdioTransport,
)

# ── Helpers ─────────────────────────────────────────────────────────────────


def _make_mock_proc(responses=None):
    """Create a mock subprocess.Popen-compatible object.

    ``responses`` is an iterable of bytes objects to be returned by successive
    ``stdout.readline()`` calls. The first element is returned on the first
    read; once exhausted, readline returns ``b""`` (simulating EOF).
    """
    proc = MagicMock(name="MockPopen")
    proc.stdin = MagicMock(name="stdin")
    proc.stdout = MagicMock(name="stdout")
    proc.stderr = MagicMock(name="stderr")
    proc.stdin.write = MagicMock()
    proc.stdin.flush = MagicMock()
    proc.stdin.close = MagicMock()
    proc.terminate = MagicMock()
    proc.kill = MagicMock()

    it = iter(responses or [])

    def readline(*_args, **_kwargs):
        try:
            return next(it)
        except StopIteration:
            return b""

    proc.stdout.readline = readline
    return proc


def _patch_subprocess_popen(monkeypatch, responses=None, proc=None):
    """Patch ``subprocess.Popen`` inside the mcp_adapter module.

    Returns the mock Popen class that callers can introspect.
    """
    if proc is None:
        proc = _make_mock_proc(responses)
    popen_mock = MagicMock(name="subprocess.Popen", return_value=proc)
    monkeypatch.setattr(
        "gleanchwah.plugin.adapters.mcp_adapter.subprocess.Popen",
        popen_mock,
    )
    return popen_mock, proc


# ── StdioTransport ──────────────────────────────────────────────────────────


class TestStdioTransport:
    """Transport-layer JSON-RPC encoding/decoding & process lifecycle."""

    @pytest.mark.asyncio
    async def test_connect_starts_subprocess(self, monkeypatch, tmp_path):
        popen_mock, proc = _patch_subprocess_popen(monkeypatch)
        transport = StdioTransport(command=["echo", "hello"], cwd=str(tmp_path))

        await transport.connect()

        popen_mock.assert_called_once()
        kwargs = popen_mock.call_args.kwargs
        assert kwargs["stdin"] is not None
        assert kwargs["stdout"] is not None
        assert kwargs["stderr"] is not None
        assert kwargs["cwd"] == str(tmp_path)
        assert transport._proc is proc

    @pytest.mark.asyncio
    async def test_disconnect_terminates_process(self, monkeypatch, tmp_path):
        _, proc = _patch_subprocess_popen(monkeypatch)
        transport = StdioTransport(command=["noop"], cwd=str(tmp_path))
        await transport.connect()

        await transport.disconnect()

        proc.stdin.close.assert_called_once()
        proc.terminate.assert_called_once()
        assert transport._proc is None

    @pytest.mark.asyncio
    async def test_disconnect_when_not_connected_is_noop(self, tmp_path):
        # Should not raise even when no process was started.
        transport = StdioTransport(command=["noop"], cwd=str(tmp_path))
        await transport.disconnect()
        assert transport._proc is None

    @pytest.mark.asyncio
    async def test_send_encodes_json_rpc_format(self, monkeypatch, tmp_path):
        _, proc = _patch_subprocess_popen(
            monkeypatch,
            responses=[
                json.dumps({"jsonrpc": "2.0", "id": "abc", "result": {"ok": True}}).encode("utf-8")
                + b"\n"
            ],
        )
        transport = StdioTransport(command=["noop"], cwd=str(tmp_path))
        await transport.connect()

        result = await transport.send("tools/list", {"foo": "bar"})

        # Validate that the written payload is a well-formed JSON-RPC envelope.
        assert proc.stdin.write.called, "stdin.write was never called"
        written = proc.stdin.write.call_args[0][0]
        assert written.endswith(b"\n")
        envelope = json.loads(written.decode("utf-8").rstrip("\n"))

        assert envelope["jsonrpc"] == "2.0"
        assert envelope["method"] == "tools/list"
        assert envelope["params"] == {"foo": "bar"}
        assert isinstance(envelope["id"], str) and len(envelope["id"]) > 0
        proc.stdin.flush.assert_called_once()
        assert result == {"ok": True}

    @pytest.mark.asyncio
    async def test_send_uses_uuid_for_id(self, monkeypatch, tmp_path):
        _, proc = _patch_subprocess_popen(
            monkeypatch,
            responses=[
                json.dumps({"jsonrpc": "2.0", "id": "x", "result": {}}).encode() + b"\n",
                json.dumps({"jsonrpc": "2.0", "id": "x", "result": {}}).encode() + b"\n",
            ],
        )
        transport = StdioTransport(command=["noop"], cwd=str(tmp_path))
        await transport.connect()

        await transport.send("a")
        await transport.send("b")

        id1 = json.loads(proc.stdin.write.call_args_list[0][0][0].decode())["id"]
        id2 = json.loads(proc.stdin.write.call_args_list[1][0][0].decode())["id"]
        # Both IDs are valid UUID-derived strings; they may be 8-char prefixes.
        assert isinstance(id1, str) and id1
        assert isinstance(id2, str) and id2

    @pytest.mark.asyncio
    async def test_read_response_parses_json(self, monkeypatch, tmp_path):
        payload = {"jsonrpc": "2.0", "id": "1", "result": {"value": 42}}
        _, _ = _patch_subprocess_popen(
            monkeypatch,
            responses=[json.dumps(payload).encode("utf-8") + b"\n"],
        )
        transport = StdioTransport(command=["noop"], cwd=str(tmp_path))
        await transport.connect()

        result = await transport.send("ping")
        assert result == {"value": 42}

    @pytest.mark.asyncio
    async def test_read_response_raises_on_empty(self, monkeypatch, tmp_path):
        # No responses queued → readline returns b"" → MCPError.
        _, _ = _patch_subprocess_popen(monkeypatch, responses=[])
        transport = StdioTransport(command=["noop"], cwd=str(tmp_path))
        await transport.connect()

        with pytest.raises(MCPError, match="closed connection"):
            await transport.send("anything")

    @pytest.mark.asyncio
    async def test_send_raises_on_error_response(self, monkeypatch, tmp_path):
        err = {
            "jsonrpc": "2.0",
            "id": "x",
            "error": {"code": -32601, "message": "Method not found"},
        }
        _, _ = _patch_subprocess_popen(
            monkeypatch,
            responses=[json.dumps(err).encode("utf-8") + b"\n"],
        )
        transport = StdioTransport(command=["noop"], cwd=str(tmp_path))
        await transport.connect()

        with pytest.raises(MCPError, match="Method not found"):
            await transport.send("does/not/exist")

    @pytest.mark.asyncio
    async def test_send_error_without_message_field(self, monkeypatch, tmp_path):
        # When ``error`` is present but has no ``message`` key, fall back to
        # the full error object stringified.
        err = {"jsonrpc": "2.0", "id": "x", "error": {"code": -32000}}
        _, _ = _patch_subprocess_popen(
            monkeypatch,
            responses=[json.dumps(err).encode("utf-8") + b"\n"],
        )
        transport = StdioTransport(command=["noop"], cwd=str(tmp_path))
        await transport.connect()

        with pytest.raises(MCPError):
            await transport.send("ping")

    @pytest.mark.asyncio
    async def test_concurrent_serialization(self, monkeypatch, tmp_path):
        """The lock must serialize concurrent send() calls on stdout."""
        # We enqueue 3 responses, one for each request.
        responses = [
            json.dumps({"jsonrpc": "2.0", "id": "1", "result": {"n": 1}}).encode() + b"\n",
            json.dumps({"jsonrpc": "2.0", "id": "2", "result": {"n": 2}}).encode() + b"\n",
            json.dumps({"jsonrpc": "2.0", "id": "3", "result": {"n": 3}}).encode() + b"\n",
        ]
        _, _ = _patch_subprocess_popen(monkeypatch, responses=responses)
        transport = StdioTransport(command=["noop"], cwd=str(tmp_path))
        await transport.connect()

        # Fire 3 requests "simultaneously". Because of the lock, each will
        # complete in order; collected results must be {1, 2, 3}.
        results = await asyncio.gather(
            transport.send("a"),
            transport.send("b"),
            transport.send("c"),
        )
        assert results == [{"n": 1}, {"n": 2}, {"n": 3}]

        # Three write calls, each flushed.
        assert transport._proc.stdin.write.call_count == 3
        assert transport._proc.stdin.flush.call_count == 3


# ── MCPAdapter lifecycle ────────────────────────────────────────────────────


def _stdin_written_messages(proc):
    """Decode every JSON-RPC envelope written to the mock stdin."""
    out = []
    for call in proc.stdin.write.call_args_list:
        payload = call[0][0]
        out.append(json.loads(payload.decode("utf-8").rstrip("\n")))
    return out


class TestMCPAdapter:
    """MCPAdapter high-level lifecycle (initialize/list/call/shutdown)."""

    @pytest.mark.asyncio
    async def test_initialize_returns_server_info(self, monkeypatch, tmp_path):
        init_result = {
            "protocolVersion": "2024-11-05",
            "serverInfo": {"name": "mock-mcp", "version": "1.2.3"},
            "capabilities": {"tools": {"listChanged": True}},
        }
        _, _ = _patch_subprocess_popen(
            monkeypatch,
            responses=[
                json.dumps({"jsonrpc": "2.0", "id": "x", "result": init_result}).encode() + b"\n"
            ],
        )
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        info = await adapter.connect()

        assert isinstance(info, MCPServerInfo)
        assert info.name == "mock-mcp"
        assert info.version == "1.2.3"
        assert info.protocol_version == "2024-11-05"
        assert adapter.is_connected is True
        assert adapter.server_name == "mock-mcp"

    @pytest.mark.asyncio
    async def test_initialize_uses_defaults_for_missing_fields(self, monkeypatch, tmp_path):
        # Empty result → defaults should apply.
        _, _ = _patch_subprocess_popen(
            monkeypatch,
            responses=[json.dumps({"jsonrpc": "2.0", "id": "x", "result": {}}).encode() + b"\n"],
        )
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        info = await adapter.connect()
        assert info.name == "unknown"
        assert info.version == "0.0.0"
        assert info.protocol_version == "2024-11-05"

    @pytest.mark.asyncio
    async def test_list_tools_returns_mcp_tools(self, monkeypatch, tmp_path):
        responses = [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": "x", "version": "0"},
                    },
                }
            ).encode()
            + b"\n",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "2",
                    "result": {
                        "tools": [
                            {
                                "name": "weather",
                                "description": "Get weather",
                                "inputSchema": {"type": "object"},
                            },
                            {"name": "calc", "description": "Calculator"},
                        ],
                    },
                }
            ).encode()
            + b"\n",
        ]
        _, _ = _patch_subprocess_popen(monkeypatch, responses=responses)
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        await adapter.connect()
        tools = await adapter.list_tools()

        assert len(tools) == 2
        assert all(isinstance(t, MCPTool) for t in tools)
        assert tools[0].name == "weather"
        assert tools[0].description == "Get weather"
        assert tools[0].input_schema == {"type": "object"}
        assert tools[1].name == "calc"
        assert tools[1].input_schema == {}  # default

    @pytest.mark.asyncio
    async def test_call_tool_returns_content(self, monkeypatch, tmp_path):
        responses = [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": "x", "version": "0"},
                    },
                }
            ).encode()
            + b"\n",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "2",
                    "result": {
                        "content": [{"type": "text", "text": "sunny"}],
                    },
                }
            ).encode()
            + b"\n",
        ]
        _, proc = _patch_subprocess_popen(monkeypatch, responses=responses)
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        await adapter.connect()
        result = await adapter.call_tool("weather", {"city": "Beijing"})

        # The transport returned {"content": [...]}; call_tool returns the
        # "content" value, or the full result if "content" is missing.
        assert result == [{"type": "text", "text": "sunny"}]

        # Verify the outgoing call_tool envelope contains name + arguments.
        last = _stdin_written_messages(proc)[-1]
        assert last["method"] == "tools/call"
        assert last["params"] == {"name": "weather", "arguments": {"city": "Beijing"}}

    @pytest.mark.asyncio
    async def test_call_tool_falls_back_to_full_result(self, monkeypatch, tmp_path):
        # No "content" key in the result → fall back to the whole result dict.
        responses = [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": "x", "version": "0"},
                    },
                }
            ).encode()
            + b"\n",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "2",
                    "result": {
                        "ok": True,
                        "value": 7,
                    },
                }
            ).encode()
            + b"\n",
        ]
        _, _ = _patch_subprocess_popen(monkeypatch, responses=responses)
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        await adapter.connect()
        result = await adapter.call_tool("calc", {"expr": "1+2*3"})
        assert result == {"ok": True, "value": 7}

    @pytest.mark.asyncio
    async def test_call_tool_without_connect_raises(self, tmp_path):
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        with pytest.raises(MCPError, match="Not connected"):
            await adapter.call_tool("foo", {})

    @pytest.mark.asyncio
    async def test_list_tools_without_connect_raises(self, tmp_path):
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        with pytest.raises(MCPError, match="Not connected"):
            await adapter.list_tools()

    @pytest.mark.asyncio
    async def test_disconnect_clears_state(self, monkeypatch, tmp_path):
        _, proc = _patch_subprocess_popen(
            monkeypatch,
            responses=[
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": "x",
                        "result": {
                            "serverInfo": {"name": "x", "version": "0"},
                            "protocolVersion": "2024-11-05",
                        },
                    }
                ).encode()
                + b"\n"
            ],
        )
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        await adapter.connect()
        assert adapter.is_connected is True

        await adapter.disconnect()
        assert adapter.is_connected is False
        proc.stdin.close.assert_called_once()
        proc.terminate.assert_called_once()

    @pytest.mark.asyncio
    async def test_server_name_property(self, monkeypatch, tmp_path):
        _, _ = _patch_subprocess_popen(
            monkeypatch,
            responses=[
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": "x",
                        "result": {
                            "serverInfo": {"name": "alpha-server", "version": "9.9"},
                            "protocolVersion": "2024-11-05",
                        },
                    }
                ).encode()
                + b"\n"
            ],
        )
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        await adapter.connect()
        assert adapter.server_name == "alpha-server"

    def test_server_name_property_when_not_connected(self):
        adapter = MCPAdapter(server_command=["noop"])
        assert adapter.server_name == ""


# ── Error handling ──────────────────────────────────────────────────────────


class TestMCPErrorHandling:
    """Error propagation across the protocol stack."""

    @pytest.mark.asyncio
    async def test_protocol_error_propagates(self, monkeypatch, tmp_path):
        # Server returns a JSON-RPC ``error`` envelope during list_tools.
        responses = [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": "x", "version": "0"},
                    },
                }
            ).encode()
            + b"\n",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "2",
                    "error": {"code": -32600, "message": "Invalid Request"},
                }
            ).encode()
            + b"\n",
        ]
        _, _ = _patch_subprocess_popen(monkeypatch, responses=responses)
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        await adapter.connect()

        with pytest.raises(MCPError, match="Invalid Request"):
            await adapter.list_tools()

    @pytest.mark.asyncio
    async def test_connection_closed_mid_request(self, monkeypatch, tmp_path):
        # First read succeeds, second read returns b"" (connection closed
        # mid-conversation). The second request should raise MCPError.
        responses = [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": "x", "version": "0"},
                    },
                }
            ).encode()
            + b"\n",
            b"",  # connection closed during tools/list read
        ]
        _, _ = _patch_subprocess_popen(monkeypatch, responses=responses)
        adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
        await adapter.connect()

        with pytest.raises(MCPError, match="closed connection"):
            await adapter.list_tools()

    @pytest.mark.asyncio
    async def test_initialize_network_failure(self, monkeypatch, tmp_path):
        # transport.connect() raising must propagate out of MCPAdapter.connect.
        transport_mock = AsyncMock()
        transport_mock.connect.side_effect = ConnectionError("spawn failed")
        transport_mock.send = AsyncMock()
        transport_mock.disconnect = AsyncMock()

        with patch(
            "gleanchwah.plugin.adapters.mcp_adapter.StdioTransport",
            return_value=transport_mock,
        ):
            adapter = MCPAdapter(server_command=["noop"], cwd=str(tmp_path))
            with pytest.raises(ConnectionError, match="spawn failed"):
                await adapter.connect()
            assert adapter.is_connected is False
            assert adapter.server_name == ""


# ── MCPPluginAdapter ────────────────────────────────────────────────────────


class _MockSkillSystem:
    def __init__(self):
        self.registered: list[dict] = []

    def register_dynamic(self, name, description, handler, category="mcp"):
        self.registered.append(
            {
                "name": name,
                "description": description,
                "handler": handler,
                "category": category,
            }
        )


class _MockCtx:
    def __init__(self, config):
        self.config = config
        self.skill_system = _MockSkillSystem()


class TestMCPPluginAdapter:
    """MCPPluginAdapter plugin entry-point lifecycle."""

    def test_plugin_metadata(self):
        plugin = MCPPluginAdapter()
        assert plugin.name == "mcp-adapter"
        assert plugin.version == "0.5.0"
        assert isinstance(plugin.description, str) and plugin.description
        assert "MCP" in plugin.description

    @pytest.mark.asyncio
    async def test_on_load_registers_dynamic_skills(self, monkeypatch, tmp_path):
        # Two servers, each with two tools. We need 4 responses queued
        # (1 initialize per server, 1 tools/list per server).
        init = {"protocolVersion": "2024-11-05", "serverInfo": {"name": "mock", "version": "0"}}
        tools_a = {
            "tools": [
                {"name": "echo", "description": "Echo back", "inputSchema": {"type": "object"}},
                {"name": "ping", "description": "Ping", "inputSchema": {}},
            ]
        }
        tools_b = {
            "tools": [
                {"name": "calc", "description": "Calculator", "inputSchema": {"type": "object"}},
            ]
        }
        responses = [
            json.dumps({"jsonrpc": "2.0", "id": "1", "result": init}).encode() + b"\n",
            json.dumps({"jsonrpc": "2.0", "id": "2", "result": tools_a}).encode() + b"\n",
            json.dumps({"jsonrpc": "2.0", "id": "3", "result": init}).encode() + b"\n",
            json.dumps({"jsonrpc": "2.0", "id": "4", "result": tools_b}).encode() + b"\n",
        ]
        _, _ = _patch_subprocess_popen(monkeypatch, responses=responses)

        ctx = _MockCtx(
            config={
                "mcp_servers": [
                    {"name": "server-a", "command": ["noop"], "cwd": str(tmp_path)},
                    {"name": "server-b", "command": ["noop"], "cwd": str(tmp_path)},
                ]
            }
        )

        plugin = MCPPluginAdapter()
        await plugin.on_load(ctx)

        # One dynamic skill per tool, namespaced as ``<server>:<tool>``.
        names = sorted(r["name"] for r in ctx.skill_system.registered)
        assert names == ["server-a:echo", "server-a:ping", "server-b:calc"]
        # All skills are registered under the "mcp" category.
        assert {r["category"] for r in ctx.skill_system.registered} == {"mcp"}
        # Plugin keeps adapters for later teardown.
        assert set(plugin._adapters.keys()) == {"server-a", "server-b"}

    @pytest.mark.asyncio
    async def test_on_load_handles_missing_servers_key(self, monkeypatch, tmp_path):
        # Config without "mcp_servers" → no adapters, no skills.
        ctx = _MockCtx(config={})
        plugin = MCPPluginAdapter()
        await plugin.on_load(ctx)
        assert ctx.skill_system.registered == []
        assert plugin._adapters == {}

    @pytest.mark.asyncio
    async def test_on_unload_disconnects_all(self, monkeypatch, tmp_path):
        # Connect two servers, then verify both get disconnected on unload.
        responses = [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": "a", "version": "0"},
                    },
                }
            ).encode()
            + b"\n",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "2",
                    "result": {
                        "tools": [{"name": "noop", "description": ""}],
                    },
                }
            ).encode()
            + b"\n",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "3",
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": "b", "version": "0"},
                    },
                }
            ).encode()
            + b"\n",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "4",
                    "result": {
                        "tools": [{"name": "noop2", "description": ""}],
                    },
                }
            ).encode()
            + b"\n",
        ]
        _, _ = _patch_subprocess_popen(monkeypatch, responses=responses)

        ctx = _MockCtx(
            config={
                "mcp_servers": [
                    {"name": "s1", "command": ["noop"], "cwd": str(tmp_path)},
                    {"name": "s2", "command": ["noop"], "cwd": str(tmp_path)},
                ]
            }
        )
        plugin = MCPPluginAdapter()
        await plugin.on_load(ctx)
        assert len(plugin._adapters) == 2
        # Capture references so we can inspect post-unload state.
        adapter_refs = list(plugin._adapters.values())
        # Before unload: both adapters report connected.
        assert all(a.is_connected for a in adapter_refs)

        await plugin.on_unload(ctx)
        # Registry cleared and the (still-referenced) adapters are no longer
        # marked as connected.
        assert plugin._adapters == {}
        assert all(not a.is_connected for a in adapter_refs)
