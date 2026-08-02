# 拾遗（GleanChwah）开发方案

> 版本：v0.5.0 ｜ 日期：2026-07-25
>
> 与《项目需求档案》（REQUIREMENTS.md）配套，是项目**开发侧唯一权威方案**。
> 本方案基于实际代码现状，聚焦「已实现的整合 + 真实缺失的补齐」，
> 取代已作废的 `ROADMAP_v0.5.0.md`（其规划的多租户/云端功能代码已实现，方向误判）。

---

## 一、总体策略

```text
现状诊断：
  ✅ 已实现 —— 大量（学习闭环/安全/多租户/企业/数据分析/RAG/图表过渡）
  🔨 待整合 —— FSM/Blackboard/Puppeteer 三件套（独立 gleanchwah/core，未接入主包）
  ❌ 真缺失 —— Chart Engine 抽象层、UIP 统一接口、MCP、GEP、UIA、Speculative

v0.5.0 核心命题：
  不再新增平行功能，而是「整合 + 补架构核心」：
  1. 消除双实现 —— 统一状态机（gleanchwah/core → gleanchwah/core/fsm/）
  2. 补架构核心 —— Chart Engine 抽象层 + UIP 统一接口层
  3. 兑现 PMF   —— Chart Agent 端到端场景（评估团最看重的「设计兑现为可用」）
```

**版本目标**：
- **v0.5.0**：整合 + Chart Engine + UIP（架构核心，评分冲 6.5）
- **v0.6.0**：UIA 控件识别 + Speculative 规划 + MCP（自动化核心）
- **v0.7.0**：GEP 自进化引擎 + AppAgent（智能进化核心）
- **v0.8.0**：生态整合（Omi 同步/捕获、Prompt Kits、Sana）
- **v1.0.0**：产品化 + 复评 9.5/10

---

## 二、v0.5.0 开发计划（4 周）

### Phase A：架构整合（第 1 周）—— 消除双实现

| ID | 任务 | 说明 | 验收标准 |
|:------|:-----|:-----|:-----|
| A-01 | FSM 三件套迁移 | `gleanchwah/core/{fsm,blackboard,puppeteer}.py` → `gleanchwah/core/fsm/` | 迁入后可导入，单元测试通过 |
| A-02 | Orchestrator 统一 | `gleanchwah/core/orchestrator.py` 的 TaskStatus 与 `fsm.State` 对齐为单一状态枚举 | 只保留一个权威状态机 |
| A-03 | FSM ↔ Orchestrator 接线 | Orchestrator 调度时驱动 FSM 状态流转，轨迹入 Blackboard | 一次任务执行产生完整 FSM 轨迹 |
| A-04 | 废弃 `glean/` | 迁移完成后删除/归档 `glean/` 目录 | `grep -r "import glean"` 无残留 |
| A-05 | FSM 单元测试 | 状态转换覆盖率 100% | pytest 全绿 |

**目录变更**：
```text
gleanchwah/core/
├── fsm/                    # 🆕 从 gleanchwah/core 迁入并整合
│   ├── __init__.py
│   ├── state_machine.py    # HostAgent FSM（FR-01）
│   ├── blackboard.py       # 黑板通信（FR-02）
│   └── puppeteer.py        # API/GUI 混合执行（FR-03）
├── orchestrator.py         # 🔄 重构为调用 fsm/
└── ...
```

### Phase B：Chart Engine 抽象层（第 2 周）—— 兑现 Flint 底层预留

| ID | 任务 | 说明 | 验收标准 |
|:------|:-----|:-----|:-----|
| B-01 | `engine/chart/abstractions.py` | SemanticType 基类 + ChartBackend 抽象 | 抽象接口定义完整 |
| B-02 | `engine/chart/semantic_types.py` | 70+ 语义类型注册表（注册**类型对象**非字符串） | Quantity/Category/Temporal/Ordinal 等可用 |
| B-03 | `engine/chart/layout_engine.py` | 自动布局推导（cardinality = 字段唯一值数，非 len(data)） | 布局参数计算正确 |
| B-04 | `engine/chart/compiler.py` | ChartCompiler，与 Flint `assembleECharts()` 接口兼容 | 编译输出合法 spec |
| B-05 | `backends/echarts_backend.py` | pyecharts → HTML | 生成可渲染 HTML |
| B-06 | `backends/matplotlib_backend.py` | 复用现有 `visualization/chart_generator.py` 能力 → PNG | 生成 PNG |
| B-07 | `backends/flint_backend.py` | 预留 flint-py 插槽 | 接口占位，文档注明 |
| B-08 | 重构 `flint_chart.py` 技能 | 改为调用 `engine/chart/` 编译器，而非仅 Node 桥接 | 技能走新抽象层 |

> **吸取评估团意见**：① 注册表存类型对象而非字符串；② 补全 TemporalType/OrdinalType；③ cardinality 语义修正。

### Phase C：UIP 统一生态接口层（第 3 周）

