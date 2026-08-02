# 拾遗 (GleanChwah) v0.5.0 — 全景评估报告

> **评估日期**：2026-07-27
> **评估版本**：v0.5.0（HEAD `f1271f7`）
> **仓库地址**：https://gitee.com/koko0200/gleanchwah
> **评估方式**：全量代码审查 + 静态扫描 + 架构分析 + 真机可运行性验证

---

## 一、项目定位与使命

拾遗是一个**跨平台桌面 AI Agent 框架**，对标微软 UFO² AgentOS，目标是成为开源界评分最高（9.5/10）的通用 Agent 运行时。名称寓意"拾遗补缺，智达万象"——英文 Glean（拾遗）+ Chwah（青花）。

核心使命：让 AI Agent 像操作系统一样运行——任务可分解/调度/执行/回溯，操作可 API 精准执行 + GUI 通用兜底，技能可自我进化，生态可通过统一接口互操作。

首个 PMF 场景：

```
用户："帮我分析这份销售数据，画一个按地区分组的柱状图"
拾遗：解析 CSV → 语义类型推导 → 自动布局 → ECharts 图表输出
```

---

## 二、代码规模总览

| 指标 | 数值 |
|------|------|
| Python 文件 | **250** |
| 非空代码行 | **~47,932** |
| 测试文件 | **59** |
| 测试代码行 | **13,989**（占比 29.2%） |
| 测试用例 | **901 passed, 5 skipped, 0 failed** |
| 顶层模块 | **15** |
| 内置技能 | **29** |
| 专家套件 (Expert Kits) | **7** |
| API 端点 | **73+** |
| CLI 命令 | **9** |
| Git 提交 | **110** |
| 版本标签 | `v0.4.0`, `v0.5.0` |
| 许可证 | MIT |

---

## 三、五层架构全景

```
┌─────────────────────────────────────────────────────────────┐
│ Layer 5: 自进化层 (GEP + Forage)                            │
│  基因注册/分解/突变/选择/胶囊构建 + 觅食三阶段闭环           │
│  + Nudge Bridge 硬门控（强制确认 + 回滚 + 沙箱）             │
├─────────────────────────────────────────────────────────────┤
│ Layer 4: 内容生成层 (Chart Engine + Sana)                   │
│  语义类型推导 → 自动布局 → 三后端编译（pyecharts/matplotlib  │
│  /flint-chart）+ Sana 图像生成后端                           │
├─────────────────────────────────────────────────────────────┤
│ Layer 3: 知识层 (RAG + Knowledge Base + Prompt Kits)        │
│  超图增强检索 (Hypergraph RAG) + FTS5 全文搜索              │
│  + Cross-Device Sync + Full Capture                         │
├─────────────────────────────────────────────────────────────┤
│ Layer 2: 执行层 (FSM + Puppeteer + Planner)                 │
│  TaskFSM 七状态流转 + API/GUI/混合执行                      │
│  + Speculative 多步规划 + Orchestrator 编排路由             │
├─────────────────────────────────────────────────────────────┤
│ Layer 1: 基础设施层 (Core + Security + Enterprise)          │
│  UnifiedAgent / Memory / ModelFactory / EventBus             │
│  + JWT/RBAC/审计/密钥管理 + SSO/计费/多租户/限流            │
└─────────────────────────────────────────────────────────────┘
```

---

## 四、15 大模块详解

### 4.1 `core/` — 运行时核心（26 files, 7,348 lines）

项目的"大脑"。核心类：

| 组件 | 文件 | 行数 | 职责 |
|------|------|------|------|
| **UnifiedAgent** | agent.py | 895 | 8 层容错策略的统一 LLM 交互入口：重入守卫→记忆检索→LLM调用→流式输出→工具执行→学习循环→事件发布→顶层兜底 |
| **OrchestratorAgent** | orchestrator.py | 827 | 多 Agent 编排路由，支持能力注册 + 任务分发 + Handoff |
| **SkillSystem** | skills.py | 846 | 技能注册/发现/执行/市场，支持动态载入 + 内置 29 技能 |
| **ModelFactory** | models.py | 624 | 多 LLM 后端统一接口（DeepSeek/OpenAI/Ollama/Mock），指数退避 + 断路器 |
| **UnifiedMemory** | memory.py | 395 | 对话记忆 + FTS5 全文检索 |
| **EventBus** | event_bus.py | — | 发布/订阅事件总线 |
| **Bootstrap** | bootstrap.py | 127 | 统一启动入口，返回 AppContext 数据类 |
| **LLMFallback** | llm_fallback.py | — | 多供应商自动回退路由器 |

