# 拾遗 (GleanChwah) · 全景介绍

> **通用 AI Agent 框架 —— 双环自进化 × 分析引擎 × 顶级桌面体验**
>
> 本文档基于 **v0.5.0 最新实码** 生成（2026-07-27 顶级交付总攻后），所有数字均经 `git ls-files` + 实盘核验，取代 README 中已滞后的统计。

---

## 1. 一句话定位

拾遗 (GleanChwah) 是一个**可自进化**的通用 AI Agent 框架：它在每次交互中自动"觅食"经验、在沙箱里"结晶"成可复用技能、再把验证过的改进**合并回滚**到主代码库（双环自进化）。框架内置分析引擎（OLAP / 时序预测 / 异常检测 / 自然语言 SQL / 可视化）、RAG 知识库、插件系统、29 个内置技能与 7 套专家套件，并提供一套**达到顶级标准**的桌面应用（Electron + React + FastAPI）。

| 项 | 值 |
|:---|:---|
| 包名 / 版本 | `gleanchwah` · **0.5.0** |
| 许可证 | MIT © 2026 |
| Python | 3.12+（Windows / macOS / Linux） |
| 测试 | **839 用例（832 passed / 7 skipped）/ 57 文件**，0 failed |
| REST 路由 | **48 个**（见 `docs/openapi.json`） |
| 桌面组件 | **15 个** + `ui/` 设计原语层 |
| 覆盖率门禁 | CI 强制 ≥ 60%（实测 66%） |

---

## 2. 为什么是"顶级交付"

本轮（2026-07-27）对全项目发起顶级交付总攻，覆盖**底层代码 → 逻辑 → 功能 → 美工 → 渲染 → 布局 → 交互 → 标准**八个维度，关键成果：

| 维度 | 成果 | 提交 |
|:---|:---|:---|
| 桌面美工/布局/交互 | 7 个遗留组件统一到 CSS 变量令牌 + `primitives` 原语层，暗色模式不再破版，加入骨架屏、错峰入场、磁吸按钮、玻璃拟态 | `94fe28d` |
| 工程标准 | 引入覆盖率门禁（quality-gate.yml，`--cov-fail-under=60`）；全量测试 **822→832 passed**（839 总用例）绿灯 | `15c138a` / `c34abe4` |
| 底层代码 | 拆分 `engine/olap`、`engine/forecasting` 巨型 `__init__`，加固 `security`/`plugin` 包 API（re-export 向后兼容） | `c34abe4` |
| 文档与标准 | 文档三件套（架构图 / API 速查 / 用户手册）+ 启用 `mkdocs` 站点 + 修复 `Dockerfile` 静默吞错 + 清理根目录噪声 | `d642b8b` |
| 早前基础 | 顶级 UX 设计系统、PyInstaller 冻结运行时、签名密钥接入 CI、专家团审计 | `15c138a`… |

**验证结论**：全量测试 **839 collected（832 passed / 7 skipped）/ 0 failed**；`mkdocs build --strict` 通过；桌面 `npm run build` 通过（1549 模块，dist JS 262.76 kB / gzip 77.62 kB）；推送全程 **ff-only 快进、零强推**。

---

## 3. 双环自进化架构

框架的核心差异点是**双环学习 / 进化**，而非单条 5 阶段学习管道。

```mermaid
flowchart TB
    subgraph L0["L0 · 觅食 Forage (learning/forage)"]
        F1[交互轨迹采集]
        F2[价值评估 Evaluator]
        F3[反思提炼 Reflector]
    end
    subgraph L1["L1 · 沙箱结晶 (learning + gep)"]
        C1[Crystallizer 生成技能]
        C2[Synthesizer 合成]
        C3[Sandbox 隔离验证]
        C4[GEP 内环 EvolutionAudit]
    end
    subgraph L2["L2 · 合并回滚 (LineageAudit 外环)"]
        M1[Draft PR 提案]
        M2[合并 / 回滚]
        M3[LineageAudit 谱系审计]
    end

    F1 --> F2 --> F3 --> C1
    C1 --> C2 --> C3
    C3 --> C4
    C4 --> M1
    M1 --> M2
    M2 --> M3
    M3 -.反馈.-> F1
```

- **L0 觅食**：`learning/forage/` 采集交互轨迹，`Evaluator` 判定是否值得学，`Reflector` 提炼可复用模式。
- **L1 沙箱结晶**：`Crystallizer` 把模式固化为技能，`Synthesizer` 合成，`Sandbox` 隔离验证；内环 `GEP (EvolutionAudit)` 做微观进化。
- **L2 合并回滚**：外环 `LineageAudit`（由 `EvolutionAudit` 重命名以避免与内环冲突）起草 PR、合并或回滚，并维护完整谱系审计。