| ID | 任务 | 说明 | 验收标准 |
|:------|:-----|:-----|:-----|
| C-01 | `core/unified_interface/adapter_base.py` | IExtensionAdapter 抽象（connect/disconnect/execute/get_capabilities/get_schema） | 接口定义完整 |
| C-02 | `core/unified_interface/adapter_registry.py` | AdapterRegistry 注册中心 | register/get/list_all 可用 |
| C-03 | Flint Adapter | 将 Chart Engine 封装为首个标准 UIP 适配器 | 通过 UIP 调用图表编译 |
| C-04 | UIP 单元测试 | 适配器注册/发现/执行链路 | pytest 全绿 |

### Phase D：PMF 端到端 + 测试补齐（第 4 周）

| ID | 任务 | 说明 | 验收标准 |
|:------|:-----|:-----|:-----|
| D-01 | Chart Agent 端到端 | 「分析销售数据→按地区分组柱状图」全链路：FSM 调度 → 语义推导 → 布局 → 图表输出 | 可录屏演示 |
| D-02 | PMF 场景文档 | `docs/scenarios/001-chart-agent.md` | 文档完整 |
| D-03 | 核心模块覆盖率 | fsm/chart/uip ≥80% 行覆盖 | coverage 报告达标 |
| D-04 | 性能基准 | API <100ms p95 | 基准测试报告 |
| D-05 | 打 tag v0.5.0 | 发布说明 + 复评自测 | Release Notes |

---

## 三、后续版本概要（v0.6.0 - v1.0.0）

### v0.6.0 —— 自动化核心（4 周）
- FR-06 UIA + 视觉混合控件识别（`core/uia/`）
- FR-07 Speculative 多步规划（`core/planner/`）
- FR-10 MCP 扩展协议（`core/mcp/`：protocol/registry/transport）
- FR-16 UIP 补 MCP Adapter

### v0.7.0 —— 智能进化核心（4 周）
- FR-08 GEP 七件套（`learning/gep/`：gene_registry/decomposer/capsule/mutation/selection/fitness/audit）
- 与已实现 Nudge Bridge 闭环对接
- FR-11 AppAgent 框架 + Excel/Chrome 知识库

### v0.8.0 —— 生态整合（4 周）
- FR-12 跨设备同步（`core/sync/` + CRDT）
- FR-17 Omi 全量捕获（`core/capture/`）
- FR-13 Prompt Kits 私有部署
- FR-14 Sana 图像后端
- UIP 补齐 6 大适配器

### v1.0.0 —— 产品化（3 周）
- FR-15 PiP 虚拟桌面隔离
- 官网 + 文档 + 3 个真实案例
- 复评 9.5/10
- 多租户/企业功能（已预留）正式开启商业化

---

## 四、评分演进预测

| 维度 | v0.7.0 | v0.5.0 | v0.6.0 | v0.7.0 | v0.8.0 | v1.0.0 |
|:------|:--:|:--:|:--:|:--:|:--:|:--:|
| 技术架构 | 2.7 | 6.5 | 8.0 | 9.0 | 9.5 | **9.5** |
| 安全合规 | 1.8 | 5.0 | 8.5 | 9.5 | 9.5 | **9.5** |
| 产品商业化 | 1.5 | 3.5 | 4.5 | 5.5 | 7.5 | **9.0** |
| 社区生态 | 2.0 | 4.5 | 5.5 | 6.5 | 8.0 | **9.0** |
| **加权总分** | **2.0** | **4.9** | **6.9** | **8.0** | **8.8** | **9.3+** |

加权公式：技术×0.3 + 安全×0.3 + 产品×0.2 + 社区×0.2

---

## 五、技术选型（维持现状，不盲目更换）

| 组件 | 选型 | 说明 |
|:------|:-----|:-----|
| 语言 | Python 3.12+ | 主包 `gleanchwah` |
| 桌面 | Electron + React + Vite + TailwindCSS | 已具备 |
| 后端 | FastAPI + SSE | 已具备 |
| 数据库 | SQLite WAL（单用户桌面优先） | PostgreSQL 迁移推迟到 v1.0+ 商业化 |
| 向量库 | Chroma | 已具备 |
| 图表后端 | pyecharts + matplotlib（过渡），flint-py（预留插槽） | v0.5.0 落地抽象层 |
| 状态机 | 统一至 `gleanchwah/core/fsm/` | v0.5.0 消除双实现 |
| 部署 | pip + Docker | 云端 K8s 推迟到商业化 |

---

## 六、风险与对策

| 风险 | 等级 | 对策 |
|:------|:----:|:-----|
| FSM 双实现统一引发回归 | 高 | Phase A 先写测试再迁移，保留 orchestrator 兼容层一个版本 |
| Chart Engine 重新推导 Flint 算法偏差 | 中 | 以 `flint_chart.py` 现有行为为基准做回归对比 |
| 范围蔓延（多租户/云端诱惑） | 高 | 严守「单用户桌面优先」，已实现企业能力不删但冻结 |
| UIP 抽象过度设计 | 中 | 先落地 Flint 一个适配器跑通，再泛化 |

---

*本方案与《项目需求档案》（REQUIREMENTS.md）、《统一开发档案》（DEVELOPMENT_ARCHIVE.md）构成项目三位一体权威文档。*
*每次 Phase 完成后更新状态，禁止另立与本方案冲突的新路线图。*
