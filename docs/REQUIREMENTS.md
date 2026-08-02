# 拾遗（GleanChwah）项目需求档案

> 版本：v0.7.0 → v0.5.0 规划 ｜ 整理日期：2026-07-25
>
> 本档案是项目**需求侧唯一权威依据**，取代并统一以下三处相互冲突的旧文档：
> - `docs/PROJECT_MASTER_DOC.md`（五层融合 19 周路线）
> - `docs/ROADMAP_v0.5.0.md`（多租户云化 10 天路线，已落后于代码）
> - 各评估报告中的零散需求
>
> 需求状态已与实际代码逐条核对（核对基准：`projects/glean-chwah/`）。

---

## 〇、文档统一裁决（本次整理解决的三处冲突）

| 冲突项 | 旧文档矛盾 | 统一裁决 |
|:------|:------|:-----|
| **产品方向** | MASTER_DOC 走「单用户桌面 Agent 框架」；ROADMAP 走「多用户云端企业版」 | **以 MASTER_DOC 为准**：先做透单用户桌面 Agent 框架（PMF），多租户/企业能力作为已就绪的底层预留，v1.0 后再商业化 |
| **包名** | MASTER_DOC 设想用 `glean/`；`pyproject.toml` 与代码实测是 `gleanchwah/` | **以 `gleanchwah/` 为唯一发布包**；`glean/core`（FSM 三件套）合并进 `gleanchwah/core/fsm/`，`glean/` 目录废弃 |
| **路线图** | ROADMAP_v0.5.0 规划的 multi_tenant/enterprise/云端功能，代码中已实现 | 该路线图**作废**；已实现能力降级为「底层预留」，v0.5.0 聚焦真正缺失的核心引擎 |

> **命名红线**：项目中文名「拾遗」、英文名「GleanChwah」、Python 包名 `gleanchwah`、当前版本 `v0.7.0`。
> 旧称 GleanChwah / 拾遗 v0.1.0 / v0.3.0-beta 一律废弃。`ROADMAP_v0.5.0.md` 中"拾遗"表述不再有效。

---

## 一、代码现状（实测，作为需求基准）

### 1.1 规模与结构

| 指标 | 实测值 |
|:------|:------|
| 发布包 | `gleanchwah`（pyproject.toml 声明，`packages.find = ["gleanchwah*"]`） |
| Python 文件 | 142 个 |
| Python 代码 | 26,907 行 |
| 内置技能 | 29 个 |
| 测试文件 | 11 个 |
| 顶层模块 | 16 个（core/data/document/engine/enterprise/learning/multi_tenant/observability/plugin/rag/sandbox/scripts/security/skills/speech/tests/ui_dist） |
| 语法校验 | ✅ 全量通过 |
| 占位代码 | ✅ 0 处 NotImplementedError（评估团指控已清除） |

### 1.2 已实现的 FR（功能真实可用）

| 需求 | 实现位置 | 状态 |
|:------|:------|:----:|
| 多模型路由（Multi-Provider） | `core/agent.py`、`core/models.py` | ✅ |
| 任务编排（Orchestrator，内含 TaskStatus 状态枚举） | `core/orchestrator.py`（738 行） | ✅ |
| 事件总线 / 插件系统 / 技能系统 | `core/event_bus.py`、`plugin/`、`core/skills.py` | ✅ |
| 学习闭环（tracker/evaluator/reflector/crystallizer/loop） | `learning/` | ✅ |
| **Nudge Bridge 硬门控 + 回滚**（FR-09） | `learning/nudge_bridge.py` | ✅ |
| FTS5 + CJK 中文全文搜索 | `data/fts_tokenizer.py`、`rag/fts5_store.py` | ✅ |
| RAG 知识库（embedder/retriever/vector_store） | `rag/` | ✅ |
| 图表生成（matplotlib 过渡后端） | `engine/visualization/chart_generator.py` | ✅ |
| Flint 图表（技能 + Node 桥接形态） | `skills/builtin/flint_chart.py`、`scripts/flint_bridge.js` | ✅ |
| 数据分析引擎（OLAP/预测/异常/质量/SQL生成/报告） | `engine/` | ✅ |
| 安全（JWT/RBAC/Vault/审计/PromptGuard/加固沙箱） | `security/` | ✅ |
| 可观测性（日志/指标/链路/连接池） | `observability/` | ✅ |
| 多租户（用户/组织/隔离/限流/技能市场等） | `multi_tenant/` | ✅ 底层预留 |
| 企业功能（SSO/计费/审计导出/备份/Webhook） | `enterprise/` | ✅ 底层预留 |