> 注：旧文档所述的"5 阶段管道（Tracker→Evaluator→Reflector→Crystallizer→Nudge）"是单环视角，现已演进为上述**双环**结构。

---

## 4. 技术栈与分层

```mermaid
flowchart LR
    subgraph Desktop["桌面层 (Electron 33 + React 18 + Vite 5 + Tailwind 3)"]
        UI[15 组件 + ui/ 原语层]
        E[Electron 壳: 托盘/单例/通知]
    end
    subgraph API["服务层 (FastAPI, 48 路由 :8765)"]
        A[api.py]
        AU[auth.py]
    end
    subgraph Core["引擎层 (gleanchwah/)"]
        AG[核心: UnifiedAgent / Memory / Skills / Orchestrator]
        LO[学习循环: forage + gep + crystallizer]
        EN[分析引擎: olap/forecasting/anomaly/quality/sql_gen/visualization]
        RAG[RAG: kb_manager / embedder / retriever / vector_store / fts5_store]
        DOC[文档流水线: parser / loader / post-processor]
        SB[安全沙箱: safe_subprocess / hardened_sandbox]
        PL[插件: sdk / installer / event_bus]
        SEC[安全: rbac / jwt / prompt_guard / audit / secrets / vault]
    end

    Desktop --> API --> Core
```

**桌面技术栈**：Electron 33.4 · React 18.3 · Vite 5.4 · Tailwind 3.4 · TypeScript 5.6 · Zustand · electron-builder 25 · FastAPI 桥接。

---

## 5. 核心能力模块（实测结构）

| 模块 | 真实子模块（`gleanchwah/`） | 状态 |
|:---|:---|:---|
| **核心引擎** | `core/`（Agent / Memory / Skills / Orchestrator / FSM / planner / uia） | ✅ 稳定 |
| **学习循环** | `learning/`（forage / gep / crystallizer / evaluator / reflector / nudge / tracker / loop / synthesizer / self_tuner / metrics） | ✅ 双环 |
| **分析引擎** | `engine/`（olap / forecasting / anomaly / quality / sql_gen / visualization / report_generator） | ✅ 100% |
| **RAG 知识库** | `rag/`（kb_manager / embedder / retriever / vector_store / fts5_store / hypergraph / rerank / splitter / evaluation） | ✅ 混合检索 |
| **文档流水线** | `document/`（parser / loader / post-processor） | ✅ 100% |
| **安全沙箱** | `sandbox/`（子进程隔离执行） | ✅ 100% |
| **插件系统** | `plugin/`（sdk / installer / event_bus）→ discover→load→activate→deactivate→uninstall + 市场 pip 安装 | ✅ 90% |
| **内置技能** | `skills/builtin/`（29 个）+ `skills/crystallized/`（结晶产出） | ✅ 100% |
| **安全模块** | `security/`（rbac / jwt / prompt_guard / audit / secrets / vault / safe_subprocess / hardened_sandbox） | ✅ 加固 |
| **专家套件** | `skills/kits/`（7 套：developer / data_analyst / doc_engineer / ops / pm / operator / supply_chain） | ✅ 100% |
| **企业 / 多租户 / 可观测** | `enterprise/` `multi_tenant/` `observability/` | 🔨 WIP |

---

## 6. 桌面体验（顶级标准）

本次总攻把桌面从"能用"提升到"顶级"：

- **统一设计系统**：`desktop/ui/src/components/ui/primitives.tsx` 作为单一事实源，导出 `Card / Panel / SectionTitle / Button / IconButton / Input / Textarea / Select / Badge / EmptyState / Skeleton / Spinner`，全部消费 CSS 变量令牌（`--bg-surface` / `--text-primary` / `--accent` 等）。
- **主题无关**：`light / dark / system` 三态切换（`ThemeToggle.tsx` + 防 FOUC 内联脚本），任意组件不再硬编码 `bg-indigo-*` / 内联 hex。
- **渲染与交互**：玻璃拟态（`.glass`）、磁吸按钮（`.magnetic`）、错峰入场（`fade-up` keyframes）、渐变标题（`.text-gradient`）。
- **性能**：长列表（技能网格 `SkillsStore`、活动流 `AgentActivity`）改用 `react-window` 虚拟列表（60fps）；有界列表使用骨架屏（`Skeleton`）避免布局抖动。
- **无障碍**：`role="button"` / `tabIndex` / `onKeyDown(Enter/Space)` / `aria-live` / `aria-label` 已贯穿主要组件（符合 WCAG 2.1 AA 方向）。
- **响应式**：主区块 `hidden xl:block`，窄屏经抽屉（`ArtifactsPanel` 接受 `onClose`）访问产物。

