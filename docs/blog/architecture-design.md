# 拾遗架构设计 — 融合式 AI Agent 框架的工程实践

> 作者：拾遗团队 · 2026-07-25 · 阅读时间：12 分钟

---

## 0. 我们为什么又造了个轮子？

市面上 Agent 框架已经不少了——LangChain、CrewAI、AutoGen、OpenClaw……但观察下来，每个框架都有明显短板：

- **LangChain** 抽象过度，一个简单的 "调用 LLM" 需要理解 RunnableLambda/Chain/AgentExecutor 五层封装
- **CrewAI** 多 Agent 协作很漂亮，但完全没有任何学习能力——每次重启都是全新大脑
- **AutoGen** 对话流强大，但工程化薄弱，没有插件系统、没有桌面端
- **OpenClaw** 架构扎实，但不提供学习循环和供应链专项能力

**拾遗的答案：融合。** 把 Hermes 的自进化学习循环、OpenClaw 的插件架构、WorkBuddy 的桌面体验，捏成一个整体。

---

## 1. 架构全景

```text
┌─────────────────────────────────────────────────────────────┐
│                   Electron Desktop Shell                     │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌──────────────────┐  │
│  │ 托盘图标 │ │ 开机自启 │ │ 桌面通知 │ │ 自动更新 (GitHub) │  │
│  └─────────┘ └─────────┘ └─────────┘ └──────────────────┘  │
├─────────────────────────────────────────────────────────────┤
│                   React UI (Vite + Tailwind)                 │
│  ┌──────┐ ┌──────┐ ┌───────────┐ ┌──────────┐ ┌─────────┐ │
│  │Dashboard│ │Chat │ │SupplyChain│ │SkillsStore│ │Settings│ │
│  └──────┘ └──────┘ └───────────┘ └──────────┘ └─────────┘ │
├─────────────────────────────────────────────────────────────┤
│                   FastAPI Server (41 endpoints)              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  Middleware: CORS | Auth | Audit | Metrics | Rate Limit│   │
│  └──────────────────────────────────────────────────────┘   │
├─────────────────────────────────────────────────────────────┤
│                      Core Layer                             │
│  ┌──────────┐ ┌────────┐ ┌───────┐ ┌──────────┐          │
│  │UnifiedAgent│ │Memory │ │Skills │ │Orchestrator│          │
│  │  (entry)  │ │(FTS5) │ │(28+) │ │(5 agents)│          │
│  └──────────┘ └────────┘ └───────┘ └──────────┘          │
├─────────────────────────────────────────────────────────────┤
│                   Learning Loop                              │
│  Tracker → Evaluator → Reflector → Crystallizer → Nudge     │
│                         ↑                                    │
│                    NudgeBridge                               │
│                 (hard-gate validation)                       │
├─────────────────────────────────────────────────────────────┤
│                  Security Layer                              │
│  JWT | RBAC | Audit | Sandbox | Prompt Guard | Vault | SBOM │
├─────────────────────────────────────────────────────────────┤
│                   Infrastructure                             │
│  Observability | Connection Pool | Docker | Helm | PyPI     │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. 核心设计决策

### 2.1 为什么是 FTS5 而不是 Pinecone/Weaviate？

**简洁。** 嵌入式部署不需要运维向量数据库。SQLite FTS5 是每个 Python 的解释器自带的，零配置。当用户装了 chromadb 时自动启用向量检索；没有就用 FTS5 全文搜索降级。

```python
# gleanchwah/rag/fts5_store.py — 50 行实现完整搜索
class FTS5Store:
    def search(self, query: str, top_k: int = 5) -> list[Chunk]:
        # MATCH query → SQLite FTS5 → 返回 top_k
        ...
```

### 2.2 为什么学习循环要做硬门控？

市面上 Agent 框架的「自进化」往往直接修改 prompt template——听起来很酷，但实际上是**静默注入风险**。用户不知道系统在什么时候被改了什么。

拾遗的 NudgeBridge 在结晶和激活之间插入了一道**硬门控**：

```text
Crystallizer → 生成候选技能
    ↓
NudgeBridge.gate() → 合法性检查 (name/desc/instructions)
    ↓
├── blocked (危险指令 → 直接拒绝)
├── low_confidence (<0.5 → 用户确认)
└── passed (自动激活)
```

这确保了**没有任何一行 instructions 能在无人知晓的情况下被注入系统**。

### 2.3 为什么是单体 FastAPI 而不是微服务？

拾遗设计目标是「一个人能在本地跑起来」。微服务会带来容器编排、服务发现、分布式事务——这些对于一个桌面端 Agent 框架来说，是过度设计。

但单体不等于耦合。FastAPI 的依赖注入 + middleware 体系已经提供了足够的模块化：

```python
# 审计、认证、指标 —— 都是中间件，不是 if/else
app.add_middleware(AuditMiddleware, audit=_audit_logger)
app.add_middleware(MetricsMiddleware)
app.add_middleware(AuthMiddleware, **_auth_kwargs)
```

---

## 3. 工程化标准

| 标准 | 实现 |
|------|------|
| 测试 | 270 用例，pytest + async，覆盖 P0→P7 七个阶段 |
| 版本管理 | pyproject.toml / README / __init__ / desktop/package.json 统一 0.5.0 |
| 构建 | npm build → embed_ui.py → Python 包内嵌 UI |
| 打包 | electron-builder → NSIS Setup.exe (78MB) |
| CI | 本地 pytest -q 一键检查 |

---

## 4. 教训

1. **先修基地后盖楼。** Phase 1 清理了 5 个 NameError import、统一了版本号——没有这些，后续 6 个 Phase 全是在沙子上建城堡。
2. **测试是唯一的锚。** 从 157→270，每一次 Phase 交付时 `pytest -q` 都是铁律。零回归是最高信心的来源。
3. **硬编码数据是无声的 bug。** anomaly/forecast 端点最初返回的是 demo 数据而非用户输入——直到 Phase 1 才发现修复。

---

> 拾遗的目标不是替代现有框架，而是提供一个**能跑、敢学、安全**的 Agent 基座。
> 后两个词——「敢学」和「安全」——在 Agent 领域是稀缺组合。

下一篇文章：《学习循环实战——从 10 次交互到永久技能》