### 1.3 已实现的 FR 三件套（独立 `glean/core`，待整合）

| 需求 | 实现位置 | 状态 |
|:------|:------|:----:|
| HostAgent FSM 任务状态机（FR-01） | `glean/core/fsm.py` | ✅ 独立实现，未接入主包 |
| Blackboard Agent 间通信（FR-02） | `glean/core/blackboard.py` | ✅ 独立实现，未接入主包 |
| Puppeteer API/GUI 混合执行（FR-03） | `glean/core/puppeteer.py` | ✅ 独立实现，未接入主包 |

> ⚠️ **关键架构债**：`gleanchwah/core/orchestrator.py` 与 `glean/core/fsm.py` 是两套并存、互不引用的状态机实现。v0.5.0 必须统一为单一权威实现。

### 1.4 未实现的 FR（真实缺口，v0.5.0+ 输入）

| 编号 | 需求 | 设想位置 | 状态 |
|:------|:-----|:------|:----:|
| FR-04 | Chart Engine 语义化图表编译 | `gleanchwah/engine/chart/` | ❌ |
| FR-06 | UIA + 视觉混合控件识别 | `gleanchwah/core/uia/` | ❌ |
| FR-07 | Speculative 多步规划 | `gleanchwah/core/planner/` | ❌ |
| FR-08 | GEP 技能进化引擎（七件套） | `gleanchwah/learning/gep/` | ❌ |
| FR-10 | MCP 扩展协议适配 | `gleanchwah/core/mcp/` | ❌ |
| FR-11 | AppAgent 应用专属知识库 | `gleanchwah/agents/` | ❌ |
| FR-12 | 跨设备状态同步 | `gleanchwah/core/sync/` | ❌ |
| FR-13 | Prompt Kits 私有部署 | `gleanchwah/kits/prompt_kits/` | ❌ |
| FR-14 | Sana 图像生成后端 | `gleanchwah/skills/builtin/sana_gen.py` | ❌ |
| FR-15 | PiP 虚拟桌面隔离 | `desktop/` | ❌ |
| — | UIP 统一生态接口层 | `gleanchwah/core/unified_interface/` | ❌ |
| — | Omi 全量捕获（screen/audio/event） | `gleanchwah/core/capture/` | ❌ |

---

## 二、功能需求（FR）——统一清单

> 状态图例：✅ 已实现 ｜ 🔨 部分/待整合 ｜ ❌ 未实现

