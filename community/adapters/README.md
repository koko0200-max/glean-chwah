# 社区适配器 / Community Adapters

> 社区贡献的适配器目录。适配器是拾遗连接外部世界的"桥"——MCP 服务、多渠道消息、第三方 API。

## 适配器是什么

拾遗的适配器分两类：

| 类型 | 作用 | 参考 |
|:-----|:-----|:-----|
| **MCP 适配器** | 把外部 MCP 服务挂载为框架可用工具 | OpenClaw 插件体系、Firecrawl MCP |
| **多渠道适配器** | 把 Agent 接入企微/飞书/钉钉/邮件等消息渠道 | `gleanchwah/channels/`（已含企微+飞书+事件桥） |

## 目录结构

```
community/adapters/
├── README.md                  ← 本文件
├── mcp/
│   └── <your-mcp-adapter>/
│       ├── README.md          ← 适配器说明
│       ├── mcp.json           ← MCP 服务配置片段
│       └── wrapper.py         ← 可选封装
└── channels/
    └── <your-channel>/
        ├── README.md
        └── adapter.py
```

## MCP 适配器贡献

MCP（Model Context Protocol）是 Anthropic 开放的工具协议。拾遗通过 `plugin/` 层挂载 MCP 服务，进程隔离调用。

### mcp.json 片段示例

```json
{
  "mcpServers": {
    "your-service": {
      "command": "npx",
      "args": ["-y", "@your/mcp-server"],
      "env": { "API_KEY": "..." }
    }
  }
}
```

贡献流程：
1. 在 `community/adapters/mcp/<name>/` 下放 README + mcp.json 片段
2. README 说明：服务能力、所需凭证、调用示例、许可
3. 提 PR，标题 `feat(adapter): add mcp <name>`
4. 维护者复核：是否进程隔离、凭证是否走 env（不入库）、许可合规

## 多渠道适配器贡献

参考已实现的 `gleanchwah/channels/`（企微/飞书/事件桥）。新渠道（钉钉/邮件/Slack）遵循同样接口：

```python
class ChannelAdapter:
    async def send(self, target: str, message: str) -> bool: ...
    async def receive(self) -> list[Message]: ...
```

## 许可红线

- **AGPL 项目**（Firecrawl、MiroFish）**禁止代码级移植**，只能 MCP 进程隔离调用。
- 适配器本体须 MIT 兼容；被适配的外部服务许可由贡献者声明。
- 详见 [docs/OPEN_SOURCE_LICENSE_GUIDE.md](../../docs/OPEN_SOURCE_LICENSE_GUIDE.md)。

## good-first-issue

- 为某 MCP 服务写 README 模板（如 firecrawl/tavily/brave-search）
- 贡献一个钉钉渠道适配器（参考飞书实现）
- 补充某适配器的调用示例