组件清单（15）：`AgentActivity / AgentPanel / ArtifactsPanel / ChatPanel / Dashboard / DocumentViewer / ErrorBoundary / KnowledgeBase / OrchestratorDAG / Settings / Sidebar / SkillsStore / SupplyChainDashboard / ThemeToggle / Toast`。

---

## 7. 工程标准

| 标准 | 落实 | 验证 |
|:---|:---|:---|
| 测试 | 839 用例（832 passed / 7 skipped）/ 57 文件，隔离 venv 运行 | 0 failed |
| 覆盖率门禁 | `quality-gate.yml` 强制 `--cov-fail-under=60` | 实测 66% |
| 文档站点 | `mkdocs.yml`（material 主题）+ `docs/index.md` | `mkdocs build --strict` 通过 |
| 容器安全 | 修复 `Dockerfile` 两处 `|| true` 静默吞错 | CI 暴露真实失败 |
| 提交规范 | Conventional Commits（`docs/` `refactor/` `feat/` `fix/` `style/` `test/` `chore/`） | 全程遵循 |
| 推送纪律 | `fetch → 无分歧 → commit → push`（ff-only，绝不强推） | 本次 `c34abe4→d642b8b` |
| 仓库整洁 | 根目录 8 份 docx + `project_structure_output.txt` + `index.html` 归档至 `docs/archive/` | 根噪声消除 |

---

## 8. 交付物清单（本轮文档三件套）

| 文件 | 内容 |
|:---|:---|
| `docs/overview.md` | 本文档 —— 全景介绍（最新实码） |
| `docs/architecture.md` | 4 张 Mermaid 图：分层 / 外环闭环 / 引擎层 / 设计要点 |
| `docs/api.md` | 48 路由按 12 类速查 |
| `docs/openapi.json` | 从运行时 `openapi()` 自动导出（48 路径，权威模式） |
| `docs/user-guide.md` | 终端用户手册：安装 / 启动 / 界面 / 技能 / Agent / 知识库 / 学习循环 / 插件 / 引擎 / 故障排查 |
| `docs/index.md` + `mkdocs.yml` | 文档站点首页 + 导航配置 |

本地预览文档站：

```bash
pip install -e .[docs]
mkdocs serve   # http://127.0.0.1:8000
```

---

## 9. 快速开始

```bash
# 1. 克隆
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah

# 2. Python 包
pip install -e .
cp .env.example .env          # 填 GLEANCHWAH_LLM_API_KEY 等

# 3. CLI 对话
gleanchwah run

# 4. 桌面（双终端）
python desktop/server/api.py        # 后端 :8765
cd desktop/ui && npm install && npm run dev   # 前端 :5173

# 5. Docker
docker-compose up -d
curl http://127.0.0.1:8765/api/health

# 6. 测试
pytest gleanchwah/tests/ -v
```

REST 端点按 12 类分组（完整见 `docs/api.md`）：健康 / 认证 / 对话 / 技能套件 / Agent / RAG 文档 / 引擎 / 学习 / 插件 / 编排 / 市场 / 配置管理 / 依赖安装 / 通用。

---

## 10. 数据总表（最新实测）

| 指标 | 值 | 来源 |
|:---|:---|:---|
| 版本 | 0.5.0 | `pyproject.toml` |
| 测试用例 | **839**（57 文件，832 passed / 7 skipped） | `pytest --collect-only` + junit 实测 |
| 测试结论 | 0 failed | 全量运行 |
| 覆盖率门禁 | ≥ 60%（实测 66%） | `quality-gate.yml` |
| REST 路由 | **48** | `docs/openapi.json` |
| 桌面组件 | **15** + `ui/` 原语层 | `desktop/ui/src/components/` |
| 引擎子模块 | 7 | `gleanchwah/engine/` |
| 安全子模块 | 8 | `gleanchwah/security/` |
| RAG 子模块 | 10 | `gleanchwah/rag/` |
| 内置技能 | 29 | `gleanchwah/skills/builtin/` |
| 专家套件 | 7 | `skills/kits/` |
| 架构 | 双环（L0 觅食 / L1 沙箱结晶 / L2 合并回滚） | `learning/` |

---

## 11. 路线图与后续

- ✅ 已完成：核心引擎、分析引擎、RAG、文档流水线、沙箱、插件、29 技能、7 套件、双环学习、顶级桌面 UI、文档站点、PyInstaller 冻结、签名 CI。
- 🔨 进行中：企业功能（SSO / 审计 / 计费）、多租户（RLS 隔离）、可观测性（Metrics / Tracing）的真实场景验证。
- 📋 待办：Electron 生产打包（NSIS / AppImage / dmg）落地；更多真实 LLM 集成测试（当前大量用例基于 Mock）。

---

<p align="center"><b>拾遗 (GleanChwah) — 可自进化的通用 AI Agent 框架，v0.5.0</b></p>
