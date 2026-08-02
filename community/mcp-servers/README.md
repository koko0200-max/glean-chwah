# MCP Server Directory

预配置的 MCP (Model Context Protocol) 服务器连接目录。

MCP 是 Anthropic 提出的 AI 工具互操作标准协议。GleanChwah 已内置 MCP 适配器，可连接任意 MCP Server。

## 可用服务器

| 服务器 | 描述 | 传输方式 |
|--------|------|---------|
| filesystem | 文件系统操作（读写/搜索/监控） | stdio |
| web-search | 网页搜索（Google/Bing/DuckDuckGo） | stdio |
| database | 数据库查询（MySQL/PostgreSQL/SQLite） | stdio |
| git | Git 版本控制操作 | stdio |
| http-fetch | HTTP 请求和网页抓取 | stdio |

## 连接方式

```python
from gleanchwah.plugin.adapters.mcp_adapter import MCPAdapter

adapter = MCPAdapter(server_command=["python", "-m", "mcp_filesystem"])
tools = await adapter.list_tools()
```
