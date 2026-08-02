# 拾遗 (GleanChwah)

> **通用 AI Agent 框架 — 融合 Hermes 学习循环 × OpenClaw 工程架构 × WorkBuddy 桌面体验**

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12+-blue?style=flat-square&logo=python" alt="Python">
  <img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="MIT">
  <img src="https://img.shields.io/badge/version-0.9.2-blue?style=flat-square" alt="Version">
  <img src="https://img.shields.io/badge/tests-2122_passed-success?style=flat-square" alt="Tests">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square" alt="PRs">
  <img src="https://img.shields.io/badge/platform-Win_|_Mac_|_Lin-lightgrey?style=flat-square" alt="Platform">
</p>

<p align="center">
  <b><code>pip install -e .</code> ｜ <code>gleanchwah run</code> ｜ <code>cd desktop && npm start</code></b>
</p>

---

## 与其他 AI Agent 框架对比

| 特性 | **拾遗** | Claude Code | Cursor | Trae | AutoClaw | OpenWorker |
|:-----|:--------:|:-----------:|:------:|:----:|:--------:|:----------:|
| 开源协议 | ✅ MIT | ❌ 闭源 | ❌ 闭源 | ❌ 闭源 | ✅ Apache | ✅ MIT |
| 自进化学习循环 | ✅ L0→L3 | ❌ | ❌ | ❌ | ✅ | ❌ |
| 多模型支持 | ✅ 12+ Provider | ❌ 仅 Anthropic | ✅ | ✅ | ✅ | ✅ |
| 技能包管理 | ✅ opkg-style | ❌ | ✅ 插件 | ✅ | ✅ | ✅ 25+ |
| 文件式记忆 | ✅ SOUL/USER/MEMORY | ✅ CLAUDE.md | ❌ | ❌ | ❌ | ❌ |
| 桌面端 | ✅ Electron | ✅ CLI | ✅ | ✅ | ✅ | ❌ |
| 中文优化 | ✅ 原生 | ❌ | ❌ | ✅ | ✅ | ❌ |
| 免费使用 | ✅ 智谱AI 2000万Token | $20/月 | $20/月 | 免费 | 自部署 | 自部署 |
| Docker 部署 | ✅ 一键 | ❌ | ❌ | ❌ | ✅ | ✅ |
| 多租户 | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |

---

## 项目状态

| 模块 | 行数 | 文件数 | 完成度 |
|:------|:-----|:------|:------|
| **核心引擎** (UnifiedAgent / Memory / Skills / Orchestrator) | ~5,400 | 24 | ✅ 95% |
| **学习循环** (Tracker → Evaluator → Reflector → Crystallizer → Nudge) | ~3,300 | 21 | ✅ 90% |
| **分析引擎** (OLAP / SQL / Forecast / Anomaly / Chart / Report) | ~2,200 | 15 | ✅ 100% |
| **RAG 知识库** (KB Manager / Embedder / Retriever / Vector Store) | ~1,300 | 10 | ✅ 100% |
| **文档流水线** (Parser / Loader / Post-Processor) | ~680 | 5 | ✅ 100% |
| **安全沙箱** (子进程隔离代码执行) | ~50 | 2 | ✅ 100% |
| **插件系统** (生命周期 + 远程安装 + 安全审计) | ~1,600 | 10 | ✅ 90% |
| **内置技能** (29 个技能模块 + 7 Expert Kits) | ~3,200 | 33 | ✅ 100% |
| **桌面后端** (FastAPI 52 个 REST 端点) | ~1,370 | 3 | ✅ 100% |
| **桌面 UI** (React + Vite + Tailwind 14 组件) | ~3,350 | 19 | ✅ 80% |
| **Electron 壳** (系统托盘 / 隐藏 / 通知 / 单例) | ~430 | 3 | 🔨 60% |
| **企业功能** (SSO / 审计 / 计费 / Webhook) | ~970 | 6 | 🔨 WIP |
| **多租户架构** (用户系统 / 组织隔离 / RLS) | ~2,000 | 11 | 🔨 WIP |
| **安全模块** (RBAC / JWT / 沙箱加固 / Prompt 防护) | ~1,200 | 9 | 🔨 WIP |
| **可观测性** (Metrics / Tracing / Health) | ~550 | 5 | 🔨 WIP |
| **测试套件** (955 用例 / 58 文件) | ~9,000 | 41 | ✅ 100% |
| | | | |
| **总计** | **~36,000** | **224** | **Beta** |

