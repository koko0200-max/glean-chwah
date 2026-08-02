"""MCP Server Manager — multi-server discovery, connection, and tool registry.

Addresses the v0.5.0 evaluation report gap: "技能生态 36 vs 13,000+"
by making it trivial to connect external MCP servers to GleanChwah.

Usage::

    mgr = MCPServerManager()
    mgr.discover()           # scan community/mcp-servers/*.json
    await mgr.connect_all()  # connect to all discovered servers
    tools = mgr.list_all_tools()
    await mgr.call("git", "git_status", {"repo_path": "."})
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .adapters.mcp_adapter import MCPAdapter, MCPError, MCPTool

logger = logging.getLogger(__name__)


@dataclass
class MCPServerConfig:
    """Configuration loaded from a community/mcp-servers/*.json file."""

    name: str
    description: str = ""
    command: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    category: str = "mcp-server"
    tags: list[str] = field(default_factory=list)
    source_file: str = ""

    @classmethod
    def from_json(cls, path: Path) -> MCPServerConfig:
        raw = json.loads(path.read_text(encoding="utf-8"))
        cmd = raw.get("command", [])
        if isinstance(cmd, str):
            cmd = [cmd]
        return cls(
            name=raw.get("name", path.stem),
            description=raw.get("description", ""),
            command=cmd,
            env=raw.get("env", {}),
            category=raw.get("category", "mcp-server"),
            tags=raw.get("tags", []),
            source_file=str(path),
        )


@dataclass
class MCPServerStatus:
    """Live status of one connected MCP server."""

    config: MCPServerConfig
    connected: bool = False
    tool_count: int = 0
    tools: list[MCPTool] = field(default_factory=list)
    error: str = ""


class MCPServerManager:
    """Discovers, connects, and manages multiple MCP servers."""

    def __init__(self, discovery_root: Path | None = None) -> None:
        self._discovery_root = discovery_root or Path(__file__).parents[2] / "community/mcp-servers"
        self._configs: dict[str, MCPServerConfig] = {}
        self._adapters: dict[str, MCPAdapter] = {}
        self._status: dict[str, MCPServerStatus] = {}
        self._tools_cache: dict[str, list[MCPTool]] = {}
        # DegradationGuard for MCP subsystem
        from gleanchwah.observability.degradation import DegradationGuard, degradation_manager

        self._guard = DegradationGuard("mcp", timeout_s=10, max_errors=3, cooldown_s=30)
        degradation_manager.register(self._guard)

    def discover(self, root: Path | None = None) -> list[MCPServerConfig]:
        root = root or self._discovery_root
        if not root.exists():
            logger.info("MCP discovery root not found: %s", root)
            return []
        new_configs: list[MCPServerConfig] = []
        for fpath in sorted(root.glob("*.json")):
            cfg = MCPServerConfig.from_json(fpath)
            self._configs[cfg.name] = cfg
            if cfg.name not in self._status:
                self._status[cfg.name] = MCPServerStatus(config=cfg)
            new_configs.append(cfg)
        logger.info("Discovered %d MCP server configs from %s", len(new_configs), root)
        return new_configs

    async def connect(self, name: str) -> MCPServerStatus:
        if name not in self._configs:
            raise MCPError(f"Unknown MCP server: {name}")
        cfg = self._configs[name]
        st = self._status.setdefault(name, MCPServerStatus(config=cfg))
        try:
            # NOTE: MCPAdapter does not (yet) support custom env vars;
            # cfg.env is parsed for forward-compatibility but ignored here.
            if cfg.env:
                logger.warning(
                    "MCP server '%s': env overrides are not supported by MCPAdapter and were ignored",
                    name,
                )
            adapter = MCPAdapter(server_command=cfg.command)
            await adapter.connect()
            self._adapters[name] = adapter
            st.connected = True
            tools = await adapter.list_tools()
            st.tool_count = len(tools)
            st.tools = tools
            self._tools_cache[name] = tools
            st.error = ""
            logger.info("MCP server '%s' connected (%d tools)", name, len(tools))
        except Exception as exc:
            st.connected = False
            st.error = str(exc)
            logger.error("MCP server '%s' connection failed: %s", name, exc)
        return st

    async def connect_all(self) -> dict[str, MCPServerStatus]:
        if not self._configs:
            self.discover()
        tasks = {name: asyncio.create_task(self.connect(name)) for name in self._configs}
        results: dict[str, MCPServerStatus] = {}
        for name, task in tasks.items():
            try:
                results[name] = await task
            except Exception as exc:
                logger.error("Unexpected error connecting '%s': %s", name, exc)
                results[name] = MCPServerStatus(
                    config=self._configs[name],
                    error=str(exc),
                )
        return results

    async def call(self, server: str, tool: str, params: dict[str, Any] | None = None) -> Any:
        if server not in self._adapters:
            raise MCPError(f"MCP server not connected: {server}")
        result, ok = await self._guard.call(self._adapters[server].call_tool, tool, params or {})
        if not ok or result is None:
            raise MCPError(f"MCP call failed (subsystem degraded): {server}/{tool}")
        return result

    def list_all_tools(self) -> dict[str, list[MCPTool]]:
        return dict(self._tools_cache)

    def search_tools(self, keyword: str) -> dict[str, list[MCPTool]]:
        results: dict[str, list[MCPTool]] = {}
        kw = keyword.lower()
        for name, tools in self._tools_cache.items():
            hits = [t for t in tools if kw in t.name.lower() or kw in t.description.lower()]
            if hits:
                results[name] = hits
        return results

    @property
    def servers(self) -> dict[str, MCPServerConfig]:
        return dict(self._configs)

    @property
    def status(self) -> dict[str, MCPServerStatus]:
        return dict(self._status)

    @property
    def total_tools(self) -> int:
        return sum(len(tools) for tools in self._tools_cache.values())

    async def shutdown(self) -> None:
        for name, adapter in list(self._adapters.items()):
            try:
                await adapter.disconnect()
                logger.info("MCP server '%s' shut down", name)
            except Exception as exc:
                logger.warning("Error shutting down '%s': %s", name, exc)
        self._adapters.clear()
        self._tools_cache.clear()
        for st in self._status.values():
            st.connected = False
            st.tool_count = 0
            st.tools = []