**子包**：

- **fsm/**（3 files）：**TaskFSM** 七状态流转（IDLE→PARSING→DISPATCHING→EXECUTING→AWAITING_INPUT→COMPLETED/FAILED）+ **Blackboard** Agent 间通信 + **Puppeteer** API/GUI/混合执行
- **planner/**：**SpeculativePlanner** 多步推演规划
- **uia/**：**UIAController** 跨平台 UI 自动化（Windows UIA + 视觉识别）

### 4.2 `learning/` — 学习进化引擎（29 files, 6,112 lines）

#### a) Forage 觅食学习闭环（learning/forage/，9 files）

三阶段自学习管道：

```
L0 (只读检索) → L1 (草稿生成) → L2 (自动应用)
      ↓              ↓               ↓
  多源检索      blast-radius     五重护栏
  (Gitee/Web/    分析+代码生成    (语法→导入→沙箱
   公众号/本地)                    →回滚→审计)
```

| 组件 | 文件 | 职责 |
|------|------|------|
| L0 只读检索 | l0.py | 4 数据源只读检索，不产生副作用 |
| L1 草稿生成 | l1.py | CodeContextGraph blast-radius 影响分析 + 代码变更草稿生成 |
| L2 自动应用 | l2.py | 五重护栏自动应用（语法检查→导入验证→沙箱执行→回滚保护→审计日志） |
| AgentSim | agent_sim.py | 三角色（Critic/Implementer/User）多角色投票门控 |
| CodeContextGraph | code_context.py | 代码变更影响范围评估 |
| Quality Gate | quality_gate.py | 技能质量门控 |
| OSS Adapter | oss_adapter.py | 开源项目模式挖掘适配器 |
| Runner | runner.py | Forage 流程编排器 |

#### b) GEP 自进化引擎（learning/gep/，8 files）

受遗传编程启发的技能自我进化系统：

| 组件 | 文件 | 职责 |
|------|------|------|
| Gene Registry | gene_registry.py | 基因片段注册与管理 |
| Gene Decomposer | gene_decomposer.py | 将技能拆分为可进化的基因片段 |
| Mutation Engine | mutation_engine.py | 多种变异策略（替换/交叉/随机） |
| Fitness Evaluator | fitness_evaluator.py | 适应度评分（测试通过率/性能/安全性） |
| Selection Engine | selection_engine.py | 精英选择 + 锦标赛选择 |
| Capsule Builder | capsule_builder.py | 将进化后的基因组装回技能 |
| Evolution Audit | evolution_audit.py | JSON-lines 审计日志 |
| Lineage Audit | lineage_audit.py | 技能进化谱系追踪 |

### 4.3 `skills/` — 技能体系（33 files, 3,815 lines）

**29 个内置技能**，按类别分组：

| 类别 | 技能 |
|------|------|
| **网络** | web_search, weather, api_call, network_diag |
| **自动化** | browser_automation, scheduled_tasks, email |
| **工具** | calculator, regex_tool, compress_tool, translate |
| **可视化** | chart_gen, flint_chart, markdown_render |
| **开发** | code_execution, json_yaml_editor, log_analyzer |
| **文件** | file_operations, file_format_convert |
| **数据** | data_table, db_query |
| **文档** | doc_processing, pdf_processing |
| **知识** | knowledge_base, notes |
| **安全** | password_manager |
| **系统** | system_info |
| **日历** | calendar |
| **图像** | image_processing |

**3 个结晶化技能**（Forage 自动从开源项目挖掘生成）：

| 编号 | 技能名 | 说明 |
|------|--------|------|
| 1 | forage-wechat-openai-symphony | 微信 + OpenAI 交响乐模式 |
| 2 | forage-wechat-openspace-agent-skills-mcp-lineage | 微信 OpenSpace Agent 技能 + MCP 谱系 |
| 3 | 4wechat-agent-patterns | 4 种微信 Agent 模式 |

### 4.4 `engine/` — 分析引擎（15 files, 2,672 lines）

| 子模块 | 功能 |
|--------|------|
| **OLAP** | DataCube 多维数据分析，语义类型推导 |
| **SQL** | 自然语言→SQL 编译 |
| **Forecasting** | 时间序列预测（Prophet/ARIMA 可选） |
| **Anomaly** | 异常检测引擎 |
| **Quality** | 数据质量评估 |
| **Visualization** | 三后端图表编译（pyecharts/matplotlib/flint-chart） |

### 4.5 `rag/` — 增强检索（11 files, 1,863 lines）

**超图增强检索 (Hypergraph RAG)**：

- 文档解析 → 实体提取 → 超图构建 → 混合检索（向量 + FTS5 + BM25）
- 支持 ChromaDB 可选后端
- FTS5 中文分词（jieba 预处理）

### 4.6 `enterprise/` — 企业级功能（13 files, 2,204 lines）

| 序号 | 源文件名 | 文件分类 | 说明 | 存放位置 |
|------|----------|----------|------|----------|
| 1 | sso.py | SSO 核心 | 企业微信/飞书/Google/Microsoft Entra ID OAuth2 统一接口 | gleanchwah/enterprise/ |
| 2 | sso_routes.py | SSO 路由 | OAuth2 回调与用户关联 API | gleanchwah/enterprise/ |
| 3 | billing.py | 计费核心 | 用量计量与计费引擎 | gleanchwah/enterprise/ |
| 4 | billing_routes.py | 计费路由 | 计费查询 API 端点 | gleanchwah/enterprise/ |
| 5 | audit_export.py | 审计导出 | 审计日志结构化导出 | gleanchwah/enterprise/ |
| 6 | audit_middleware.py | 审计中间件 | HTTP 请求审计记录 | gleanchwah/enterprise/ |
| 7 | rate_limit_middleware.py | 限流 | 请求频率限制中间件 | gleanchwah/enterprise/ |
| 8 | quota_middleware.py | 配额 | Token 配额管理中间件 | gleanchwah/enterprise/ |
| 9 | backup.py | 备份 | 数据备份机制 | gleanchwah/enterprise/ |
| 10 | webhooks.py | Webhook | 事件 Webhook 通知 | gleanchwah/enterprise/ |
| 11 | health.py | 健康检查 | 健康检查端点 | gleanchwah/enterprise/ |
| 12 | setup.py | 部署初始化 | 企业部署初始化脚本 | gleanchwah/enterprise/ |
| 13 | \_\_init\_\_.py | 包导出 | 企业模块统一导出 | gleanchwah/enterprise/ |

### 4.7 `multi_tenant/` — 多租户隔离（11 files, 2,470 lines）

组织/租户级别的数据隔离，支持 RLS（行级安全）+ 租户上下文传递。

### 4.8 `security/` — 安全体系（9 files, 1,512 lines）

| 组件 | 职责 |
|------|------|
| RBAC | 角色权限控制（deny-by-default） |
| JWT | Token 签发/验证/刷新 |
| Audit | 安全审计日志 |
| Secrets | 密钥加密存储（AES-256-GCM） |
| Nudge Bridge | 硬门控 + 回滚保护 |
| Prompt Guard | 提示注入防护 |

### 4.9 `plugin/` — 插件系统（7 files, 1,288 lines）

四层安全防护：
1. 命名空间白名单（`gleanchwah-plugin-*`）
2. 静态安全扫描（禁止 eval/exec/shell=True）
3. HMAC-SHA256 签名验证
4. 隔离 venv 沙箱执行

含 `adapters/` 子目录用于 MCP 扩展协议适配。

### 4.10 `i18n/` — 国际化（4 files, 433 lines）

**D 方案架构**：gettext 核心 + LLM 翻译报表 + env 配置

- `I18nManager`：单例，懒加载 JSON locale bundles
- 支持 `zh_CN` / `en_US` 双语切换
- 136 条翻译键覆盖 CLI/API/技能/报表/错误/通用
- `_()` 快捷函数 + `set_lang()` 运行时切换

### 4.11 `observability/` — 可观测性（5 files, 703 lines）

结构化日志（structlog）+ Prometheus 指标采集 + OpenTelemetry 可选。

### 4.12 其他模块

| 模块 | 文件数 | 行数 | 职责 |
|------|--------|------|------|
| agents/ | 2 | 243 | Agent 配置预设 |
| document/ | 5 | 790 | 文档处理（DOCX/PDF/Markdown） |
| sandbox/ | 2 | 82 | 子进程安全沙箱 |
| speech/ | — | — | TTS/STT 语音接口 |

---

## 五、桌面端 (Desktop Shell)

**技术栈**：Electron + React (TypeScript) + Vite + Tailwind CSS

| 组件 | 说明 |
|------|------|
| **ChatPanel** | 主对话界面 |
| **Dashboard** | 仪表盘总览 |
| **Sidebar** | 侧边栏导航 |
| **AgentPanel** | Agent 管理面板 |
| **AgentActivity** | Agent 活动监控 |
| **ArtifactsPanel** | 生成物展示 |
| **SkillsStore** | 技能商店 |
| **KnowledgeBase** | 知识库管理 |
| **OrchestratorDAG** | 编排 DAG 可视化 |
| **SupplyChainDashboard** | 供应链专用仪表盘 |
| **DocumentViewer** | 文档查看器 |
| **Settings** | 设置页 |
| **ThemeToggle** | 暗色/亮色主题切换 |
| **ErrorBoundary** | React 错误边界 |
| **Toast** | 通知提示 |

桌面壳通过 FastAPI 后端（`desktop/server/api.py`）提供服务，Electron 主进程管理窗口 + 托盘图标。已有代码签名 CI 接入（`.github/workflows/desktop-build.yml`）。

---

## 六、API 体系

**FastAPI 服务**（`desktop/server/api.py`），73+ 端点：

| 路由组 | 端点示例 | 方法 |
|--------|---------|------|
| `/api/health` | 健康检查（版本/模块数/技能数/运行时间） | GET |
| `/api/chat` | 流式对话（SSE） | POST |
| `/api/skills` | 技能列表/详情/注册 | GET/POST |
| `/api/agents` | Agent 管理 | GET/POST |
| `/api/kits` | 专家套件 | GET/POST |
| `/api/knowledge` | 知识库 CRUD | GET/POST/DELETE |
| `/api/market` | 技能市场 | GET/POST |
| `/api/plugins` | 插件管理 | GET/POST/DELETE |
| `/api/enterprise/sso` | SSO 单点登录 | GET/POST |
| `/api/enterprise/billing` | 计费查询 | GET |
| `/api/enterprise/audit` | 审计日志 | GET |
| `/api/enterprise/webhooks` | Webhook 管理 | GET/POST |
| `/api/enterprise/backup` | 数据备份 | POST |
| `/api/auth` | 认证（登录/登出/刷新） | POST |
| `/api/admin` | 管理端点 | GET/POST |
| `/docs` | Swagger UI 交互文档 | GET |

---

## 七、CLI 体系

9 个命令，基于 argparse：

| 命令 | 功能 |
|------|------|
| `gleanchwah run` | 启动交互式 AI 对话会话 |
| `gleanchwah config show` | 查看当前配置 |
| `gleanchwah config set <k> <v>` | 设置配置项 |
| `gleanchwah skills` | 列出已注册技能 |
| `gleanchwah agents list` | 列出已注册 Agent |
| `gleanchwah kits` | 列出专家技能套件 |
| `gleanchwah evolve <skill> -g N` | GEP 自我进化指定技能 |
| `gleanchwah desktop` | 启动桌面服务（FastAPI + 前端） |
| `gleanchwah learning` | 查看学习轨迹 |

---

## 八、测试体系

| 指标 | 数值 |
|------|------|
| 测试文件 | **59** |
| 测试代码行 | **13,989**（占代码总量 29.2%） |
| 测试用例 | **901 passed, 5 skipped, 0 failed** |
| 测试框架 | pytest + pytest-asyncio + pytest-cov |
| 质量工具 | ruff + mypy + bandit + safety |
| CI | GitHub Actions（4 阶段）+ Gitee CI |

测试覆盖范围：核心 Agent 执行流、FSM 状态机、Orchestrator 编排、技能加载与执行、GEP 进化管道、Forage 学习闭环、企业功能、安全 RBAC、多租户隔离。

---

## 九、技术栈总览

| 层 | 技术 | 作用 |
|----|------|------|
| **语言** | Python 3.12+ | 核心引擎 |
| **API** | FastAPI 0.115 + Uvicorn | REST + SSE 流式 |
| **数据模型** | Pydantic v2 | 类型安全 |
| **存储** | SQLite + aiosqlite | 轻量嵌入式（可升迁 PostgreSQL） |
| **鉴权加密** | python-jose + cryptography | JWT + AES-256-GCM |
| **日志** | structlog | 结构化日志 |
| **终端** | rich | 美观 CLI 输出 |
| **分词** | jieba | 中文 FTS5 索引 |
| **重试** | tenacity | 指数退避 |
| **桌面壳** | Electron + React + Vite + Tailwind | 跨平台 UI |
| **GUI 自动化** | pywinauto + UIA | Puppeteer GUI 路径 |
| **图表** | pyecharts + matplotlib + flint | 三后端 |
| **测试** | pytest + pytest-asyncio | |
| **质量** | ruff + mypy + bandit | |
| **CI** | GitHub Actions + Gitee CI | 四阶段流水线 |

**可选依赖组**（按需安装）：

| 组 | 用途 |
|----|------|
| `heavy` | torch, prophet, chromadb（ML/预测/向量） |
| `ml` | scikit-learn, sentence-transformers, easyocr, whisper, edge-tts |
| `vector` | rank-bm25, chromadb |
| `automation` | selenium, pywinauto, Pillow |
| `doc` | openpyxl, python-docx, python-pptx, pymupdf, weasyprint |
| `db` | asyncpg, alembic（PostgreSQL 迁移） |
| `security` | prometheus-client, opentelemetry-api |

---

## 十、关键技术创新点

1. **Forage 觅食学习闭环**：从开源项目自动发现模式→分析影响范围→生成代码→五重护栏自动应用，完整的三阶段自学习管道。

2. **GEP 基因进化引擎**：受遗传编程启发，将技能拆分为基因片段→多种变异策略→适应度评分→精英选择→胶囊重组，让 AI 自行优化自身技能。

3. **8 层容错 UnifiedAgent**：重入守卫→记忆检索→LLM 调用→流式输出→工具执行→学习循环→事件发布→顶层兜底，任何一层失败都不影响整体稳定性。

4. **TaskFSM 七状态机**：IDLE→PARSING→DISPATCHING→EXECUTING→AWAITING_INPUT→COMPLETED/FAILED，配合 Blackboard 通信 + Puppeteer 混合执行。

5. **四层插件安全**：命名空间白名单→静态安全扫描→HMAC-SHA256 签名→隔离 venv，在可扩展性和安全性之间取得平衡。

6. **i18n D 方案**：gettext 核心（JSON locale bundles）+ LLM 翻译报表层，兼顾开发效率和翻译质量。

7. **LLM 回退路由器**：DeepSeek→OpenAI→Ollama→Mock，指数退避 + 断路器，确保服务可用性。

8. **超图 RAG**：文档→实体→超图→混合检索（向量+FTS5+BM25），超越传统 RAG 的线性检索范式。

---

## 十一、技术来源溯源

拾遗的架构设计并非凭空创造，而是系统性地融合了多个顶级开源项目的设计理念：

| 来源项目 | 借鉴的设计理念 | 在拾遗中的对应实现 |
|----------|---------------|-------------------|
| **微软 UFO² AgentOS** | HostAgent FSM 状态机、Blackboard 通信、Puppeteer 混合执行、UIA 视觉识别、AppAgent 应用知识库、PiP 虚拟桌面 | `core/fsm/` 三件套（TaskFSM + Blackboard + Puppeteer）、`core/uia/`、`core/virtual_desktop.py` |
| **Evolver** | 遗传编程驱动技能进化、变异/选择/适应度 | `learning/gep/` 全子包 |
| **Flint** | 语义化图表编译 | `skills/builtin/flint_chart.py`、`engine/visualization/` |
| **Goose** | MCP 扩展协议 | `plugin/adapters/` |
| **Omi** | 跨设备状态同步 | `core/sync_client.py` |
| **prompts.chat** | Prompt Kits 私有部署 | `core/expert_kits.py` |
| **Sana** | 图像生成后端 | 可选 API 后端，不分发权重 |

**关键区别**：拾遗不是简单拼凑，而是在统一五层架构下做了深度整合——例如 FSM+Puppeteer 来自 UFO²，但它们被置于 Layer 2（执行层），通过 Layer 5 的 GEP+Forage 实现自我进化，形成了 UFO² 本身不具备的自学习能力。

---

## 十二、版本演进历程

| 版本 | 日期 | 关键里程碑 |
|------|------|-----------|
| v0.1.0 | 2026-07-23 | 项目立项（CowAgent），基础 Agent 框架 |
| v0.4.0 | 2026-07-25 | 统一品牌名"拾遗/GleanChwah"，建立五层架构 + 安全体系 + 测试基础 |
| v0.5.0 | 2026-07-27 | 深度打磨：P0-P3 四级修复、901 测试全部通过、真实 API 验证、20 章全景文档、Docker 加固 |

---

## 十三、综合评分

| 维度 | 评分 | 说明 |
|------|:----:|------|
| **架构设计** | 8.0 | 五层架构清晰，模块边界明确，循环依赖为 0 |
| **代码质量** | 7.5 | bare except 清零，长函数拆分，ruff/mypy 基检通过 |
| **测试覆盖** | 7.5 | 901 用例全部通过，覆盖核心/学习/企业/安全 |
| **安全性** | 7.5 | SQL 注入修复，RBAC deny-by-default，四层插件安全，0 真实漏洞 |
| **文档完整性** | 8.5 | 20 章全景文档 + CHANGELOG + RELEASE_NOTES + ADR |
| **可运行性** | 7.5 | Bootstrap 成功，CLI/API/Agent 三条路径均在本机验证通过 |
| **功能完整度** | 8.0 | 29 技能 + GEP 自进化 + Forage 学习闭环 + 企业全家桶 |
| **企业就绪度** | 6.5 | SSO + 计费 + 审计 + Docker + 多租户，待生产部署验证 |
| **综合** | **7.5** | 从"功能原型"(5.4)升级为"生产候选" |

---

## 十四、已知问题

| 严重度 | 问题 | 影响 |
|--------|------|------|
| P1 | `/api/health` 硬编码返回 `0.4.0` 而非 `0.5.0` | 版本号不一致 |
| P2 | `gleanchwah skills list` CLI 参数不兼容 | 用户直觉输入报错 |
| P2 | chat 端点 `trace_id` 始终为空 | 无法追踪请求链路 |
| P3 | bootstrap 日志过多 INFO 级别输出 | 影响 CLI 体验 |
| P3 | `.env` 环境变量前缀不一致 | 不影响功能（有兼容逻辑） |

---

## 十五、结论

**拾遗 (GleanChwah) v0.5.0** 是一个规模可观（250 文件/48K 行/901 测试）的 AI Agent 框架，已完成从 v0.4.0（5.4/10）到 v0.5.0（7.5/10）的质量跃升。核心特色在于**自进化能力**（Forage 觅食学习 + GEP 基因进化）和**全栈覆盖**（LLM 调用层→工具执行层→学习进化层→企业功能层→桌面 UI 层）。

**当前状态**：生产候选，可在个人/小团队场景真实运行，企业级部署需进一步验证 SSO/计费/PostgreSQL 迁移链条。

**在本机运行方式**：

```bash
# 方式1：CLI 交互模式
cd glean-chwah
PYTHONPATH=. python -m gleanchwah.cli run

# 方式2：API 服务器
PYTHONPATH=. python -c "import uvicorn; from desktop.server.api import app; uvicorn.run(app, host='127.0.0.1', port=8765)"
# 访问 http://127.0.0.1:8765/docs

# 方式3：GEP 自进化
PYTHONPATH=. python -m gleanchwah.cli evolve calculator -g 3
```

---

> *评估工具：Hermes Agent (QClaw) ｜ 评估日期：2026-07-27 ｜ 仓库：gitee.com/koko0200/glean-chwah*