---

## 架构

```
┌──────────────────────────────────────────────────────────────────┐
│                    🖥️ Desktop (Electron)                         │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐ │
│  │ Sidebar  │ │Dashboard │ │  Chat    │ │ AgentActivity │ │
│  │  (导航)  │ │ (监控)   │ │  (对话)  │ │ (Agent活动)  │ │
│  ├──────────┤ ├──────────┤ ├──────────┤ ├──────────────┤ │
│  │Knowledge │ │Document  │ │ Skills   │ │  Settings    │ │
│  │  Base    │ │ Viewer   │ │ Store    │ │              │ │
│  └──────────┘ └──────────┘ └──────────┘ └──────────────┘ │
├──────────────── Vite Dev (:5173) / 生产构建 ────────────────┤
│                   🚀 FastAPI Backend (:8765)                   │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────────────┐    ┌────────────────────────────┐  │
│  │   UnifiedAgent       │    │   🔄 LearningLoop         │  │
│  │  ┌────────────────┐  │    │  Tracker → Evaluator      │  │
│  │  │ ModelFactory   │  │    │    → Reflector           │  │
│  │  │ (多Provider)   │  │    │    → Crystallizer       │  │
│  │  ├────────────────┤  │    │    → Nudge (用户确认)    │  │
│  │  │ UnifiedMemory  │  │    └────────────────────────────┘  │
│  │  │ (FTS5 + Vec)  │  │                                   │
│  │  ├────────────────┤  │    ┌────────────────────────────┐  │
│  │  │ SkillSystem    │  │    │    📊 Analysis Engine     │  │
│  │  │ (DB 持久化)   │  │    │ OLAP / SQL / Forecast    │  │
│  │  ├────────────────┤  │    │ Anomaly / Chart / Report  │  │
│  │  │ AgentManager   │  │    └────────────────────────────┘  │
│  │  ├────────────────┤  │                                   │
│  │  │ Orchestrator   │  │    ┌────────────────────────────┐  │
│  │  │ (多Agent路由)  │  │    │   🔌 Plugin System       │  │
│  │  ├────────────────┤  │    │ discover → load → activate │  │
│  │  │   EventBus     │  │    │ + install/uninstall       │  │
│  │  └────────────────┘  │    │ + Marketplace (PyPI远程)    │  │
│  └──────────────────────┘    └────────────────────────────┘  │
│                                                              │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  🧩 29 Built-in Skills  │  📚 7 Expert Kits          │  │
│  │  🏖️ Sandbox Executor   │  🔍 RAG + Document Pipeline │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                              │
│  📂 ~/.gleanchwah/ (data / memories / documents / logs / plugins) │
└──────────────────────────────────────────────────────────────────┘
```

---

## 快速开始

```bash
# 1. 克隆仓库
git clone https://gitee.com/koko0200/glean-chwah.git
cd gleanchwah

# 2. 安装 Python 依赖
pip install -e .

# 3. 配置 API Key
cp .env.example .env
# 编辑 .env，填入你的 LLM API Key (变量需加 GLEANCHWAH_ 前缀):
#   GLEANCHWAH_LLM_PROVIDER=deepseek
#   GLEANCHWAH_LLM_API_KEY=sk-xxxxxxxx

# 4. CLI 对话模式
gleanchwah run

# 5. 基础依赖安装（markdown 等轻量依赖）
gleanchwah install-deps basic

# 6. 重型依赖（torch/chromadb，体量较大 500MB+）
gleanchwah install-deps heavy

# 7. 桌面模式（双终端）
# 终端 1: 后端 API
python desktop/server/api.py

# 终端 2: 前端 UI
cd desktop/ui
npm install
npm run dev
# 浏览器打开 http://127.0.0.1:5173

# 8. 运行测试
pytest gleanchwah/tests/ -v
```

