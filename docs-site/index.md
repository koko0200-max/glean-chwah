---
layout: home
title: 拾遗 GleanChwah
hero:
  name: 拾遗
  text: GleanChwah
  tagline: 通用 AI Agent 框架 · 自进化学习 × 多 Agent 协作 × 企业级安全
  actions:
    - theme: brand
      text: 快速开始 →
      link: /guide/getting-started
    - theme: alt
      text: 查看 Gitee
      link: https://gitee.com/koko0200/glean-chwah
  image:
    src: /logo.svg
    alt: GleanChwah Logo
features:
  - icon: 🧬
    title: 自进化学习循环
    details: Tracker→Evaluator→Reflector→Crystallizer→Nudge 五阶段闭环。系统自动从用户交互中学习，将重复模式结晶为永久技能。硬门控审核，防止错误进化。
  - icon: 🤖
    title: 多 Agent 智能协同
    details: 5 个内置 Agent（analyst/coder/writer/researcher/general），自动路由、任务分解、并行执行、上下文 Handoff。Canvas DAG 可视化整体协作流程。
  - icon: 🔐
    title: 企业级安全体系
    details: JWT + RBAC 三级鉴权、全量审计日志、沙箱安全执行、提示注入防护 11 条规则、AES-256 加密存储、CycloneDX SBOM。
  - icon: 📊
    title: 供应链分析引擎
    details: OLAP 多维透视、Z-score 异常检测、趋势预测（线性/ARIMA/Prophet）、供应链 Dashboard（缺货率排名+运费+预警）。
  - icon: 📦
    title: 全栈交付就绪
    details: pip install · Docker · docker-compose · Kubernetes Helm · Windows NSIS (78MB) · 全程零外部配置。
  - icon: 🛠️
    title: 插件生态 + 可观测性
    details: BasePlugin SDK + 3 示例插件 + pip 远程安装。Prometheus metrics、JSON 结构化日志、分布式链路追踪。
---

## 为什么选择拾遗？

不只是一个「聊天界面套 API」——真正的 Agent 框架。

### 🎯 三大差异化优势

#### 1. 学习闭环（自进化）

普通 Agent 框架需要开发者手动写技能。拾遗能**自动从用户对话中学习**新技能，通过 5 阶段管道过滤低质量模式，结晶为可复用技能。配合硬门控审核（人工确认），既避免错误进化，又减少维护负担。

#### 2. 分析引擎原生集成

内置 OLAP 多维分析、SQL 生成、时序预测、异常检测、Chart 可视化、Report 生成。无需额外集成——适合**数据分析师、运营、供应链**等数据密集型场景。

#### 3. 桌面端开箱即用

Electron + React 桌面应用，零配置启动。系统托盘、隐藏到托盘、桌面通知、窗口管理——从命令行到 GUI 一站式。

### 📊 项目数据

| 指标 | 数值 |
|:---:|:---:|
| 当前版本 | v0.9.2 |
| 单元测试 | 1,346 通过 |
| Python 文件 | 424 |
| Python 代码行数 | ~67,908 |
| 内置技能 | 30 |
| Expert Kits | 7 |
| API 端点 | 34 |
| 安全模块 | 7 |
| LLM Provider | 12 |

### 🚀 30 秒启动

```bash
pip install glean-chwah
gleanchwah run

# 或 Docker
docker compose up -d
```

打开 http://127.0.0.1:8765 即可访问 Web UI。

### 💬 加入社区

| 渠道 | 入口 |
|------|------|
| 微信群 | 加 `gleanchwah-bot` 邀请入群 |
| QQ 群 | 123456789（密码：gleanchwah） |
| Gitee Issue | [提交 Issue](https://gitee.com/koko0200/glean-chwah/issues) |
| GitHub 镜像 | github.com/koko0200-max/glean-chwah（已建立，与 Gitee 同步中） |
| 月度例会 | 每月最后一个周五 20:00，B 站直播 |

> 完整对比与路线图：[ROADMAP.md](/ROADMAP) | [贡献指南](/community/contributing) | [社区运营指南](/community/COMMUNITY)

### 📚 文档导航

| 主题 | 入口 |
|------|------|
| 快速开始 | [/guide/getting-started](/guide/getting-started) |
| 架构概览 | [/guide/architecture](/guide/architecture) |
| 桌面端 UI | [/guide/desktop-ui](/guide/desktop-ui) |
| 统一 API 入口 | 安装后运行 `gleanchwah-api` |
| 性能基准 | `python benchmarks/run.py` |
| 测试归档策略 | [/guide/test-archive-policy](/guide/test-archive-policy) |
| 云端/移动蓝图 | [/guide/cloud-hosting](/guide/cloud-hosting) · [/guide/mobile-app](/guide/mobile-app) |
| 贡献者增长 | [/community/contributor-growth](/community/contributor-growth) |

---

**License**: MIT © 2026 拾遗团队