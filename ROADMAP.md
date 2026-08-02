# 路线图 (Roadmap)

> 拾遗 (GleanChwah) 公开路线图 — 2026–2027
> 最后更新：2026-07-29（v0.9.1 发布后）

## 当前版本：v0.9.1（2026-07-29）

> **主题：评测问题全闭环 + 项目板块深化打磨**

已完成：

- ✅ 核心引擎（UnifiedAgent / Memory / Skills / Orchestrator）
- ✅ 学习循环（5 阶段闭环）
- ✅ 分析引擎（OLAP / SQL / Forecast / Anomaly / Chart / Report）
- ✅ RAG 知识库（KB / Embedder / Retriever / Vector Store）
- ✅ 安全体系（JWT / RBAC / 审计 / 沙箱）
- ✅ 桌面后端（FastAPI 聚合入口 `gleanchwah/api.py`）+ Electron UI（18 个 React 组件）
- ✅ 版本号统一：pyproject / git tag / commit message 三处一致（v0.9.0）
- ✅ 12 个 LLM Provider（新增 Anthropic Claude / Google Gemini）
- ✅ Docker API 镜像（`Dockerfile.api`）与性能基准（`benchmarks/run.py`）
- ✅ 可观测性适配层（LangFuse / Phoenix）与 SDK 便捷入口
- ✅ 测试归档治理、社区运营指南、贡献者增长指南

## 🎯 下一里程碑：v1.0.0（2026 Q4 末）

> **主题：生产就绪与生态成熟** — 首个「生产就绪」版本

### 核心交付

| 模块 | 内容 | 优先级 |
|------|------|:---:|
| **CI/CD 完整化** | Gitee + GitHub 双仓库测试通过、自动发布 Release | 🔴 P0 |
| **文档覆盖率 100%** | 每个公开 API 都有文档 + 示例 | 🔴 P0 |
| **测试覆盖率 ≥ 90%** | 当前已具备 1,346 个测试，补齐覆盖缺口 | 🔴 P0 |
| **性能基准制度化** | `benchmarks/run.py` 纳入 CI，季度基线 | 🟠 P1 |
| **社区运营启动** | GitHub Discussions、微信群/QQ 群、Office Hours | 🟠 P1 |
| **可观测性深度集成** | LangFuse/Phoenix 生产环境验证 | 🟠 P1 |
| **云端托管版 MVP** | 基于 `Dockerfile.api` + 多租户隔离的 SaaS 雏形 | 🟠 P1 |
| **移动端 App MVP** | React Native / PWA 版对话 + 看板 | 🟡 P2 |

## 已废弃 / 已完成里程碑

| 版本 | 发布日期 | 主题 | 状态 |
|:---:|:---:|------|:---:|
| v0.1.0 | 2025-Q4 | MVP（基础 Agent + Chat UI）| ✅ |
| v0.2.0 | 2026-Q1 | 学习循环 + 插件系统 | ✅ |
| v0.3.0 | 2026-Q2 | 桌面端 + Electron UI | ✅ |
| v0.7.0 | 2026-07-25 | 企业级安全 + 多租户 | ✅ |
| v0.8.0 | 2026-07-29 | P0-P3 评测问题全闭环 | ✅ |
| v0.9.0 | 2026-07-29 | 全板块深化打磨 | ✅ |

## 路线图调整原则

1. **透明更新**：每个季度在 Gitee Issue 用 `[roadmap]` 标签公布调整
2. **社区投票**：P1+ 级别的功能调整会发起社区投票（GitHub Discussions）
3. **延期通知**：如果某个里程碑无法按时完成，必须在截止日前 14 天公告
4. **生态优先**：当内部需求与生态建设冲突时，优先生态（除非涉及安全）

## 反馈渠道

- 💬 **Gitee Issue**：[提交建议](https://gitee.com/koko0200/glean-chwah/issues/new?labels=roadmap)
- 📧 **邮件**：koko0200@163.com（主题加 `[Roadmap]` 前缀）

---

*下次评审：2026-08-15*
