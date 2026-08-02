"""cross_tool_mcp — 跨工具MCP共享层.

参考竞品 Cline/RooCode 的跨工具共享能力，构建于现有 MCPServerManager 之上:
  1. 工具能力注册: 按能力(capability)而非仅按名称索引工具
  2. 工具组合: 支持链式调用不同MCP服务器的工具
  3. 共享上下文: 跨工具调用间传递上下文数据
  4. 工具推荐: 根据任务描述推荐最佳工具组合
  5. 冲突仲裁: 多个工具提供相同能力时的优先级仲裁
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ToolCapability:
    """工具能力描述."""

    tool_name: str
    server_name: str
    capability: str
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)
    priority: int = 0
    tags: list[str] = field(default_factory=list)

    @property
    def qualified_name(self) -> str:
        return f"{self.server_name}:{self.tool_name}"


@dataclass
class ToolChain:
    """工具链组合."""

    name: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    shared_context_keys: list[str] = field(default_factory=list)

    def add_step(
        self,
        server: str,
        tool: str,
        params: dict[str, Any] | None = None,
        context_mapping: dict[str, str] | None = None,
    ) -> ToolChain:
        self.steps.append(
            {
                "server": server,
                "tool": tool,
                "params": params or {},
                "context_mapping": context_mapping or {},
            }
        )
        return self


@dataclass
class ExecutionContext:
    """跨工具共享的执行上下文."""

    data: dict[str, Any] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def record(self, step: dict[str, Any], result: Any) -> None:
        self.history.append({"step": step, "result": result})


_CAPABILITY_KEYWORDS: dict[str, list[str]] = {
    "read": ["read", "get", "fetch", "list", "show", "view", "query", "search"],
    "write": ["write", "create", "add", "insert", "save", "store", "put", "update"],
    "delete": ["delete", "remove", "drop", "clear", "purge"],
    "transform": ["transform", "convert", "parse", "format", "render", "generate"],
    "analyze": ["analyze", "inspect", "evaluate", "assess", "check", "validate", "audit"],
    "execute": ["execute", "run", "invoke", "call", "trigger", "start"],
    "notify": ["notify", "send", "push", "emit", "broadcast", "publish"],
    "schedule": ["schedule", "cron", "timer", "delay", "wait"],
    "search": ["search", "find", "lookup", "locate", "grep", "scan"],
    "compute": ["compute", "calculate", "eval", "math", "aggregate", "sum"],
}


def _infer_capability(tool_name: str, description: str) -> str:
    """从工具名和描述推断能力类别."""
    text = f"{tool_name} {description}".lower()
    best_cap = "general"
    best_score = 0
    for cap, keywords in _CAPABILITY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > best_score:
            best_score = score
            best_cap = cap
    return best_cap


class CrossToolMCPHub:
    """跨工具MCP共享中枢.

    构建于 MCPServerManager 之上，提供:
    - 按能力索引和发现工具
    - 工具链组合和执行
    - 共享上下文传递
    - 冲突仲裁
    """

    def __init__(self, mcp_manager: Any | None = None) -> None:
        self._mcp_manager = mcp_manager
        self._capabilities: dict[str, list[ToolCapability]] = defaultdict(list)
        self._chains: dict[str, ToolChain] = {}
        self._context = ExecutionContext()

    def register_tool(
        self,
        tool_name: str,
        server_name: str,
        description: str = "",
        capability: str | None = None,
        input_schema: dict[str, Any] | None = None,
        priority: int = 0,
        tags: list[str] | None = None,
    ) -> ToolCapability:
        """注册工具到能力索引."""
        cap = capability or _infer_capability(tool_name, description)
        tc = ToolCapability(
            tool_name=tool_name,
            server_name=server_name,
            capability=cap,
            description=description,
            input_schema=input_schema or {},
            priority=priority,
            tags=tags or [],
        )
        existing = [t for t in self._capabilities[cap] if t.qualified_name == tc.qualified_name]
        if existing:
            self._capabilities[cap].remove(existing[0])
        self._capabilities[cap].append(tc)
        self._capabilities[cap].sort(key=lambda x: x.priority, reverse=True)
        logger.debug("CrossToolMCP: registered %s under capability '%s'", tc.qualified_name, cap)
        return tc

    def auto_register_from_manager(self) -> int:
        """从 MCPServerManager 自动注册所有已连接工具."""
        if not self._mcp_manager:
            return 0
        count = 0
        all_tools = self._mcp_manager.list_all_tools()
        for server_name, tools in all_tools.items():
            for tool in tools:
                self.register_tool(
                    tool_name=tool.name,
                    server_name=server_name,
                    description=tool.description or "",
                    input_schema=tool.input_schema if hasattr(tool, "input_schema") else {},
                )
                count += 1
        logger.info("CrossToolMCP: auto-registered %d tools from %d servers", count, len(all_tools))
        return count

    def find_by_capability(self, capability: str, top_k: int = 5) -> list[ToolCapability]:
        """按能力查找工具，返回优先级排序的Top-K."""
        tools = self._capabilities.get(capability, [])
        return tools[:top_k]

    def find_by_tags(self, tags: list[str]) -> list[ToolCapability]:
        """按标签查找工具."""
        result = []
        for tools in self._capabilities.values():
            for tc in tools:
                if any(tag in tc.tags for tag in tags):
                    result.append(tc)
        return result

    def search_tools(self, query: str) -> list[ToolCapability]:
        """模糊搜索工具."""
        query_lower = query.lower()
        results = []
        for tools in self._capabilities.values():
            for tc in tools:
                text = (
                    f"{tc.tool_name} {tc.description} {tc.capability} {' '.join(tc.tags)}".lower()
                )
                if query_lower in text:
                    results.append(tc)
        return results

    def register_chain(self, chain: ToolChain) -> None:
        """注册工具链."""
        self._chains[chain.name] = chain
        logger.debug(
            "CrossToolMCP: registered chain '%s' with %d steps", chain.name, len(chain.steps)
        )

    async def execute_chain(
        self, chain_name: str, initial_params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """执行工具链，传递共享上下文."""
        chain = self._chains.get(chain_name)
        if not chain:
            return {"error": f"Chain '{chain_name}' not found"}
        if not self._mcp_manager:
            return {"error": "No MCP manager connected"}

        ctx = ExecutionContext()
        if initial_params:
            for k, v in initial_params.items():
                ctx.set(k, v)

        results = []
        for i, step in enumerate(chain.steps):
            params = dict(step.get("params", {}))

            for ctx_key, param_key in step.get("context_mapping", {}).items():
                if ctx_key in ctx.data:
                    params[param_key] = ctx.get(ctx_key)

            try:
                result = await self._mcp_manager.call(step["server"], step["tool"], params)
                ctx.record(step, result)
                results.append({"step": i, "success": True, "result": result})

                if isinstance(result, dict):
                    for key in chain.shared_context_keys:
                        if key in result:
                            ctx.set(key, result[key])
            except Exception as e:
                ctx.record(step, str(e))
                results.append({"step": i, "success": False, "error": str(e)})
                logger.warning("CrossToolMCP: chain '%s' step %d failed: %s", chain_name, i, e)

        return {"results": results, "context": ctx.data}

    def recommend_tools(self, task_description: str, top_k: int = 3) -> list[list[ToolCapability]]:
        """根据任务描述推荐工具组合."""
        task_lower = task_description.lower()
        recommended_groups: list[list[ToolCapability]] = []

        for cap, keywords in _CAPABILITY_KEYWORDS.items():
            if any(kw in task_lower for kw in keywords):
                tools = self.find_by_capability(cap, top_k)
                if tools:
                    recommended_groups.append(tools)

        return recommended_groups

    def get_capabilities_summary(self) -> dict[str, int]:
        """返回各能力类别的工具数量."""
        return {cap: len(tools) for cap, tools in self._capabilities.items()}

    def resolve_conflict(self, capability: str) -> ToolCapability | None:
        """仲裁同一能力的多个工具，返回最高优先级的."""
        tools = self._capabilities.get(capability, [])
        return tools[0] if tools else None