> 可用依赖分组: `basic` / `rag`(chromadb+sentence-transformers+rank-bm25) / `ml`(torch) / `vector`(chromadb) / `heavy`(ml+vector) / `doc`(mineru) / `forecaster` / `all`

---

## 学习循环

每次 Agent 交互自动经历 **5 阶段管道**:

```
用户输入 → Agent.run()
              │
              ▼
    ┌─────────────────┐
    │ 1. Tracker      │  记录完整交互轨迹 (工具链/复杂度/模式)
    │    (轨迹记录)    │  → SQLite 持久化
    └────────┬────────┘
             ▼
    ┌─────────────────┐
    │ 2. Evaluator    │  LLM/规则评估: 这条轨迹值不值得学?
    │    (价值评估)    │  输出: new_skill / refine / ignore
    └────────┬────────┘
             ▼
    ┌─────────────────┐
    │ 3. Reflector    │  提取可复用技能指令/流程/参数
    │    (反思提炼)    │  从成功模式中归纳技能模板
    └────────┬────────┘
             ▼
    ┌─────────────────┐
    │ 4. Crystallizer │  生成 SKILL.md 并灌入技能系统
    │    (技能结晶)    │  技能生命周期: 发现 → 活跃 → 陈旧 → 归档
    └────────┬────────┘
             ▼
    ┌─────────────────┐
    │ 5. Nudge        │  向用户推送: "学到一个新技能, 要吗?"
    │    (用户确认)    │  接受 → 保留 / 拒绝 → 丢弃 / 修改 → 编辑
    └─────────────────┘
```

---

## API 端点清单 (52 个)

### 核心
| 端点 | 方法 | 说明 |
|:-----|:-----|:-----|
| `/api/health` | GET | 健康检查 + 技能数 + 内存统计 |
| `/api/chat` | POST | 对话 (query → LLM → 工具 → 回复) |
| `/api/config` | GET/PUT | 读取/更新配置 (持久化到 `~/.gleanchwah/config.json`) |

### Agent 管理
| 端点 | 方法 | 说明 |
|:-----|:-----|:-----|
| `/api/agents` | GET | 列出 Agent |
| `/api/agents` | POST | 创建 Agent |
| `/api/agents/{id}` | DELETE | 删除 Agent |
| `/api/agents/{id}/switch` | POST | 切换当前 Agent |
| `/api/agents/activity` | GET | Agent 活动时间线 |

### 技能 & 套件 & 插件
| 端点 | 方法 | 说明 |
|:-----|:-----|:-----|
| `/api/skills` | GET | 列出技能 (支持 category 过滤) |
| `/api/kits` | GET | 列出 Expert Kits |
| `/api/kits/{name}/apply` | POST | 应用套件 |
| `/api/plugins` | GET | 已安装插件 |
| `/api/plugins/{name}/load` | POST | 加载插件 |
| `/api/plugins/{name}/activate` | POST | 激活插件 |
| `/api/plugins/{name}/deactivate` | POST | 停用插件 |
| `/api/plugins/{name}` | DELETE | 卸载插件 |
| `/api/plugins/available` | GET | 插件市场 (PyPI 搜索) |
| `/api/plugins/install` | POST | 远程安装插件 |

### 学习循环
| 端点 | 方法 | 说明 |
|:-----|:-----|:-----|
| `/api/learning/traces` | GET | 最近交互轨迹 |
| `/api/learning/pending` | GET | 待用户确认的技能 |
| `/api/learning/accept/{name}` | POST | 接受技能提案 |
| `/api/learning/reject/{name}` | POST | 拒绝技能提案 |
| `/api/memory/search` | GET | 搜索记忆 (FTS5 + 向量) |
| `/api/memory/stats` | GET | 记忆统计 (总/L1/L2/L3) |

### 分析引擎
| 端点 | 方法 | 说明 |
|:-----|:-----|:-----|
| `/api/engine/olap` | POST | 多维分析聚合 |
| `/api/engine/sql` | POST | 自然语言转 SQL |
| `/api/engine/forecast` | POST | 时序预测 (ARIMA) |
| `/api/engine/anomaly` | POST | 异常检测 |
| `/api/engine/quality` | GET | 数据质量报告 |

