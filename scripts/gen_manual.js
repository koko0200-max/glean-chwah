const path = require('path');
const h = require(path.join(process.env.SKILL_PATH, 'docx', 'scripts', 'docx-helper'))({
  fonts: { heading: 'SimHei', body: 'SimSun', english: 'Times New Roman' },
  colors: { primary: '1A5276', accent: '2E86C1', text: '2C3E50', light: 'EBF5FB', border: 'D5DBDB' },
  sizes: { h1: 36, h2: 30, h3: 26, body: 22, small: 20 },
  page: { width: 11906, height: 16838, margins: { top: 1440, bottom: 1440, left: 1440, right: 1440 } },
  indent: 480,
  spacing: { body: { after: 120, line: 360, lineRule: 'auto' } },
});
const C = h.colors;
const hf = h.headerFooter('GleanChwah 产品说明书与功能介绍');

function coverSection() {
  return [
    h.spacer(3600),
    h.p('GleanChwah', { size: 56, bold: true, color: C.primary, align: 'center', font: 'Times New Roman' }),
    h.spacer(200),
    h.p('拾  遗', { size: 44, bold: true, color: C.primary, align: 'center' }),
    h.spacer(600),
    h.p('产品说明书与功能介绍', { size: 32, color: C.accent, align: 'center' }),
    h.spacer(200),
    h.divider(C.accent),
    h.spacer(200),
    h.p('通用 AI Agent 框架', { size: 24, color: C.text, align: 'center' }),
    h.p('融合 Hermes 学习循环 x OpenClaw 工程架构 x WorkBuddy 桌面体验', { size: 20, color: C.text, align: 'center' }),
    h.spacer(1600),
    h.p('Version 0.5.0  |  2026 年 7 月', { size: 22, color: C.text, align: 'center' }),
    h.p('MIT License', { size: 20, color: C.text, align: 'center' }),
  ];
}

function tocSection() {
  return [
    h.h1('目  录', { align: 'center' }),
    h.spacer(200),
    h.toc(),
  ];
}

