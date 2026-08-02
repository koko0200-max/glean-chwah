# 什么是拾遗？

> 通用 AI Agent 框架 — 不只是「聊天界面套 API」

## 一句话定义

**拾遗（GleanChwah）** 是一个开源 Python 框架，让开发者构建具有**自进化学习能力**的 AI Agent，集成多 Agent 协作、企业级安全和数据分析引擎，开箱即用。

## 设计哲学

### 1. 学习优于配置

普通 Agent 框架需要开发者手动编写每个技能。拾遗通过**学习循环**自动从用户对话中归纳可复用模式，结晶为新技能。配置 → 学习 → 自适应。

### 2. 分析引擎原生集成

拾遗不是 LLM Wrapper。内置 OLAP、SQL 生成、时序预测、异常检测、可视化、报告生成。适合**数据密集型业务**（供应链、运营、金融分析）。

### 3. 工程化优先

- 🔐 JWT + RBAC 三级鉴权
- 📊 Prometheus 指标导出
- 📝 结构化日志
- 🧪 354+ 单元测试
- 🐳 Docker / Kubernetes Helm
- 🖥️ Electron 桌面应用

## 与同类项目的差异

| 维度 | LangChain / LlamaIndex | AutoGen / CrewAI | **拾遗 (GleanChwah)** |
|:---:|:---:|:---:|:---:|
| 核心定位 | LLM 编排库 | 多 Agent 框架 | **通用 Agent 框架** |
| 学习闭环 | ❌ 无 | ❌ 无 | ✅ **5 阶段自进化** |
| 内置分析引擎 | ⚠️ 需集成 | ❌ 无 | ✅ OLAP/SQL/预测/异常 |
| 桌面端 | ❌ 无 | ❌ 无 | ✅ Electron + React |
| 多租户 / RBAC | ❌ 无 | ❌ 无 | ✅ 内置 |
| 安全审计 | ⚠️ 基础 | ⚠️ 基础 | ✅ CycloneDX SBOM |
| 中文支持 | ⚠️ 部分 | ❌ 无 | ✅ **中文优先** |
| 文档完备度 | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐⭐ |

## 适用场景

### ✅ 推荐使用

- 🏭 **数据分析平台**：供应链、运营、销售分析
- 🏢 **企业 AI 助手**：多租户、权限管理、审计合规
- 🤖 **垂直行业 Agent**：金融、医疗、教育的专用 Agent
- 🛠️ **自动化工作流**：跨多个系统协调任务

### ⚠️ 不推荐使用

- ❌ 简单的 RAG 应用（用 LlamaIndex 更轻量）
- ❌ 多 Agent 对话模拟（用 AutoGen 更专注）
- ❌ 仅做 LLM 链路（用 LangChain 更灵活）

## 技术栈

| 层 | 技术 |
|---|------|
| 核心 | Python 3.12+ · asyncio · dataclasses |
| LLM | DeepSeek / OpenAI / 任意 OpenAI 兼容 |
| 数据 | SQLite · ChromaDB · pandas · numpy |
| 后端 | FastAPI · Uvicorn · Pydantic |
| 前端 | React 18 · Vite · TailwindCSS · Zustand |
| 桌面 | Electron 33 · IPC |
| 部署 | Docker · Kubernetes Helm · NSIS |

## 路线图

- 🎯 **v0.5**（2026 Q3 末）：Examples Cookbook + 插件注册表 + 对外文档站
- 🎯 **v0.6**（2026 Q4 末）：多模态技能 + 企业级 RBAC + MCP 协议
- 🎯 **v1.0**（2027 Q1 末）：生产就绪 + 100+ 社区插件 + 认证课程

详见 [ROADMAP.md](/community/roadmap)。

## 下一步

- 🚀 [快速开始](/guide/getting-started) — 5 分钟跑通
- 🏗️ [架构概览](/guide/architecture) — 理解核心组件
- 📚 [核心概念](/guide/core-concepts) — 关键术语
- 💡 [Examples](https://gitee.com/koko0200/glean-chwah/tree/master/examples) — 20 个可运行示例