> ⚠️ **NL→SQL 能力边界**：`/api/engine/sql`（自然语言转 SQL）在**未配置有效 LLM API Key** 时，仅走模板兜底（如 `SELECT * FROM sales LIMIT 100`），会**忽略查询语义**。真实语义解析依赖已配置 `GLEANCHWAH_LLM_API_KEY` 的 DeepSeek / OpenAI 等模型；部署"开箱即用"前务必注入该环境变量，否则 NL→SQL 不可用。

**OLAP API 示例：**

```bash
# Drill 操作 - 按城市聚合销售额
curl -X POST http://127.0.0.1:8765/api/engine/olap \
  -H "Content-Type: application/json" \
  -d '{
    "data": [["Beijing", 2025, 1200], ["Shanghai", 2025, 1500]],
    "data_columns": ["city", "year", "sales"],
    "measure": "sales",
    "rows": ["city"],
    "agg": "sum"
  }'

# Pivot 操作 - 行×列交叉分析
curl -X POST http://127.0.0.1:8765/api/engine/olap \
  -H "Content-Type: application/json" \
  -d '{
    "data": [["Beijing", "Q1", 100], ["Shanghai", "Q1", 200]],
    "data_columns": ["city", "quarter", "sales"],
    "measure": "sales",
    "rows": ["city"],
    "columns": ["quarter"],
    "operation": "pivot"
  }'
```

**OLAP 请求参数：**
- `data`：二维数组，每行是一条数据记录
- `data_columns`：列名列表，与 data 每行位置对应
- `measure`：要聚合的度量字段名
- `rows`：行维度字段列表
- `columns`：列维度字段列表（pivot 操作必填）
- `filters`：过滤条件字典（可选）
- `agg`：聚合函数 `sum`/`avg`/`count`/`min`/`max`（默认 `avg`）
- `operation`：操作类型 `drill`/`pivot`/`slice`/`rank`（默认 `drill`）

### 文档 & RAG 知识库
| 端点 | 方法 | 说明 |
|:-----|:-----|:-----|
| `/api/document/parse` | POST | 解析文档 (PDF/DOCX/PPTX/XLSX) |
| `/api/document/extract` | POST | 提取结构化数据 |
| `/api/rag/kbs` | GET | 列出知识库 |
| `/api/rag/kbs` | POST | 创建知识库 |
| `/api/rag/kbs/{name}` | DELETE | 删除知识库 |
| `/api/rag/add` | POST | 添加文档到知识库 |
| `/api/rag/search` | POST | 知识库搜索 (混合检索) |

### 编排 & 系统
| 端点 | 方法 | 说明 |
|:-----|:-----|:-----|
| `/api/orchestrate` | POST | 多 Agent 编排执行 |
| `/api/orchestrate/route` | GET | 查看路由规则 |
| `/api/install-deps` | POST | 按需安装依赖组 |
| `/api/install-deps/status` | GET | 依赖安装状态 |

---

## 内置技能 (29 个)

| 类别 | 技能 | 说明 |
|:-----|:-----|:-----|
| **通用** | `calculator`, `weather`, `translate`, `web_search` | 计算/天气/翻译/搜索 |
| **开发** | `api_call`, `code_execution`, `db_query`, `regex_tool`, `browser_automation`, `json_yaml_editor` | API/代码/数据库/正则/浏览器/JSON |
| **文档** | `doc_processing`, `pdf_processing`, `markdown_render`, `knowledge_base`, `notes` | 文档/PDF/MD/知识库/笔记 |
| **数据** | `data_table`, `log_analyzer`, `chart_gen` | 表格/日志/图表 |
| **文件** | `file_operations`, `file_format_convert`, `compress_tool` | 文件操作/格式转换/压缩 |
| **通信** | `email`, `calendar`, `scheduled_tasks` | 邮件/日历/定时任务 |
| **系统** | `system_info`, `network_diag` | 系统信息/网络诊断 |
| **安全** | `password_manager` | 加密凭据管理 |
| **多媒体** | `image_processing`, `flint_chart` | 图像处理/Flint 图表 |

---

## Expert Kits 专家套件 (7 个)