function chapter1() {
  return [
    h.h1('第一章 项目概述', { bookmark: '_ch1' }),

    h.h2('1.1 项目定位'),
    h.p('GleanChwah（拾遗）是一个通用 AI Agent 框架，旨在为企业和个人用户提供可自主学习和进化的智能助手平台。项目融合了三条技术路线：Hermes 风格的在线学习循环、OpenClaw 风格的模块化工程架构、以及 WorkBuddy 风格的桌面级用户体验。'),
    h.p('框架的核心设计理念是：每一次 Agent 与用户的交互都不是孤立的，而是一个学习机会。通过内置的 5 阶段学习管道（追踪-评估-反思-结晶-推送），Agent 能从成功的交互中自动提取可复用的技能模板，并经用户确认后纳入技能库，实现持续自我进化。'),

    h.h2('1.2 核心能力'),
    h.p('GleanChwah 提供以下核心能力：'),

    h.table({
      widths: [2400, 6800],
      header: ['能力域', '说明'],
      rows: [
        ['多 Provider LLM', '支持 DeepSeek、OpenAI、Ollama、本地模型（llama.cpp）四种 Provider，统一异步接口，连接池复用'],
        ['四层记忆系统', 'L0 工作记忆 / L1 短期 / L2 中期 / L3 长期，SQLite FTS5 全文检索 + jieba 中文分词'],
        ['29 个内置技能', '覆盖计算、搜索、文档处理、数据分析、文件操作、邮件、网络诊断等场景'],
        ['7 个专家套件', '开发者 / 数据分析师 / 文档工程师 / DevOps / 产品经理 / 运维 / 供应链'],
        ['学习循环', '5 阶段管道自动从交互中提取技能，GEP 基因进化引擎优化技能参数'],
        ['多 Agent 编排', '任务路由 + Handoff 协议 + 委托 + 并行执行，支持复杂任务分解'],
        ['分析引擎', 'OLAP 多维聚合 / NL-to-SQL / ARIMA 时序预测 / 异常检测 / 图表生成 / 报告输出'],
        ['RAG 知识库', '向量检索（Chroma）+ BM25 关键词检索 + 交叉编码器重排序的混合检索'],
        ['文档流水线', 'PDF / DOCX / PPTX / XLSX / MD 五种格式解析，结构化数据提取'],
        ['插件系统', '插件 SDK + 生命周期管理 + PyPI 远程安装 + MCP 协议适配器'],
        ['安全沙箱', 'shell-free 子进程执行，seccomp 系统调用过滤（Linux），RBAC 权限矩阵'],
        ['企业功能', 'SSO 单点登录（企业微信/飞书/Google/Azure AD）/ 审计日志 / 计费 / Webhook'],
        ['多租户架构', '用户管理 / 组织隔离 / 行级安全（RLS）/ 技能市场 / 协作仪表板'],
        ['桌面应用', 'FastAPI 后端（52 端点）+ React 前端（14 组件）+ Electron 壳'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('1.3 项目规模'),
    h.p('截至 v0.5.0 版本，项目代码规模如下：'),

    h.table({
      widths: [3200, 2000, 2000, 2000],
      header: ['模块', '文件数', '代码行数', '完成度'],
      rows: [
        ['核心引擎 (core)', '25', '6,492', '95%'],
        ['学习循环 (learning)', '21', '3,953', '90%'],
        ['内置技能 (skills)', '33', '3,790', '100%'],
        ['分析引擎 (engine)', '15', '2,673', '100%'],
        ['多租户 (multi_tenant)', '11', '2,469', 'WIP'],
        ['测试套件 (tests)', '44', '11,715', '95%'],
        ['安全模块 (security)', '9', '1,496', 'WIP'],
        ['插件系统 (plugin)', '8', '1,427', '90%'],
        ['RAG 知识库 (rag)', '10', '1,582', '100%'],
        ['企业功能 (enterprise)', '6', '1,191', 'WIP'],
        ['其他模块', '30', '4,425', '---'],
        ['总计', '212', '40,513', 'Beta'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('1.4 技术栈'),
    h.table({
      widths: [2400, 6800],
      header: ['层级', '技术选型'],
      rows: [
        ['语言', 'Python 3.12+ (后端) / TypeScript (前端)'],
        ['LLM 接入', 'httpx 异步 HTTP + 连接池，支持 DeepSeek/OpenAI/Ollama/llama.cpp'],
        ['Web 框架', 'FastAPI + Uvicorn + SSE 流式响应'],
        ['数据库', 'SQLite (默认) / PostgreSQL (多租户)'],
        ['全文检索', 'SQLite FTS5 + jieba 中文分词 + 白名单净化'],
        ['向量数据库', 'ChromaDB (可选) + FTS5 fallback'],
        ['前端', 'React + Vite + Tailwind CSS'],
        ['桌面壳', 'Electron + electron-builder (NSIS/AppImage/dmg)'],
        ['部署', 'Docker / docker-compose / Helm Chart'],
        ['CI/CD', 'GitHub Actions (quality-gate) + CycloneDX SBOM'],
        ['代码质量', 'ruff (lint) + mypy (type-check) + pytest (test)'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),
  ];
}

function chapter2() {
  return [
    h.h1('第二章 系统架构', { bookmark: '_ch2' }),

    h.h2('2.1 整体架构'),
    h.p('GleanChwah 采用分层架构设计，从上到下分为：桌面表现层、API 服务层、核心引擎层、基础能力层。各层之间通过明确的接口契约通信，支持独立替换和扩展。'),

    h.h2('2.2 核心引擎 (core)'),
    h.p('核心引擎是 GleanChwah 的中枢，由以下组件构成：'),

    h.h3('2.2.1 UnifiedAgent (统一智能体)'),
    h.p('UnifiedAgent 是用户交互的入口，封装了完整的执行流水线：记忆检索 -> LLM 规划 -> 工具执行 -> 轨迹记录 -> 学习提取 -> 结果返回。支持同步调用 (run) 和流式输出 (run_stream) 两种模式。'),
    h.p('关键设计：'),
    h.bullet('记忆检索非阻塞：memory.search 失败时仅 warning 不中断流程'),
    h.bullet('历史消息窗口：默认取最近 10 轮对话，避免 token 溢出'),
    h.bullet('工具调用循环：LLM 可多次调用工具，直到产出最终回复'),
    h.bullet('学习循环集成：每次交互自动触发 LearningLoop.evaluate()'),

    h.h3('2.2.2 ModelFactory (模型工厂)'),
    h.p('ModelFactory 是 LLM 的统一抽象层，屏蔽不同 Provider 的 API 差异。支持 chat（同步对话）、chat_stream（流式对话）、embed（向量化）三种核心操作。'),
    h.p('连接池管理：'),
    h.bullet('懒创建：首次调用时创建 httpx.AsyncClient，后续复用'),
    h.bullet('事件循环感知：检测到事件循环切换时自动重建客户端'),
    h.bullet('配置参数：max_connections=20, max_keepalive_connections=10'),
    h.bullet('显式关闭：factory.aclose() 在应用关闭时调用'),

    h.h3('2.2.3 UnifiedMemory (统一记忆)'),
    h.p('四层记忆架构，基于 SQLite + FTS5 实现：'),
    h.table({
      widths: [1200, 1800, 6200],
      header: ['层级', '名称', '用途'],
      rows: [
        ['L0', '工作记忆', '当前会话上下文，Agent 运行时的临时状态'],
        ['L1', '短期记忆', '最近交互记录，用于上下文延续'],
        ['L2', '中期记忆', '阶段性知识，跨会话的事实和结论'],
        ['L3', '长期记忆', '持久化知识，经学习循环确认的技能和模式'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),
    h.p('FTS5 中文支持：通过 jieba 分词器预分词后写入 FTS5 索引，jieba 不可用时降级为 CJK 字符级拆分（unicode61 兼容）。查询时使用白名单净化 + phrase-wrap 防止 FTS5 语法注入。'),

    h.h3('2.2.4 SkillSystem (技能系统)'),
    h.p('技能系统管理所有内置和自定义技能的生命周期：发现 -> 注册 -> 活跃 -> 陈旧 -> 归档。技能定义存储在 SQLite 中，支持按类别过滤、全文搜索。每个技能包含元数据（名称/版本/描述/类别）和执行函数（异步 async def execute(params, context)）。'),
    h.p('技能生命周期管理：'),
    h.bullet('发现：扫描 gleanchwah/skills/builtin/ 目录自动注册内置技能'),
    h.bullet('结晶：学习循环生成的技能自动注入系统'),
    h.bullet('审计：生命周期审计器定期检查技能使用频率，标记陈旧技能'),

    h.h3('2.2.5 OrchestratorAgent (编排引擎)'),
    h.p('多 Agent 编排引擎，支持将复杂任务分解为子任务并分配给专业化 Agent 执行。核心机制：'),
    h.bullet('任务路由：基于 Agent 能力声明 (AgentCapability) 匹配最佳 Agent'),
    h.bullet('Handoff 协议：Agent 间传递上下文和控制权，附带转移原因'),
    h.bullet('委托：将子任务分配给子 Agent，支持嵌套'),
    h.bullet('并行执行：独立子任务并行运行，依赖任务串行等待'),

    h.h3('2.2.6 EventBus (事件总线)'),
    h.p('进程内事件发布/订阅系统，用于模块间解耦通信。支持同步和异步发布，事件类型包括：任务创建、技能执行、记忆写入、学习信号等。'),

    h.h2('2.3 学习循环 (learning)'),
    h.p('学习循环是 GleanChwah 的核心差异化能力，实现从交互经验中自动提取和进化技能。'),

    h.h3('2.3.1 五阶段管道'),
    h.table({
      widths: [1800, 1800, 5600],
      header: ['阶段', '组件', '职责'],
      rows: [
        ['1. 追踪', 'Tracker', '记录完整交互轨迹（工具链/复杂度/执行模式），SQLite 持久化'],
        ['2. 评估', 'Evaluator', 'LLM + 规则混合评估轨迹价值，输出 new_skill / refine / ignore 信号'],
        ['3. 反思', 'Reflector', '从成功交互中提取可复用的技能指令、流程模板、参数配置'],
        ['4. 结晶', 'Crystallizer', '将反思结果封装为 Skill 对象并注入技能系统'],
        ['5. 推送', 'Nudge', '向用户推送技能提案，用户可选择接受/拒绝/修改'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),
    h.p('管道由 LearningLoop 编排，每个会话最多产生 10 个学习信号（可配置），置信度阈值默认 0.6。学习过程非阻塞——任何阶段失败都不会影响 Agent 正常回复。'),

    h.h3('2.3.2 GEP 基因进化引擎'),
    h.p('在学习循环之上，GEP（Gene Expression Programming）模块实现技能的自动进化优化，包含七个子模块：'),
    h.table({
      widths: [2200, 7000],
      header: ['模块', '职责'],
      rows: [
        ['GeneRegistry', '基因注册 / 查询 / 版本管理'],
        ['GeneDecomposer', '将技能拆解为基因（参数/提示词/流程）'],
        ['CapsuleBuilder', '将基因封装为胶囊（候选技能单元）'],
        ['MutationEngine', '变异引擎：参数扰动 / 提示词改写 / 基因重组'],
        ['FitnessEvaluator', '多维度适应度评分（成功率/效率/用户反馈），预留 LLM 评分接口'],
        ['SelectionEngine', '选择策略：精英保留 / 锦标赛 / 轮盘赌'],
        ['EvolutionAudit', '完整 lineage 追溯与进化史查询'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('2.4 分析引擎 (engine)'),
    h.p('分析引擎提供数据处理和分析的全套能力，支持从自然语言到 SQL 的转换、多维聚合分析、时序预测和异常检测。'),

    h.h3('2.4.1 OLAP 多维分析'),
    h.p('DataCube 引擎支持四种 OLAP 操作：'),
    h.bullet('Drill-down / Roll-up：按维度层次聚合（省->市->区）'),
    h.bullet('Pivot：行 x 列交叉分析'),
    h.bullet('Slice：单维度切片'),
    h.bullet('Rank：排序取 Top-N'),
    h.p('聚合函数支持 SUM / AVG / COUNT / MIN / MAX。数据以二维数组传入，自动映射列名，支持过滤条件。'),

    h.h3('2.4.2 NL-to-SQL'),
    h.p('SQLGenerator 将自然语言查询转换为 SQL 语句。流程：自然语言 -> LLM 生成 SQL -> 语法验证 -> 参数化执行。支持 SELECT / WHERE / GROUP BY / ORDER BY / LIMIT。'),

    h.h3('2.4.3 时序预测'),
    h.p('TrendForecaster 基于 ARIMA 模型进行时序预测，支持季节性分解。可选安装 Prophet 作为高级预测后端。'),

    h.h3('2.4.4 异常检测'),
    h.p('AnomalyDetector 结合统计方法（3-sigma / IQR）和规则引擎进行异常检测。支持自定义规则和阈值。'),

    h.h3('2.4.5 可视化与报告'),
    h.bullet('ChartGenerator：生成柱状图 / 折线图 / 饼图 / 热力图（matplotlib 后端）'),
    h.bullet('ReportGenerator：自动生成周报 / 分析报告 / 预测报告 / 异常报告'),
    h.bullet('FlintChart：通过 Microsoft Flint 生成 30+ 种高级图表（AI 驱动布局）'),

    h.h2('2.5 RAG 知识库 (rag)'),
    h.p('检索增强生成（RAG）模块提供完整的知识库管理能力：'),
    h.bullet('TextSplitter：文本分块（按段落/句子/token），支持递归分块'),
    h.bullet('Embedder：向量化（sentence-transformers / Chroma 内置 embedding）'),
    h.bullet('VectorStore：向量存储（ChromaDB），FTS5 fallback 模式'),
    h.bullet('Retriever：混合检索（向量相似度 + BM25 关键词），交叉编码器重排序'),
    h.bullet('KBManager：知识库 CRUD，支持多知识库隔离'),
    h.bullet('FTS5Store：纯 FTS5 后端，无需安装 ChromaDB 即可使用'),

    h.h2('2.6 安全模块 (security)'),
    h.table({
      widths: [2200, 7000],
      header: ['模块', '职责'],
      rows: [
        ['RBAC', '基于角色的访问控制，3 角色 x 11 资源 x 4 操作的权限矩阵'],
        ['JWT', 'JWT 令牌签发/验证/刷新，支持 RS256/HS256'],
        ['SafeSubprocess', 'Shell-free 子进程执行，禁止 shell=True，shlex 分词'],
        ['HardenedSandbox', '加固沙箱，seccomp 系统调用过滤（Linux）'],
        ['PromptGuard', 'Prompt 注入防护，检测/过滤恶意提示词'],
        ['AuditLog', '审计日志，记录所有敏感操作'],
        ['Secrets', '密钥管理，环境变量加载 + 脱敏输出'],
        ['Vault', '加密保险库，Fernet 对称加密存储凭据'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('2.7 企业与多租户'),
    h.h3('2.7.1 企业功能 (enterprise)'),
    h.bullet('SSO：企业微信 / 飞书 / Google / Azure AD 四种 OAuth2 提供商'),
    h.bullet('审计导出：按时间/用户/操作类型筛选，导出 CSV/JSON'),
    h.bullet('计费：按 API 调用/token 用量计费，支持配额管理'),
    h.bullet('备份：JSON/SQL 备份，自动清理旧备份'),
    h.bullet('Webhook：事件订阅 + HMAC 签名验证'),

    h.h3('2.7.2 多租户 (multi_tenant)'),
    h.bullet('用户管理：注册/认证/角色分配'),
    h.bullet('组织隔离：租户间数据隔离'),
    h.bullet('RLS：行级安全（SQLite 视图 + PostgreSQL CREATE POLICY）'),
    h.bullet('速率限制：令牌桶算法，按租户/用户/IP 限流'),
    h.bullet('技能市场：租户间共享/交易技能'),
    h.bullet('协作仪表板：团队协作概览'),
  ];
}

function chapter3() {
  return [
    h.h1('第三章 功能详解', { bookmark: '_ch3' }),

    h.h2('3.1 内置技能 (29 个)'),
    h.p('GleanChwah 内置 29 个技能模块，覆盖通用工具、开发、文档、数据、文件、通信、系统、安全和多媒体九大类别。每个技能遵循统一的接口规范 (async def execute(params, context))，可独立调用或由 Agent 自动选择。'),

    h.table({
      widths: [1600, 2600, 5000],
      header: ['类别', '技能名称', '功能说明'],
      rows: [
        ['通用', 'calculator', '数学表达式求值（安全沙箱内执行）'],
        ['通用', 'weather', '查询任意位置的实时天气和预报'],
        ['通用', 'translate', '多语言文本翻译'],
        ['通用', 'web_search', 'HTTP 请求驱动的网络搜索'],
        ['开发', 'api_call', '向任意 URL 发送 GET/POST/PUT/DELETE 请求'],
        ['开发', 'code_execution', '在子进程沙箱中执行 Python/JavaScript/Shell 代码'],
        ['开发', 'db_query', '对 SQLite 数据库执行 SQL 查询'],
        ['开发', 'regex_tool', '正则表达式测试、匹配提取、文本替换'],
        ['开发', 'browser_automation', '浏览器自动化：截图、页面导航、内容提取'],
        ['开发', 'json_yaml_editor', '解析、查询、修改 JSON/YAML 文件'],
        ['文档', 'doc_processing', '读写/转换 DOCX/PDF/MD/HTML 文档'],
        ['文档', 'pdf_processing', 'PDF 合并、拆分、页面提取'],
        ['文档', 'markdown_render', 'Markdown 转 HTML（语法高亮）'],
        ['文档', 'knowledge_base', 'RAG 风格的文档索引和搜索（FTS5）'],
        ['文档', 'notes', '创建、搜索、管理持久化笔记'],
        ['数据', 'data_table', '读取/过滤/排序/聚合 CSV/Excel 数据'],
        ['数据', 'log_analyzer', '日志文件解析、异常提取、统计聚合'],
        ['数据', 'chart_gen', '生成柱状图/折线图/饼图（ASCII 或 HTML）'],
        ['文件', 'file_operations', '工作区内文件读写/删除/列表/搜索'],
        ['文件', 'file_format_convert', 'CSV/JSON/XML/YAML 格式互转'],
        ['文件', 'compress_tool', '创建/解压 ZIP/TAR/GZ 压缩包'],
        ['通信', 'email', '通过 IMAP/SMTP 发送和读取邮件'],
        ['通信', 'calendar', '创建、列出、管理日历事件'],
        ['通信', 'scheduled_tasks', '创建、列出、删除类 Cron 定时任务'],
        ['系统', 'system_info', '获取 CPU/内存/磁盘/进程信息'],
        ['系统', 'network_diag', 'Ping / DNS 查询 / Traceroute / 端口扫描'],
        ['安全', 'password_manager', 'Fernet 加密的凭据存储'],
        ['多媒体', 'image_processing', 'OCR 识别、格式转换、缩略图生成'],
        ['多媒体', 'flint_chart', 'AI 驱动的 30+ 种高级图表（Microsoft Flint）'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('3.2 专家套件 (7 个)'),
    h.p('专家套件是面向特定角色的技能预设组合，一键加载即可获得专业化的 Agent 配置。每个套件包含 6-7 个技能定义和角色化的系统提示词。'),

    h.table({
      widths: [2000, 1200, 6000],
      header: ['套件名称', '技能数', '适用角色与场景'],
      rows: [
        ['developer', '7', '全栈开发：代码生成/审查/调试/Git 操作'],
        ['data_analyst', '7', '数据分析：SQL 查询/统计分析/可视化/报告'],
        ['doc_engineer', '6', '技术文档：Markdown/API 文档/图表/模板'],
        ['ops', '7', 'DevOps：部署/容器/监控/CI-CD/系统管理'],
        ['pm', '7', '产品管理：PRD/路线图/用户故事/优先级'],
        ['operator', '7', '日常运维：自动化/通知/调度/例行任务'],
        ['supply_chain', '7', '供应链：库存/供应商/订单/物流分析'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('3.3 插件系统'),
    h.p('插件系统允许第三方扩展 GleanChwah 的能力。插件基于 SDK 开发，通过 plugin.json 声明元数据，支持从 PyPI 远程安装。'),

    h.h3('3.3.1 插件生命周期'),
    h.p('插件经历四个状态：discovered -> loaded -> activated -> deactivated。管理器自动扫描 ~/.gleanchwah/plugins/ 目录，发现插件后加载元数据，用户选择激活后才注入技能系统。'),

    h.h3('3.3.2 插件开发'),
    h.p('开发插件需要继承 PluginBase 基类，实现 on_load / on_activate / on_deactivate / on_unload 四个生命周期方法。PluginContext 提供对配置、技能系统、记忆、事件总线、模型工厂的访问。'),

    h.p('插件清单示例 (plugin.yaml)：'),
    h.bullet('name: 插件唯一标识'),
    h.bullet('version: 语义化版本号'),
    h.bullet('description: 插件描述'),
    h.bullet('entry_point: Python 模块路径 (module:Class)'),
    h.bullet('dependencies: pip 依赖列表'),
    h.bullet('min_gleanchwah_version: 最低兼容版本'),

    h.h3('3.3.3 协议适配器'),
    h.p('插件系统内置 MCP (Model Context Protocol) 和 SANA 两种协议适配器，允许接入外部工具生态。MCP 适配器可将任何 MCP 兼容的服务暴露为 GleanChwah 技能。'),

    h.h2('3.4 桌面应用'),
    h.p('GleanChwah 提供完整的桌面应用体验，由三层构成：'),

    h.h3('3.4.1 后端 API (FastAPI)'),
    h.p('52 个 REST 端点，覆盖核心交互、Agent 管理、技能/套件/插件管理、学习循环、分析引擎、文档/RAG、编排和系统管理。支持 SSE 流式响应（对话场景）和 CORS 跨域。'),

    h.h3('3.4.2 前端 UI (React)'),
    h.p('14 个 React 组件：'),
    h.table({
      widths: [3000, 6200],
      header: ['组件', '功能'],
      rows: [
        ['Sidebar', '侧边导航栏'],
        ['Dashboard', '监控仪表板（Agent 活动/记忆统计）'],
        ['ChatPanel', '对话面板（SSE 流式输出）'],
        ['AgentActivity', 'Agent 活动时间线'],
        ['AgentPanel', 'Agent 管理面板'],
        ['KnowledgeBase', '知识库管理界面'],
        ['DocumentViewer', '文档查看器'],
        ['SkillsStore', '技能商店'],
        ['OrchestratorDAG', '多 Agent 编排 DAG 可视化'],
        ['Settings', '设置面板'],
        ['SupplyChainDashboard', '供应链专用仪表板'],
        ['ArtifactsPanel', '产出物面板'],
        ['ErrorBoundary', '错误边界'],
        ['Toast', '通知组件'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h3('3.4.3 Electron 壳'),
    h.p('Electron 提供系统级集成：系统托盘、全局快捷键、桌面通知、单实例锁定、自动更新（electron-updater）。打包配置支持 Windows (NSIS)、Linux (AppImage) 和 macOS (dmg)。'),

    h.h2('3.5 文档流水线'),
    h.p('文档模块支持 PDF / DOCX / PPTX / XLSX / Markdown 五种格式的解析和处理：'),
    h.bullet('Parser：统一解析接口，自动识别文件格式，输出结构化文档对象'),
    h.bullet('Loader：文件加载器，支持本地文件和 URL 加载'),
    h.bullet('PostProcessor：后处理器，表格提取、图片提取、元数据清洗'),
    h.bullet('MinerU 集成：可选安装 MinerU 实现高精度 PDF 解析（含 OCR）'),
  ];
}

function chapter4() {
  return [
    h.h1('第四章 安装与部署', { bookmark: '_ch4' }),

    h.h2('4.1 环境要求'),
    h.table({
      widths: [2400, 6800],
      header: ['项目', '要求'],
      rows: [
        ['Python', '3.12 或更高版本'],
        ['Node.js', '18+ (桌面 UI 开发需要)'],
        ['操作系统', 'Windows / macOS / Linux'],
        ['内存', '最低 2GB，推荐 4GB+'],
        ['磁盘', '500MB（最小安装）/ 3GB+（含全部可选依赖）'],
        ['网络', '需要访问 LLM API（DeepSeek/OpenAI/Ollama）'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('4.2 源码安装'),
    h.p('从 Gitee 克隆仓库并安装：'),
    h.bullet('git clone https://gitee.com/koko0200/glean-chwah.git'),
    h.bullet('cd glean-chwah'),
    h.bullet('pip install -e .  (安装核心依赖)'),
    h.bullet('cp .env.example .env  (复制配置模板)'),
    h.bullet('编辑 .env，填入 LLM API Key'),

    h.h2('4.3 配置说明'),
    h.p('所有配置项使用 GLEANCHWAH_ 前缀，通过环境变量或 .env 文件加载。核心配置项：'),

    h.table({
      widths: [4000, 5200],
      header: ['环境变量', '说明'],
      rows: [
        ['GLEANCHWAH_LLM_PROVIDER', 'LLM 提供商：deepseek / openai / ollama / local'],
        ['GLEANCHWAH_LLM_API_KEY', 'LLM API 密钥'],
        ['GLEANCHWAH_LLM_BASE_URL', 'LLM API 基础 URL（可覆盖默认值）'],
        ['GLEANCHWAH_LLM_MODEL', '模型名称（默认 deepseek-v4-flash）'],
        ['GLEANCHWAH_LLM_MAX_TOKENS', '最大输出 token 数（默认 4096）'],
        ['GLEANCHWAH_LLM_TEMPERATURE', '生成温度（默认 0.7）'],
        ['GLEANCHWAH_DESKTOP_PORT', '前端 UI 端口（默认 5173）'],
        ['GLEANCHWAH_DESKTOP_API_PORT', '后端 API 端口（默认 8765）'],
        ['GLEANCHWAH_MEMORY_BACKEND', '记忆后端：sqlite / postgresql'],
        ['GLEANCHWAH_MEMORY_PATH', '记忆数据库路径'],
        ['GLEANCHWAH_LEARNING_ENABLED', '启用学习循环（默认 true）'],
        ['GLEANCHWAH_LEARNING_MIN_CONFIDENCE', '学习信号最低置信度（默认 0.6）'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('4.4 可选依赖组'),
    h.p('GleanChwah 采用按需安装策略，核心依赖精简（20 个），可选依赖按功能分组：'),

    h.table({
      widths: [1600, 7600],
      header: ['依赖组', '包含内容'],
      rows: [
        ['dev', 'pytest / pytest-asyncio / pytest-cov / pytest-mock'],
        ['docs', 'mkdocs / mkdocs-material / markdown'],
        ['heavy', 'statsmodels / prophet / chromadb / torch（500MB+）'],
        ['security', 'prometheus-client / opentelemetry-api / seccomp'],
        ['doc', 'openpyxl / python-docx / python-pptx / pymupdf / weasyprint / html2text'],
        ['ml', 'scikit-learn / sentence-transformers / easyocr / whisper / edge-tts'],
        ['vector', 'rank-bm25 / chromadb'],
        ['automation', 'selenium / pywinauto / Pillow'],
        ['db', 'asyncpg / alembic'],
        ['all', '安装以上全部依赖组'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.p('安装命令：'),
    h.bullet('pip install -e ".[dev]"  (开发环境)'),
    h.bullet('pip install -e ".[doc]"  (文档处理)'),
    h.bullet('pip install -e ".[heavy]"  (重型依赖：torch + chromadb)'),
    h.bullet('pip install -e ".[all]"  (全部依赖)'),
    h.bullet('gleanchwah install-deps basic / heavy / all  (CLI 按需安装)'),

    h.h2('4.5 运行模式'),

    h.h3('4.5.1 CLI 对话模式'),
    h.p('最简单的使用方式，在终端中直接与 Agent 对话：'),
    h.bullet('gleanchwah run  (启动交互式对话)'),
    h.bullet('gleanchwah run --agent analyst  (指定 Agent)'),
    h.bullet('gleanchwah run --model deepseek-v4-flash  (指定模型)'),

    h.h3('4.5.2 桌面模式'),
    h.p('双终端启动后端 API 和前端 UI：'),
    h.bullet('终端 1: python desktop/server/api.py  (后端 :8765)'),
    h.bullet('终端 2: cd desktop/ui && npm install && npm run dev  (前端 :5173)'),
    h.bullet('浏览器打开 http://127.0.0.1:5173'),

    h.h3('4.5.3 Docker 部署'),
    h.p('一键容器化部署：'),
    h.bullet('cp .env.example.docker .env  (使用 Docker 配置模板)'),
    h.bullet('编辑 .env，填入 GLEANCHWAH_LLM_API_KEY'),
    h.bullet('docker-compose up -d  (启动)'),
    h.bullet('curl http://127.0.0.1:8765/api/health  (健康检查)'),
    h.bullet('docker-compose down  (停止)'),

    h.p('多租户模式（含 PostgreSQL）：'),
    h.bullet('docker-compose --profile multi-tenant up -d'),

    h.h3('4.5.4 Helm Chart 部署'),
    h.p('Kubernetes 环境使用 Helm Chart 部署，配置文件位于 deploy/helm/gleanchwah/。'),

    h.h2('4.6 数据目录结构'),
    h.p('GleanChwah 的所有用户数据存储在 ~/.gleanchwah/ 目录下：'),
    h.table({
      widths: [3200, 6000],
      header: ['路径', '用途'],
      rows: [
        ['~/.gleanchwah/config.json', '用户配置（UI 设置、Agent 列表等）'],
        ['~/.gleanchwah/data/', '业务数据库（memory.db, business.db, audit.db）'],
        ['~/.gleanchwah/memories/', '记忆存储'],
        ['~/.gleanchwah/documents/', '上传的文档'],
        ['~/.gleanchwah/logs/', '运行日志'],
        ['~/.gleanchwah/plugins/', '已安装的插件'],
        ['~/.gleanchwah/skills/crystallized/', '学习循环结晶的技能'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),
  ];
}

function chapter5() {
  return [
    h.h1('第五章 API 参考', { bookmark: '_ch5' }),

    h.h2('5.1 API 概览'),
    h.p('GleanChwah 后端提供 52 个 REST API 端点，按功能域分为 8 组。所有端点以 /api 为前缀，默认监听 8765 端口。'),

    h.h2('5.2 核心接口'),

    h.h3('5.2.1 健康检查'),
    h.bullet('GET /api/health -- 返回服务状态、技能数量、内存统计'),

    h.h3('5.2.2 对话'),
    h.bullet('POST /api/chat -- 提交查询，返回 LLM + 工具的完整回复'),
    h.p('请求体：{"query": "用户输入", "agent_id": "default"}'),
    h.p('支持 SSE 流式响应（Accept: text/event-stream）'),

    h.h3('5.2.3 配置'),
    h.bullet('GET /api/config -- 读取当前配置'),
    h.bullet('PUT /api/config -- 更新配置（持久化到 config.json）'),

    h.h2('5.3 Agent 管理'),
    h.bullet('GET /api/agents -- 列出所有 Agent'),
    h.bullet('POST /api/agents -- 创建新 Agent'),
    h.bullet('DELETE /api/agents/{id} -- 删除 Agent'),
    h.bullet('POST /api/agents/{id}/switch -- 切换当前活跃 Agent'),
    h.bullet('GET /api/agents/activity -- Agent 活动时间线'),

    h.h2('5.4 技能、套件与插件'),
    h.bullet('GET /api/skills -- 列出技能（支持 category 过滤）'),
    h.bullet('GET /api/kits -- 列出专家套件'),
    h.bullet('POST /api/kits/{name}/apply -- 应用专家套件'),
    h.bullet('GET /api/plugins -- 已安装插件列表'),
    h.bullet('POST /api/plugins/{name}/load -- 加载插件'),
    h.bullet('POST /api/plugins/{name}/activate -- 激活插件'),
    h.bullet('POST /api/plugins/{name}/deactivate -- 停用插件'),
    h.bullet('DELETE /api/plugins/{name} -- 卸载插件'),
    h.bullet('GET /api/plugins/available -- 插件市场搜索（PyPI）'),
    h.bullet('POST /api/plugins/install -- 远程安装插件'),

    h.h2('5.5 学习循环'),
    h.bullet('GET /api/learning/traces -- 最近交互轨迹'),
    h.bullet('GET /api/learning/pending -- 待用户确认的技能提案'),
    h.bullet('POST /api/learning/accept/{name} -- 接受技能提案'),
    h.bullet('POST /api/learning/reject/{name} -- 拒绝技能提案'),
    h.bullet('GET /api/memory/search -- 搜索记忆（FTS5 + 向量）'),
    h.bullet('GET /api/memory/stats -- 记忆统计（总/L1/L2/L3）'),

    h.h2('5.6 分析引擎'),
    h.h3('5.6.1 OLAP 多维分析'),
    h.p('POST /api/engine/olap'),
    h.p('请求参数：'),
    h.table({
      widths: [2400, 6800],
      header: ['参数', '说明'],
      rows: [
        ['data', '二维数组，每行一条数据记录'],
        ['data_columns', '列名列表，与 data 每行位置对应'],
        ['measure', '要聚合的度量字段名'],
        ['rows', '行维度字段列表'],
        ['columns', '列维度字段列表（pivot 操作必填）'],
        ['filters', '过滤条件字典（可选）'],
        ['agg', '聚合函数：sum/avg/count/min/max（默认 avg）'],
        ['operation', '操作类型：drill/pivot/slice/rank（默认 drill）'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h3('5.6.2 其他分析接口'),
    h.bullet('POST /api/engine/sql -- 自然语言转 SQL'),
    h.bullet('POST /api/engine/forecast -- 时序预测（ARIMA）'),
    h.bullet('POST /api/engine/anomaly -- 异常检测'),
    h.bullet('GET /api/engine/quality -- 数据质量报告'),

    h.h2('5.7 文档与 RAG'),
    h.bullet('POST /api/document/parse -- 解析文档（PDF/DOCX/PPTX/XLSX）'),
    h.bullet('POST /api/document/extract -- 提取结构化数据'),
    h.bullet('GET /api/rag/kbs -- 列出知识库'),
    h.bullet('POST /api/rag/kbs -- 创建知识库'),
    h.bullet('DELETE /api/rag/kbs/{name} -- 删除知识库'),
    h.bullet('POST /api/rag/add -- 添加文档到知识库'),
    h.bullet('POST /api/rag/search -- 知识库搜索（混合检索）'),

    h.h2('5.8 编排与系统'),
    h.bullet('POST /api/orchestrate -- 多 Agent 编排执行'),
    h.bullet('GET /api/orchestrate/route -- 查看路由规则'),
    h.bullet('POST /api/install-deps -- 按需安装依赖组'),
    h.bullet('GET /api/install-deps/status -- 依赖安装状态'),
  ];
}

function chapter6() {
  return [
    h.h1('第六章 安全模型', { bookmark: '_ch6' }),

    h.h2('6.1 RBAC 权限矩阵'),
    h.p('GleanChwah 实现基于角色的访问控制（RBAC），定义三种角色和十一类资源的权限矩阵：'),

    h.table({
      widths: [2200, 1400, 1400, 1400, 2800],
      header: ['资源', 'admin', 'operator', 'viewer', '说明'],
      rows: [
        ['agents', 'CRUD', 'CR', 'R', 'Agent 管理'],
        ['skills', 'CRUD', 'CR', 'R', '技能管理'],
        ['knowledge_base', 'CRUD', 'CRU', 'R', '知识库'],
        ['documents', 'CRUD', 'CRU', 'R', '文档管理'],
        ['memory', 'CRUD', 'CR', 'R', '记忆系统'],
        ['config', 'RU', 'R', 'R', '系统配置'],
        ['users', 'CRUD', '---', '---', '用户管理'],
        ['plugins', 'CRUD', 'CR', '---', '插件管理'],
        ['learning', 'CRUD', 'CRU', 'R', '学习循环'],
        ['orchestration', 'CRUD', 'CRU', 'R', '多 Agent 编排'],
        ['audit', 'R', 'R', '---', '审计日志'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),
    h.p('C=Create, R=Read, U=Update, D=Delete。权限通过 FastAPI Depends 装饰器强制执行。'),

    h.h2('6.2 沙箱执行'),
    h.p('代码执行技能通过 SafeSubprocess 模块实现 shell-free 执行：'),
    h.bullet('禁止 shell=True：从架构层面消除命令注入'),
    h.bullet('shlex 分词：字符串命令自动拆分为 argv 列表'),
    h.bullet('seccomp 过滤（Linux）：可选安装 seccomp 包，对子进程施加系统调用黑名单'),
    h.bullet('输出截断：max_output_bytes 限制输出大小，防止内存溢出'),
    h.bullet('超时控制：timeout 参数防止恶意无限循环'),

    h.h2('6.3 FTS5 查询净化'),
    h.p('记忆系统的全文搜索使用白名单净化策略防止 FTS5 语法注入：'),
    h.bullet('白名单正则：仅允许中文/英文/数字/下划线'),
    h.bullet('Phrase-wrap：每个 token 用双引号包裹，禁用 FTS5 操作符'),
    h.bullet('空查询守卫：净化后为空则返回空结果集'),

    h.h2('6.4 JWT 认证'),
    h.p('JWTManager 支持 HS256 和 RS256 两种签名算法，提供令牌签发、验证、刷新和吊销。令牌载荷包含用户 ID、角色、组织 ID 和过期时间。'),

    h.h2('6.5 审计日志'),
    h.p('AuditLog 模块记录所有敏感操作（用户登录、权限变更、数据删除、插件安装等），支持按时间/用户/操作类型筛选和导出。'),
  ];
}

function chapter7() {
  return [
    h.h1('第七章 开发指南', { bookmark: '_ch7' }),

    h.h2('7.1 项目结构'),
    h.p('GleanChwah 的源码组织遵循模块化原则，每个子目录对应一个功能域：'),
    h.table({
      widths: [3000, 6200],
      header: ['目录', '内容'],
      rows: [
        ['gleanchwah/core/', '核心引擎：Agent / Memory / Skills / Orchestrator / EventBus'],
        ['gleanchwah/learning/', '学习循环：Tracker / Evaluator / Reflector / Crystallizer / Nudge / GEP'],
        ['gleanchwah/engine/', '分析引擎：OLAP / SQL / Forecast / Anomaly / Chart / Report'],
        ['gleanchwah/rag/', 'RAG 知识库：Splitter / Embedder / Retriever / VectorStore'],
        ['gleanchwah/document/', '文档流水线：Parser / Loader / PostProcessor'],
        ['gleanchwah/skills/builtin/', '29 个内置技能'],
        ['gleanchwah/security/', '安全模块：RBAC / JWT / Sandbox / PromptGuard / Audit'],
        ['gleanchwah/enterprise/', '企业功能：SSO / Audit / Billing / Backup / Webhook'],
        ['gleanchwah/multi_tenant/', '多租户：Users / Orgs / RLS / RateLimit / SkillMarket'],
        ['gleanchwah/plugin/', '插件系统：SDK / Installer / Manager / Adapters'],
        ['gleanchwah/observability/', '可观测性：Metrics / Tracing / Pool / Logging'],
        ['gleanchwah/tests/', '测试套件：44 个文件 / 725+ 测试用例'],
        ['desktop/', '桌面应用：FastAPI 后端 + React 前端 + Electron 壳'],
        ['skills/kits/', '7 个专家套件 (JSON)'],
        ['deploy/helm/', 'Helm Chart 部署配置'],
        ['examples/plugins/', '插件开发示例 (3 个)'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('7.2 代码质量'),
    h.p('项目通过三层质量保障：'),
    h.bullet('ruff：代码风格检查（E/F/I/B/UP/C4/SIM 规则集）'),
    h.bullet('mypy：类型检查（非严格模式，忽略缺失导入）'),
    h.bullet('pytest：725+ 测试用例，覆盖核心功能、API、安全、企业集成'),

    h.h2('7.3 测试'),
    h.p('运行测试套件：'),
    h.bullet('pytest gleanchwah/tests/ -v  (全部测试)'),
    h.bullet('pytest gleanchwah/tests/test_all.py -v  (核心功能)'),
    h.bullet('pytest gleanchwah/tests/test_deep.py -v  (深度集成)'),
    h.bullet('pytest gleanchwah/tests/ -k "security"  (安全相关)'),

    h.p('测试覆盖范围：'),
    h.table({
      widths: [4000, 5200],
      header: ['测试模块', '覆盖内容'],
      rows: [
        ['test_all.py', 'Agent / Memory / Skills / Orchestrator 核心流程'],
        ['test_deep.py', '深度集成：学习循环 / 编排 / 多 Agent'],
        ['test_enterprise_integration.py', 'SSO / 备份 / 审计 / Webhook'],
        ['test_phase4_security.py', 'RBAC / JWT / 沙箱 / Prompt 防护'],
        ['test_phase9_multitenant.py', '多租户 / RLS / 速率限制'],
        ['test_rag_modules.py', 'RAG 全链路：分块 / 嵌入 / 检索 / 向量存储'],
        ['test_safe_subprocess.py', 'Shell-free 执行 / shlex 分词'],
        ['test_gep.py', 'GEP 基因进化引擎七件套'],
        ['test_loop_lifecycle.py', '学习循环 5 阶段管道'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('7.4 CI/CD'),
    h.p('GitHub Actions quality-gate 工作流自动执行：'),
    h.bullet('ruff check -- 代码风格检查'),
    h.bullet('mypy -- 类型检查'),
    h.bullet('pytest -- 全量测试'),
    h.bullet('cyclonedx-bom -- 自动生成 SBOM（软件物料清单）'),

    h.h2('7.5 插件开发快速入门'),
    h.p('以 examples/plugins/ 下的示例插件为模板，开发步骤如下：'),
    h.bullet('1. 创建插件目录：~/.gleanchwah/plugins/my-plugin/'),
    h.bullet('2. 编写 plugin.yaml 清单文件（名称/版本/入口/依赖）'),
    h.bullet('3. 编写 plugin.py，继承 PluginBase，实现生命周期方法'),
    h.bullet('4. 在 on_activate 中注册自定义技能'),
    h.bullet('5. 通过 API 或 CLI 安装：POST /api/plugins/install'),

    h.p('项目内置 3 个示例插件供参考：'),
    h.bullet('data_quality_gate：数据质量门禁，入库前校验完整性/准确性/一致性'),
    h.bullet('report_scheduler：报告定时生成和分发'),
    h.bullet('supply_chain_monitor：供应链监控告警'),
  ];
}

function chapter8() {
  return [
    h.h1('第八章 开发路线图', { bookmark: '_ch8' }),

    h.h2('8.1 当前状态 (v0.5.0)'),
    h.table({
      widths: [4000, 1200, 5200],
      header: ['模块', '状态', '说明'],
      rows: [
        ['核心引擎', '95%', 'Agent / Memory / Skills / Orchestrator / EventBus'],
        ['桌面后端 API', '100%', '52 个 REST 端点全部验证通过'],
        ['内置技能', '100%', '29 个技能全部可加载运行'],
        ['专家套件', '100%', '7 个套件全部就绪'],
        ['学习循环', '90%', '5 阶段管道自动化测试通过'],
        ['插件系统', '90%', '市场 + pip 安装 + UI 安装标签页'],
        ['RAG 知识库', '100%', 'Chroma + FTS5 混合检索'],
        ['分析引擎', '100%', 'OLAP / SQL / Forecast / Anomaly / Chart / Report'],
        ['文档流水线', '100%', 'PDF / DOCX / PPTX / XLSX / MD'],
        ['沙箱执行器', '100%', 'Shell-free + seccomp'],
        ['桌面前端', '80%', '14 个 React 组件，待 npm run build 验证'],
        ['Electron 打包', '60%', 'NSIS / AppImage / dmg 配置就绪'],
        ['企业功能', 'WIP', 'SSO / 审计 / 计费骨架代码就绪，待真实场景验证'],
        ['多租户架构', 'WIP', '用户系统 / 组织隔离已实现，待验证'],
        ['安全模块', 'WIP', 'RBAC / JWT / 沙箱加固 / Prompt 防护已实现'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('8.2 后续规划'),
    h.bullet('Electron 生产打包：完成 NSIS / AppImage / dmg 三平台打包和自动更新'),
    h.bullet('企业功能验证：SSO 对接真实身份提供商，计费模块对接支付系统'),
    h.bullet('多租户验证：PostgreSQL RLS 在生产环境的性能和可靠性验证'),
    h.bullet('MCP 生态：扩展 MCP 协议适配器，接入更多外部工具生态'),
    h.bullet('性能优化：向量化批量检索、记忆压缩、技能索引优化'),
    h.bullet('国际化和本地化：多语言 UI 和技能提示词'),

    h.h2('8.3 版本历史'),
    h.table({
      widths: [1800, 7400],
      header: ['版本', '主要变更'],
      rows: [
        ['v0.1.0', '初始版本：核心 Agent + Memory + Skills + CLI'],
        ['v0.2.0', '学习循环 5 阶段管道 + GEP 基因进化引擎'],
        ['v0.3.0', '分析引擎 + RAG 知识库 + 文档流水线'],
        ['v0.4.0', '桌面应用（FastAPI + React + Electron）+ 插件系统'],
        ['v0.5.0', '安全加固（RBAC / RLS / SafeSubprocess）+ 企业功能 + 多租户 + 跨平台兼容性修复'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h1('附录', { bookmark: '_appendix' }),

    h.h2('A. CLI 命令参考'),
    h.table({
      widths: [4000, 5200],
      header: ['命令', '说明'],
      rows: [
        ['gleanchwah run', '启动交互式对话'],
        ['gleanchwah run --agent <id>', '指定 Agent 启动'],
        ['gleanchwah run --model <name>', '指定 LLM 模型'],
        ['gleanchwah run --verbose', '调试日志模式'],
        ['gleanchwah config', '查看/修改配置'],
        ['gleanchwah skills', '列出已注册技能'],
        ['gleanchwah agents', '列出已配置 Agent'],
        ['gleanchwah install-deps <group>', '安装可选依赖组'],
      ],
      headerColor: C.primary,
      altColor: C.light,
    }),

    h.h2('B. 依赖清单'),
    h.p('核心依赖（20 个）：pydantic, pydantic-settings, httpx, fastapi, uvicorn, sqlalchemy, aiosqlite, pyyaml, jinja2, python-dotenv, cryptography, jieba, python-jose, python-multipart, sse-starlette, tenacity, python-dateutil, structlog, rich, websockets'),
    h.p('可选依赖（8 组）：dev / docs / heavy / security / doc / ml / vector / automation / db / all'),

    h.h2('C. 相关链接'),
    h.bullet('代码仓库: https://gitee.com/koko0200/glean-chwah.git'),
    h.bullet('问题反馈: https://gitee.com/koko0200/glean-chwah/issues'),
    h.bullet('开源协议: MIT License (c) 2026'),

    h.spacer(600),
    h.divider(C.accent),
    h.spacer(200),
    h.p('GleanChwah -- 可扩展的通用 AI Agent 框架', { size: 24, bold: true, color: C.primary, align: 'center' }),
    h.spacer(100),
    h.p('文档版本: v0.5.0  |  生成日期: 2026-07-26', { size: 20, color: C.text, align: 'center' }),
  ];
}

h.build({
  sections: [
    { noPageNumber: true, children: coverSection() },
    { ...hf, children: tocSection() },
    { ...hf, children: [...chapter1(), ...chapter2()] },
    { ...hf, children: [...chapter3(), ...chapter4()] },
    { ...hf, children: [...chapter5(), ...chapter6()] },
    { ...hf, children: [...chapter7(), ...chapter8()] },
  ],
}, [
  { type: 'coverColor', colors: ['1A5276', '2E86C1'], direction: 'vertical' },
]);
