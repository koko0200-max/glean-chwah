# 拾遗社区 / GleanChwah Community

> 拾遗的社区生态入口——贡献技能、适配器、MCP 服务，与框架共同进化。

## 为什么加入

拾遗定位"单一框架覆盖组合能力"（对标 UFO²/LangGraph/LobsterAI/Dify/WorkBuddy/OpenClaw 等，详见《拾遗社区生态建设调研与复刻方案》）。框架内核已稳定（v0.5.0，~1042 项测试 0 失败），**真正的差异化来自社区贡献的技能、适配器与 MCP 服务**——这正是 Hugging Face / Dify / LangChain 等顶级社区验证过的飞轮：生态越开放，框架越强。

## 三种贡献方式

| 方式 | 目录 | 适合谁 | 入口 |
|:-----|:-----|:------|:-----|
| 🧩 **技能 (Skill)** | `community/skills/` | 领域专家、 Prompt 工程师 | [skills/README.md](skills/README.md) |
| 🔌 **适配器 (Adapter)** | `community/adapters/` | 集成开发者 | [adapters/README.md](adapters/README.md) |
| 🛠️ **MCP 服务** | 见 `plugin/` + MCP 配置 | 工具提供方 | [CONTRIBUTING.md](../CONTRIBUTING.md#mcp-服务贡献) |

## 新手入门

1. **5 分钟跑起来** → [docs/quickstart.md](../docs/quickstart.md)
2. **了解架构** → [README.md](../README.md)
3. **贡献流程** → [CONTRIBUTING.md](../CONTRIBUTING.md)
4. **找入门好题** → 在 Gitee Issue 搜索 `good-first-issue` 标签

## 沟通渠道

- **Issue（缺陷/需求）**：https://gitee.com/koko0200/chwah/issues
- **PR（代码/技能/适配器）**：向 `master` 分支提交，遵循 [conventional commits](../docs/CONVENTIONAL_COMMITS.md)
- **讨论区**：Gitee Issue 标注 `discussion` 标签（Discord/QQ 群待社区规模起来后开通）

## 许可红线

- 框架本体 **MIT**，所有社区贡献须兼容 MIT（避免 AGPL/GPL 代码直接入库）。
- AGPL 项目（如 Firecrawl、MiroFish）只能以 **MCP 进程隔离调用**方式接入，禁止代码级移植。
- 详见 [docs/OPEN_SOURCE_LICENSE_GUIDE.md](../docs/OPEN_SOURCE_LICENSE_GUIDE.md)。

## 治理原则

- **复刻"模式"而非"数字"**：学习顶级社区的开放机制，不盲目追求 star 数。
- **严守 MIT 纯净**：每项贡献许可合规复核。
- **技能/适配器先于代码**：优先扩展点（plugin/adapters/Skills/Kit/MCP），不改内核。