| 套件 | 技能数 | 适用角色 |
|:-----|:-------|:---------|
| `developer` | 7 | 全栈开发 (代码生成/审查/调试/Git) |
| `data_analyst` | 7 | 数据分析 (SQL/统计/可视化/报告) |
| `doc_engineer` | 6 | 技术文档 (MD/API 文档/图表) |
| `ops` | 7 | DevOps (部署/容器/监控/CI/CD) |
| `pm` | 7 | 产品 (PRD/路线图/用户故事) |
| `operator` | 7 | 运维 (调度/告警/同步/合规) |
| `supply_chain` | 7 | 供应链 (库存/供应商/订单/物流) |

---

## 插件系统

```
~/.gleanchwah/plugins/               ← 用户安装的插件
├── my-plugin/
│   ├── plugin.json                 ← 元数据 (名称/版本/技能/依赖)
│   └── skills/                     ← 技能文件 (.py)

生命周期: discovered → loaded → activated → deactivated
                                      ↓
                                   error

远程安装:
  POST /api/plugins/install {"source": "pip:plugin-name"}
  GET  /api/plugins/available?query=search  → 市场搜索
```

---

## 项目结构

```
gleanchwah/
├── gleanchwah/                       ← Python 包 (~36,000 行)
│   ├── core/                       ← 核心引擎 (Agent, Memory, Skills, Orchestrator)
│   │   ├── fsm/                    ← 有限状态机 (Blackboard / Puppeteer)
│   │   ├── planner/                ← 推测式多步规划
│   │   └── uia/                    ← UI 自动化控件识别
│   ├── learning/                   ← 学习循环 (Tracker → Crystallizer → Nudge)
│   │   └── gep/                    ← GEP 自进化引擎
│   ├── engine/                     ← 分析引擎 (OLAP, Forecast, Anomaly, Chart, Report)
│   ├── rag/                        ← 知识库 (KB Manager, Embedder, Retriever, Vector Store)
│   ├── document/                   ← 文档流水线 (Parser, Loader, Post-Processor)
│   ├── sandbox/                    ← 安全执行沙箱
│   ├── plugin/                     ← 插件SDK + 安装器 + 管理器
│   ├── skills/builtin/            ← 29 个内置技能
│   ├── security/                   ← 安全模块 (RBAC, JWT, 沙箱加固, Prompt 防护)
│   ├── enterprise/                 ← 企业功能 (SSO, 审计, 计费, 备份)
│   ├── multi_tenant/               ← 多租户架构 (WIP)
│   ├── observability/              ← 可观测性
│   ├── scripts/                    ← 工具脚本 (依赖安装器)
│   ├── cli.py                     ← CLI 入口 (run / config / skills / agents / ...)
│   ├── config.py                  ← 配置加载 (env + JSON 持久化)
│   └── types.py                   ← 数据模型
├── desktop/                        ← 桌面应用
│   ├── server/api.py               ← FastAPI 后端 (52 端点)
│   ├── ui/src/components/          ← React 前端 (14 组件)
│   ├── electron/                   ← Electron 壳 (main.js + preload.js + updater.js)
│   └── electron-builder.yml       ← NSIS/AppImage/dmg 打包配置
├── skills/kits/                    ← 7 个 Expert Kits (JSON)
├── docs/                           ← 规划文档
│   └── archive/                    ← 历史评估报告 (开发过程归档)
├── deploy/helm/                    ← Helm Chart 部署配置
├── examples/plugins/               ← 插件开发示例
├── README.md                       ← 本文件
├── pyproject.toml                 ← Python 包配置
├── Dockerfile                     ← 容器镜像配置
├── docker-compose.yml             ← 编排配置
└── package.json                    ← Node 工作区配置
```

---

## 开发路线图

