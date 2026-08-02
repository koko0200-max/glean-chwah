# 上游许可证兼容性审计 (License Compatibility Audit)

> 拾遗 (GleanChwah) v0.7.0 ｜ 审计日期：2026-07-25
>
> 本项目以 MIT 协议发布。以下为所有借鉴/集成/参考的上游开源项目的许可证兼容性审计。

---

## 一、上游项目许可证矩阵

| # | 项目 | 仓库 | 许可证 | 用途 | 兼容性 |
|:--|:-----|:-----|:------:|:-----|:------:|
| 1 | UFO² AgentOS | github.com/microsoft/UFO | **MIT** | 架构借鉴（HostAgent/AppAgent/Puppeteer） | ✅ 兼容 |
| 2 | Evolver | github.com/EvoMap/evolver | **Apache-2.0** | GEP 进化算法思路借鉴 | ✅ 兼容 |
| 3 | Goose | github.com/block/goose | **Apache-2.0** | MCP 扩展协议参考 | ✅ 兼容 |
| 4 | Omi | github.com/BasedHardware/omi | **MIT** | 跨设备同步/记忆捕获思路 | ✅ 兼容 |
| 5 | Sana | github.com/NVlabs/Sana | **NVIDIA License** | 图像生成后端（API 调用） | ⚠️ 需注意 |
| 6 | prompts.chat | github.com/f/prompts.chat | **CC0-1.0** | Prompt 模板数据 | ✅ 兼容 |
| 7 | flint-chart | npm: flint-chart | **MIT** | 图表编译（Node bridge 调用） | ✅ 兼容 |

---

## 二、逐项目分析

### 1. UFO² AgentOS（MIT）

- **借鉴方式**：架构思路重新推导（非代码复制）。HostAgent FSM、AppAgent、Puppeteer 混合执行、Blackboard 通信等概念均由本团队用 Python 独立实现。
- **合规要点**：MIT 允许自由使用/修改/分发，仅需保留版权声明。思路借鉴无需声明，但我们在 README 和文档中主动致谢。
- **结论**：✅ 完全兼容

### 2. Evolver（Apache-2.0）

- **借鉴方式**：GEP（Gene Evolution Protocol）算法思路重新实现。Gene Registry / Capsule / Mutation / Selection 机制独立编写。
- **合规要点**：Apache-2.0 与 MIT 兼容（Apache-2.0 代码可并入 MIT 项目）。需注意专利授权条款（Apache-2.0 附带专利授权，对项目有利）。
- **结论**：✅ 完全兼容

### 3. Goose（Apache-2.0）

- **借鉴方式**：MCP（Model Context Protocol）扩展协议参考。本项目的 UIP（Unified Interface Protocol）是独立设计，与 MCP 保持互操作而非复制。
- **合规要点**：同 Apache-2.0 分析。
- **结论**：✅ 完全兼容

### 4. Omi（MIT）

- **借鉴方式**：跨设备同步与记忆捕获理念借鉴，代码独立实现。
- **结论**：✅ 完全兼容

### 5. Sana（NVIDIA License）

- **集成方式**：仅通过 HTTP API 调用 Sana 服务（云端/自部署），不分发 Sana 模型权重或代码。
- **合规要点**：NVIDIA 模型许可证对权重分发有限制。拾遗仅作为 API 客户端调用，不嵌入模型文件。
- **风险**：⚠️ 低——API 调用模式规避了权重分发限制。部署文档需明确告知用户 Sana 的许可限制。
- **结论**：⚠️ 兼容（API 调用模式下）

### 6. prompts.chat（CC0-1.0）

- **借鉴方式**：Prompt 模板数据参考。CC0 为公共领域贡献，无任何限制。
- **结论**：✅ 完全兼容

### 7. flint-chart（MIT）

- **集成方式**：通过 Node.js bridge 子进程调用 npm 包 `flint-chart`，不 vendoring 其源码。
- **结论**：✅ 完全兼容

---

## 三、兼容性结论

| 风险等级 | 项目 | 处理措施 |
|:------:|:-----|:-----|
| 🔴 高风险 | 无 | — |
| 🟡 中风险 | Sana | 仅 API 调用，不分发权重；部署文档声明许可限制 |
| 🟢 低风险 | UFO²/Evolver/Goose/Omi/prompts.chat/flint-chart | 思路借鉴 + 独立实现；保留致谢 |

**总结论**：拾遗以 MIT 协议发布与全部上游项目兼容。唯一需注意 Sana 的 NVIDIA 许可证——通过 API 调用模式规避权重分发风险。

---

## 四、NOTICE 致谢清单

本项目感谢以下开源项目的设计启发：

- Microsoft UFO² (MIT) — 桌面 AgentOS 架构
- Evolver (Apache-2.0) — 基因进化协议
- Goose (Apache-2.0) — MCP 扩展生态
- Omi (MIT) — 全量记忆捕获
- Sana (NVIDIA License) — 高效图像生成
- prompts.chat (CC0) — 提示词工程

---

*审计人：拾遗开发团队 ｜ 下次复审：v1.0.0 发布前*