| 编号 | 需求 | 优先级 | 来源 | 状态 | 目标版本 |
|:------|:-----|:------:|:-----|:----:|:----:|
| FR-01 | HostAgent FSM 任务状态机 | P0 | UFO² | 🔨 独立实现待整合 | v0.5.0 |
| FR-02 | Blackboard Agent 间通信 | P0 | UFO² | 🔨 独立实现待整合 | v0.5.0 |
| FR-03 | Puppeteer API/GUI 混合执行 | P0 | UFO² | 🔨 独立实现待整合 | v0.5.0 |
| FR-04 | Chart Engine 语义化图表编译 | P0 | Flint | ❌ | v0.5.0 |
| FR-05 | API 鉴权 + 审计 + 加密 | P0 | 评估团 | ✅ | — |
| FR-06 | UIA + 视觉混合控件识别 | P1 | UFO² | ❌ | v0.6.0 |
| FR-07 | Speculative 多步规划 | P1 | UFO² | ❌ | v0.6.0 |
| FR-08 | GEP 技能进化引擎 | P1 | Evolver | ❌ | v0.7.0 |
| FR-09 | Nudge Bridge 硬门控 + 回滚 | P1 | 评估团 | ✅ | — |
| FR-10 | MCP 扩展协议适配 | P1 | Goose | ❌ | v0.6.0 |
| FR-11 | AppAgent 应用专属知识库 | P2 | UFO² | ❌ | v0.7.0 |
| FR-12 | 跨设备状态同步 | P2 | Omi | ❌ | v0.8.0 |
| FR-13 | Prompt Kits 私有部署 | P2 | prompts.chat | ❌ | v0.8.0 |
| FR-14 | Sana 图像生成后端 | P2 | Sana | ❌ | v0.8.0 |
| FR-15 | PiP 虚拟桌面隔离 | P3 | UFO² | ❌ | v0.9.0 |
| FR-16 | UIP 统一生态接口层 | P1 | 统一生态 | ❌ | v0.6.0 |
| FR-17 | Omi 全量捕获 | P2 | Omi | ❌ | v0.8.0 |
| FR-18 | 多租户 + 企业功能 | P3 | 商业化 | ✅ 预留 | v1.0+ |

---

## 三、非功能需求（NFR）

| 编号 | 需求 | 指标 | 现状 |
|:------|:-----|:-----|:-----|
| NFR-01 | 性能 | API 响应 <100ms p95 | 待基准测试 |
| NFR-02 | 安全 | OWASP Top 10 全覆盖；0 高危漏洞 | 模块已就绪，待渗透测试 |
| NFR-03 | 测试覆盖 | 核心模块 ≥80% 行覆盖 | 11 个测试文件，覆盖率待量化 |
| NFR-04 | 许可证 | MIT，上游 7 项目兼容审计 | ✅ COMPATIBILITY.md |
| NFR-05 | 供应链 | SBOM + 依赖锁定 + 漏洞扫描 | ✅ sbom.json + requirements 锁定 |
| NFR-06 | 可观测 | 全链路审计 + FSM 轨迹回放 | 可观测模块就绪，FSM 轨迹待整合 |
| NFR-07 | 跨平台 | Windows 优先，Linux/macOS 兼容 | 桌面 Electron 已具备 |
| NFR-08 | 架构一致性 | 单一权威实现，无并行重复模块 | ⚠️ fsm/orchestrator 双实现待统一 |

---

## 四、质量目标：9.5/10 评分拆解

评估团 v0.7.0 四维总评 **2.0/5.0**（暂不采用·观察期）。目标 v1.0.0 达 **9.5/10**。

| 评估维度 | 权重 | 当前 | 目标 | 关键举措 |
|:------|:----:|:----:|:----:|:-----|
| 技术架构 | 30% | 2.7 | 9.5 | FSM/Puppeteer 整合入主包、Chart Engine 落地、消除双实现、80% 覆盖 |
| 安全合规 | 30% | 1.8 | 9.5 | 安全模块已就绪 → 补 OWASP 渗透测试 + PIA + Nudge 已落地 |
| 产品商业化 | 20% | 1.5 | 9.0 | 1 个 PMF 场景（Chart Agent）+ 3 个真实案例 |
| 社区生态 | 20% | 2.0 | 9.0 | 公开仓库 + 治理 + 100 Stars |

**已清除的评估团指控**：① 零许可证 → 已有 MIT + 兼容审计；② 伪代码占位 → 实测 0 处 NotImplementedError；③ 安全零设计 → security/ 7 模块就绪。

**仍存在的核心差距**：FSM/Blackboard/Puppeteer 独立于主包未整合、Chart Engine 抽象层未实现、UIP 统一接口未实现。

---

*本档案与《开发方案》（DEVELOPMENT_PLAN.md）配套，作为项目需求侧唯一权威依据。*