| Phase | 状态 | 说明 |
|:------|:-----|:-----|
| 核心引擎 | ✅ 95% | Agent/Memory/Skills/Orch/Kits/EventBus |
| 桌面后端 | ✅ 100% | FastAPI 全部端点验证通过 |
| 内置 29 技能 | ✅ 100% | 全部技能可加载运行 |
| Expert Kits 7 套 | ✅ 100% | 全部就绪 |
| 学习循环 5 阶段 | ✅ 90% | 自动化测试通过 |
| 插件系统 + 远程安装 | ✅ 90% | 市场 + pip 安装 + UI 安装标签页 |
| RAG 知识库 | ✅ 100% | Chroma + FTS5 混合检索 |
| 分析引擎 | ✅ 100% | OLAP/SQL/Forecast/Anomaly/Chart/Report |
| 文档流水线 | ✅ 100% | PDF/DOCX/PPTX/XLSX/MD |
| 沙箱执行器 | ✅ 100% | 子进程隔离 |
| Dashboard 实时数据 | ✅ 实时 | Agent 活动时间线 + 记忆统计 |
| 桌面前端 14 组件 | ✅ 80% | 待 `npm run build` 验证 |
| Electron 生产打包 | 📋 P2 | NSIS Windows / AppImage / dmg |
| 企业功能 (SSO/计费) | 🔨 WIP | 骨架代码已就绪，待真实场景验证 |
| 多租户架构 | 🔨 WIP | 用户系统/组织隔离已实现，待验证 |

---

## 测试

```bash
# 运行全部测试
pytest gleanchwah/tests/ -v

# 当前: ~1042 个测试用例 (0 失败, 12 跳过), 含 F4/F6 专项测试
```

| 测试模块 | 用例数 | 说明 |
|:---------|:------|:-----|
| TestAgentManager | 3 | Agent CRUD + 角色查找 |
| TestOrchestrator | 5 | 多 Agent 路由 + 编排执行 |
| TestOLAP | 8 | 多维聚合 (Drill/Slice/Dice/Pivot) |
| TestAggregator | 4 | 聚合函数 (SUM/AVG/COUNT/...) |
| TestForecasting | 4 | ARIMA 时序预测 |
| TestAnomalyDetection | 6 | 统计 + 规则异常检测 |
| TestDataQuality | 5 | 完整性/一致性/异常检测 |
| TestSQLGenerator | 3 | NL→SQL 生成 + 验证（需 LLM Key，否则走模板兜底） |
| TestVisualization | 3 | Bar/Line/Pie/Heatmap 图表 |
| TestReportGenerator | 5 | 周报/分析/预测/异常报告 |
| TestEnginePackage | 4 | 引擎包完整性 |
| TestTracker | 2 | 轨迹记录/检索 |
| TestEvaluator | 3 | 价值评估 (启发式 + LLM) |
| TestLearningLoop | 2 | 端到端学习循环 (Mock) |
| 其他 (API/安全/企业/FSM/GEP等) | ~636 | 覆盖全部模块的集成与单元测试 |

> **注意**: 当前测试大量依赖 Mock 对象，与真实 LLM API 的集成测试尚待补充。

---

## 贡献

欢迎提交 Issue 和 PR！请确保:

- 代码通过 `pytest gleanchwah/tests/ -v`
- 新功能包含测试用例
- Python 3.12+ 兼容 Windows / macOS / Linux
- 遵循现有代码风格 (ruff + mypy)

### 社区生态

除代码 PR 外，还可通过三种方式贡献：

- 🧩 **技能 (Skill)** → [community/skills/](community/skills/README.md)
- 🔌 **适配器 (Adapter)** → [community/adapters/](community/adapters/README.md)
- 🛠️ **MCP 服务** → 见 [CONTRIBUTING.md](CONTRIBUTING.md)

新手入门 → [docs/quickstart.md](docs/quickstart.md) ｜ 社区入口 → [community/README.md](community/README.md) ｜ 调研方案 → [../拾遗社区生态建设调研与复刻方案.html](../拾遗社区生态建设调研与复刻方案.html)

---

## License

MIT © 2026

---

## Docker 一键部署

```bash
# 1. 克隆
git clone https://gitee.com/koko0200/glean-chwah.git
cd gleanchwah

# 2. 配置环境
cp .env.example.docker .env
# 编辑 .env，填入 GLEANCHWAH_LLM_API_KEY

# 3. 启动
docker-compose up -d

# 4. 查看状态
curl http://127.0.0.1:8765/api/health

# 5. 停止
docker-compose down
```

### 多租户模式（含 PostgreSQL）

```bash
docker-compose --profile multi-tenant up -d
```

---

<p align="center">
  <b>拾遗 (GleanChwah) — 可扩展的通用 AI Agent 框架</b>
</p>
