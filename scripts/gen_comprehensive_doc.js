const path = require('path');
const h = require(path.join(process.env.SKILL_PATH, 'docx', 'scripts', 'docx-helper'))({
  fonts: { heading: 'SimHei', body: 'SimSun', english: 'Times New Roman' },
  sizes: { h1: 36, h2: 30, h3: 26, body: 22, small: 20 },
  colors: { primary: '1A5276', accent: '2E86C1', text: '2C3E50', light: 'EBF5FB', border: 'D5DBDB' },
  page: { width: 11906, height: 16838, margins: { top: 1440, bottom: 1440, left: 1440, right: 1440 } },
  indent: 480,
});
const C = h.colors;
const hf = h.headerFooter('GleanChwah（拾遗）项目全景技术文档');

function coverSection() {
  return [
    h.spacer(3000),
    h.p('GleanChwah', { size: 56, bold: true, color: C.primary, align: 'center' }),
    h.p('（拾遗）', { size: 36, color: C.accent, align: 'center' }),
    h.spacer(400),
    h.p('项目全景技术文档', { size: 32, bold: true, color: C.text, align: 'center' }),
    h.spacer(200),
    h.p('模块详解 · 技能目录 · 开发需求 · 开发文档 · 进度档案 · 实施档案', { size: 20, color: '7F8C8D', align: 'center' }),
    h.spacer(1200),
    h.p('版本 v0.4.0', { size: 22, color: C.text, align: 'center' }),
    h.p('2026-07-27', { size: 22, color: C.text, align: 'center' }),
    h.spacer(600),
    h.p('仓库：https://gitee.com/koko0200/glean-chwah.git', { size: 18, color: '7F8C8D', align: 'center' }),
    h.p('92 commits · 244 Python files · 900 tests · 73 API endpoints', { size: 18, color: '7F8C8D', align: 'center' }),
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
    h.h1('第一章 项目总览'),

    h.h2('1.1 项目定位'),
    h.p('GleanChwah（拾遗）是一个跨平台桌面 AI Agent 框架，对标微软 UFO² AgentOS，目标是成为开源界评分最高的通用 Agent 运行时。名称寓意：拾遗补缺，智达万象。英文名 GleanChwah（Glean 拾取 + Chwah 青花）。'),
    h.p('核心使命：让 AI Agent 像操作系统一样运行——任务可被分解、调度、执行、回溯；操作可 API 精准执行、可 GUI 通用兜底；技能可自我进化、受用户硬门控保护；生态可通过统一接口与主流开源项目互操作。'),

    h.h2('1.2 目标用户与场景'),
    h.table({
      widths: [3000, 4000, 3000],
      header: ['用户画像', '核心需求', '对应能力'],
      rows: [
        ['数据分析师', '自然语言生成图表/报表', 'Chart Engine + Pandas'],
        ['办公自动化用户', '跨应用任务（Excel→邮件）', 'Puppeteer + AppAgent'],
        ['开发者', '可扩展的 Agent 框架', '插件系统 + MCP 适配器'],
        ['隐私敏感用户', '本地运行、数据不出机', '本地 LLM + 加密存储'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('1.3 技术栈总览'),
    h.table({
      widths: [2500, 4000, 3500],
      header: ['层级', '技术选型', '说明'],
      rows: [
        ['语言', 'Python 3.12+', '核心引擎'],
        ['API 框架', 'FastAPI + Uvicorn', 'REST + SSE 流式输出'],
        ['数据模型', 'Pydantic v2', '类型安全'],
        ['存储', 'SQLite + aiosqlite', '轻量嵌入式，FTS5 全文搜索'],
        ['鉴权加密', 'HMAC-SHA256 + AES-256-GCM', 'JWT + Vault 加密存储'],
        ['桌面壳', 'Electron + React + Vite', '跨平台 UI'],
        ['GUI 自动化', 'pywinauto + UIA', 'Windows 优先，跨平台抽象'],
        ['LLM 提供商', 'DeepSeek / OpenAI / Ollama', '多模型路由 + 回退链'],
        ['RAG', 'Chroma + BGE + FTS5', '向量检索 + 关键词混合'],
        ['部署', 'Docker + Nginx + Prometheus', '容器化 + 监控'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('1.4 代码规模'),
    h.table({
      widths: [4000, 5500],
      header: ['指标', '数值'],
      rows: [
        ['Python 文件数', '238 个'],
        ['Python 总行数', '~46,500 行'],
        ['内置技能数', '29 个'],
        ['测试文件数', '53 个'],
        ['测试用例数', '900 passed, 4 skipped'],
        ['顶层模块', '16 个'],
        ['API 端点', '73 个'],
        ['提交记录', '92 commits'],
        ['安全测试', '72 个（OWASP Top 10 + SSO 集成）'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('1.5 顶层模块一览'),
    h.p('项目包含 17 个顶层模块，按职责分为以下几层：'),
    h.table({
      widths: [2500, 3500, 3500],
      header: ['层级', '模块', '职责'],
      rows: [
        ['核心引擎', 'core', 'Agent 运行时、状态机、黑板、Puppeteer、编排器'],
        ['核心引擎', 'agents', '应用专属 Agent 模板（Excel/Chrome/Word/Outlook）'],
        ['数据层', 'data', '业务数据库 Schema、Repository、FTS5 分词'],
        ['文档处理', 'document', 'MinerU 文档解析、AI 后处理'],
        ['分析引擎', 'engine', 'OLAP、预测、异常检测、数据质量、图表生成'],
        ['企业功能', 'enterprise', 'SSO、计费、审计、速率限制、备份、Webhook'],
        ['学习进化', 'learning', '学习循环、GEP 基因进化、Nudge 门控'],
        ['多租户', 'multi_tenant', '用户/组织管理、RLS、技能市场、协作面板'],
        ['可观测性', 'observability', '日志、指标、连接池、链路追踪'],
        ['插件系统', 'plugin', '插件发现/加载/激活、MCP 适配器'],
        ['RAG', 'rag', '知识库管理、向量存储、检索器、重排序'],
        ['安全', 'security', 'JWT、RBAC、Vault、沙箱、提示注入防护'],
        ['沙箱', 'sandbox', '隔离子进程执行'],
        ['技能', 'skills', '29 个内置技能 + 结晶技能'],
        ['桌面', 'desktop', 'FastAPI 服务、Electron、React UI'],
        ['脚本', 'scripts', '依赖安装、UI 嵌入、PG 迁移'],
        ['语音', 'speech', 'TTS 语音合成 + STT 语音识别'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
  ];
}

function chapter2() {
  return [
    h.h1('第二章 核心引擎层（gleanchwah/core）'),
    h.p('核心引擎层是 GleanChwah 的心脏，包含 Agent 运行时、有限状态机、黑板通信、混合执行层、多 Agent 编排、事件总线、记忆系统、技能注册、插件管理和跨设备同步等核心组件。本章按四大子层组织：运行时核心 → FSM 三件套 → 编排与规划 → 基础设施。'),

    // ════════════════════════════════════════════════════════════════
    // 2.1 运行时核心
    // ════════════════════════════════════════════════════════════════
    h.h2('2.1 运行时核心'),

    h.h3('2.1.1 UnifiedAgent（agent.py）'),
    h.p('UnifiedAgent 是整个框架的中央运行时，将 LLM 调用、记忆操作、技能执行和学习反馈编排为连贯的执行流程。它是所有用户交互的统一入口，同时支持流式（SSE）和非流式两种模式。'),
    h.p('构造参数：'),
    h.bullet('config: AgentConfig — Agent 配置（id、model_provider、model、system_prompt、learning_enabled 等）'),
    h.bullet('model_factory: ModelFactory — LLM 抽象层实例'),
    h.bullet('memory: UnifiedMemory — 记忆系统实例（可为 None）'),
    h.bullet('skills: SkillSystem — 技能注册表实例'),
    h.bullet('event_bus: EventBus — 事件总线实例'),
    h.bullet('learning_loop: LearningLoop — 可选的学习循环实例'),
    h.p('执行流程（run 方法）：_prepare → _llm_chat → _execute_tool_calls → _finalize。'),
    h.bullet('_prepare(query, context)：前置准备 — 守卫检查（_running 防止重入）、检索相关记忆（_search_memories，top_k=3）、构建系统提示（_build_system_prompt：config + context + memories + 可用技能列表 + 响应格式说明）、组装 LLM 消息列表（_build_messages：system + history[-10:] + user）'),
    h.bullet('_llm_chat(messages)：调用 model_factory.chat() 获取 LLM 响应，返回 (response_text, tokens_used)'),
    h.bullet('_execute_tool_calls(tool_calls)：解析并执行工具调用，每个工具调用完成后发布 Event.TOOL_CALL 事件'),
    h.bullet('_finalize(query, response, executed, ...)：后置处理 — 构建 ExecutionTrace、异步触发学习循环评估（confidence >= 0.6 时发布 Event.LEARNING_SIGNAL）、持久化交互到记忆（layer="L1"）、更新对话历史、发布 Event.INTERACTION_END 事件'),
    h.p('流式模式（run_stream）：与 run() 共享 _prepare/_finalize 管道，但 _llm_chat 替换为 _llm_chat_stream，逐块 yield 文本片段。完成后 yield "__DONE__" 标记，结果存储在 _last_result 属性中。token 用量从 model_factory.last_usage 获取。'),
    h.p('代码示例 — 基本用法：'),
    h.p('agent = UnifiedAgent(config=cfg, model_factory=factory, memory=mem, skills=skills, event_bus=bus)'),
    h.p('result = await agent.run("今天天气如何？")'),
    h.p('print(result.response)  # LLM 回复文本'),
    h.p('print(result.trace.success)  # 执行是否成功'),
    h.p('print(result.memory_ids)  # 写入的记忆 ID 列表'),
    h.p('代码示例 — 流式用法：'),
    h.p('async for chunk in agent.run_stream("请分析销售数据")：'),
    h.p('    if chunk == "__DONE__": break'),
    h.p("    print(chunk, end='', flush=True)"),
    h.p('# 最终结果：agent._last_result'),
    h.p('其他方法：reset_history() 清空对话历史；history 属性返回历史副本；_build_system_prompt() 动态组装系统提示（包含记忆、上下文和可用技能）；_parse_tool_calls() 从 LLM 响应中解析工具调用（```tool 代码块格式）。'),
    h.p('异常处理策略（分层容错，按严重度递进）：'),
    h.bullet('重入守卫（_prepare）：若 _running 为 True，直接抛出 RuntimeError("Agent is already running a query")，防止并发执行导致状态混乱'),
    h.bullet('记忆检索容错（_search_memories）：try/except 包裹 memory.search()，失败时 warning 日志 + 返回空列表，不影响后续 LLM 调用——记忆缺失不应阻断主流程'),
    h.bullet('LLM 调用（run 模式，_llm_chat）：try/except 包裹 model_factory.chat()，失败时 error 日志并重新抛出异常，由上层 run() 的 except 捕获并构建错误 ExecutionTrace'),
    h.bullet('LLM 流式调用（run_stream 模式，_llm_chat_stream）：try/except 包裹 model_factory.chat_stream()，失败时不抛异常，而是 yield 一条 [Error: ...] 文本片段，实现优雅降级——流式场景下用户已开始接收输出，中断会导致体验断裂'),
    h.bullet('工具执行容错（_execute_tool_call）：技能未找到时设置 tc.error 并 warning 日志，不抛异常；技能 run() 失败时设置 tc.error 并 exception 日志，不抛异常——单个工具失败不应阻断其他工具或整个交互'),
    h.bullet('学习循环容错（_run_learning_loop）：try/except 包裹 learning_loop.evaluate()，失败时 exception 日志但不抛异常——学习是可选增强功能，失败不影响业务流程'),
    h.bullet('事件发布容错（_publish_event）：try/except 包裹 event_bus.publish()，失败时 exception 日志但不抛异常——事件总线是旁路通知机制，失败不应影响主执行流'),
    h.bullet('顶层兜底（run / run_stream）：except Exception 捕获所有未处理的异常，logger.exception 记录完整堆栈，构建包含 error 字段的 ExecutionTrace，然后重新抛出；finally 块无论成功或失败都将 _running 重置为 False，确保 Agent 不会卡在锁定状态'),
    h.p('设计原则：记忆、学习、事件等旁路子系统采用「失败静默 + 日志记录」策略，不阻断主流程；LLM 调用和工具执行等核心路径的错误被捕获到 ExecutionTrace.error 和 ToolCall.error 字段中，供调用方检查；_running 标志通过 finally 块保证始终被释放，避免资源锁死。'),

    h.h3('2.1.2 AgentManager（agent_manager.py）'),
    h.p('线程安全的多 Agent 生命周期管理器。每个 Agent 拥有唯一 ID，配置存储在 SQLite 表中。'),
    h.p('核心方法：create() 创建新 Agent 并返回 ID；get() 按 ID 查询；update() 修改配置；delete() 删除；list_all() 列出全部；find_by_role() 按角色筛选；find_by_capability() 按能力匹配；switch() 切换活跃 Agent。支持数据库 Schema 自动迁移（_ensure_schema）。'),

    h.h3('2.1.3 Bootstrap（bootstrap.py）'),
    h.p('共享引导模块，是初始化整个 GleanChwah 技术栈的唯一入口。被 CLI 和 API 服务共同调用，避免重复初始化代码。'),
    h.p('bootstrap(data_dir) 函数返回 AppContext 容器，包含 12 个已初始化的子系统实例：'),
    h.bullet('config — 从配置文件/环境变量加载的配置字典'),
    h.bullet('event_bus — EventBus 实例'),
    h.bullet('memory — UnifiedMemory 实例（~/.gleanchwah/memories/）'),
    h.bullet('model_factory — ModelFactory 实例（按配置初始化 provider 和 api_key）'),
    h.bullet('skill_system — SkillSystem 实例（~/.gleanchwah/data/skills.db）'),
    h.bullet('agent_manager — AgentManager 实例（~/.gleanchwah/data/agents.db）'),
    h.bullet('expert_kits — ExpertKits 实例（自动 scan_directory 加载内置技能包）'),
    h.bullet('plugin_manager — PluginManager 实例'),
    h.bullet('learning_loop — LearningLoop 实例（含 Tracker/Evaluator/Reflector/Crystallizer/Nudge 五阶段）'),
    h.bullet('tracker — Tracker 实例（~/.gleanchwah/data/traces.db）'),
    h.bullet('repo — Repository 实例（统一 CRUD 层）'),
    h.bullet('orchestrator — OrchestratorAgent 实例（注入上述全部依赖）'),
    h.p('AppContext 还提供便捷引用 nudge（= learning_loop.nudge）。bootstrap 会自动创建目录结构：data/、memories/、documents/、logs/、plugins/、skills/crystallized/。'),
    h.p('代码示例：'),
    h.p('from gleanchwah.core.bootstrap import bootstrap'),
    h.p('ctx = bootstrap()  # 一行初始化全部子系统'),
    h.p('result = await ctx.orchestrator.route("帮我分析数据")'),

    // ════════════════════════════════════════════════════════════════
    // 2.2 FSM 三件套
    // ════════════════════════════════════════════════════════════════
    h.h2('2.2 FSM 三件套（fsm/）'),
    h.p('借鉴微软 UFO² 的 HostAgent FSM 设计，独立实现的四组件：状态机、黑板、混合执行层和生命周期桥接器。'),

    h.h3('2.2.1 TaskFSM（state_machine.py）'),
    h.p('7 个明确定义的状态，完整覆盖任务生命周期：'),
    h.bullet('IDLE — 空闲，等待新任务提交'),
    h.bullet('PARSING — 解析用户输入，理解意图'),
    h.bullet('DISPATCHING — 分派任务到合适的 Agent 或技能'),
    h.bullet('EXECUTING — 执行中，可能产出结果或需要更多输入'),
    h.bullet('AWAITING_INPUT — 等待用户补充信息（可回到 EXECUTING 继续）'),
    h.bullet('COMPLETED — 任务完成（可回到 IDLE 开启新任务）'),
    h.bullet('FAILED — 执行失败（可回到 IDLE 重试）'),
    h.p('状态转换守卫：ALLOWED_TRANSITIONS 字典定义合法转换路径，非法转换抛出 InvalidTransitionError。每次转换生成 TransitionRecord（含 source、target、reason、timestamp、duration_ms），形成完整可回溯的执行轨迹。支持 on_enter/on_exit 钩子回调，以及人类可读的轨迹格式化输出。'),
    h.p('代码示例：'),
    h.p('fsm = TaskFSM()'),
    h.p('fsm.transition(State.PARSING, reason="user submitted query")'),
    h.p('fsm.transition(State.DISPATCHING, reason="intent parsed")'),
    h.p('print(fsm.trajectory())  # 人类可读的执行轨迹'),

    h.h3('2.2.2 Blackboard（blackboard.py）'),
    h.p('Agent 间全局黑板通信机制。特性：命名空间隔离（每个子任务独立命名空间）、读写历史追踪（AccessRecord 可回放）、观察者模式（watch 值变更通知）、TTL 过期策略。线程安全的键值存储。'),

    h.h3('2.2.3 Puppeteer（puppeteer.py）'),
    h.p('统一混合执行层。API 优先策略：API 可处理则用 API（精准高效），API 不可处理或失败时转 GUI（通用兜底）。支持三种执行路径：API（APIBackend）、GUI（GUIBackend）、指定优先路径。提供执行历史和统计。'),

    h.h3('2.2.4 TaskLifecycleBridge（__init__.py）'),
    h.p('Orchestrator 任务状态与 FSM 生命周期的桥接器。将 Orchestrator 的任务执行流程驱动为 FSM 状态流转，使一次任务执行产生完整、可回溯的 FSM 轨迹。提供 start_parsing()、start_dispatch()、start_execute()、complete()、fail()、await_input() 等便捷方法，内部调用 fsm.transition() 并附带 reason 参数。'),

    // ════════════════════════════════════════════════════════════════
    // 2.3 编排与规划
    // ════════════════════════════════════════════════════════════════
    h.h2('2.3 编排与规划'),

    h.h3('2.3.1 OrchestratorAgent（orchestrator.py）'),
    h.p('多 Agent 编排引擎，负责将用户请求路由到最合适的 Agent 或技能。'),
    h.p('构造参数：agents（AgentManager）、skill_registry（SkillSystem）、model_factory、memory、event_bus、learning_loop。'),
    h.p('任务路由采用混合评分策略：关键词匹配（关键词命中率）+ 能力匹配（Agent 声明的能力与请求的相关度）。route() 为同步路由，route_async() 为异步路由（可计算嵌入相似度提升匹配精度）。handoff() 实现任务交接协议，将任务从当前 Agent 移交给目标 Agent。'),
    h.p('TaskGraph 有向无环图管理复杂工作流的子任务依赖，支持并行执行无依赖的子任务、串行执行有依赖的子任务。'),
    h.p('代码示例：'),
    h.p('agent_id = orchestrator.route("帮我处理Excel数据")  # 返回最佳 Agent ID'),
    h.p('result = await orchestrator.handoff(agent_id, task)  # 交接执行'),

    h.h3('2.3.2 SpeculativePlanner（planner/speculative.py）'),
    h.p('批量多步规划器。借鉴 UFO² 的 Speculative Planner 设计，将 LLM 调用从"逐步询问"改为"一次生成 3-5 步计划再批量执行"，减少 LLM 调用频率 >= 30%。'),
    h.p('核心方法：plan(query, max_steps) 调用 LLM 生成多步执行计划（ExecutePlan），每步类型可为 skill/agent/conditional/wait/parallel；execute(plan, executor) 执行计划，支持串行和并行模式，自动解析步骤间依赖，逐步验证执行结果并在失败时动态重规划。'),

    // ════════════════════════════════════════════════════════════════
    // 2.4 基础设施
    // ════════════════════════════════════════════════════════════════
    h.h2('2.4 基础设施'),

    h.h3('2.4.1 EventBus（event_bus.py）'),
    h.p('线程安全的发布/订阅事件总线，是框架的中枢神经系统。组件通过类型化 Event 对象通信，无需直接耦合。'),
    h.p('核心方法：subscribe(event_type, handler) 订阅事件；unsubscribe(event_type, handler) 取消订阅；publish(event) 发布事件。支持前置拦截器（add_before_interceptor / remove_before_interceptor）和后置拦截器（add_after_interceptor / remove_after_interceptor），拦截器可修改或取消事件。每个处理器在独立的 try/except 中运行，错误隔离不级联——一个处理器失败不会影响其他处理器或事件发布者。'),
    h.p('代码示例：'),
    h.p('bus = EventBus()'),
    h.p('bus.subscribe(Event.TOOL_CALL, lambda e: print(f"Tool: {e.data[\'name\']}"))'),
    h.p('bus.publish(Event(Event.INTERACTION_END, {"agent_id": "a1", "success": True}))'),

    h.h3('2.4.2 UnifiedMemory（memory.py）'),
    h.p('多层记忆系统，基于 SQLite FTS5 全文搜索。四层记忆架构（L0-L3），每层有不同的持久化策略和用途：'),
    h.bullet('L0 — 日记/草稿（Daily notes / Scratchpad）：临时记录、中间结果、调试信息，生命周期最短'),
    h.bullet('L1 — 会话上下文（Session context）：当前对话的交互记录，Agent._ingest_memory() 默认写入此层'),
    h.bullet('L2 — 持久摘要（MEMORY.md）：经提炼的长期记忆摘要，跨会话保留'),
    h.bullet('L3 — 用户画像（USER.md）：永久性的用户偏好和个人信息，永不过期'),
    h.p('存储后端为 SQLite + FTS5 虚拟表。写入时通过触发器自动同步到 FTS5 索引（memory_fts_insert 触发器），删除和更新由 Python 代码显式处理（FTS5 不支持触发器内 DELETE/UPDATE 操作）。'),
    h.p('核心方法：ingest(content, source, layer="L1") 存储记忆条目并返回 row_id；search(query, top_k=5, layers=None) 全文搜索，返回按相关度排序的结果列表（支持按层过滤）；forget(entry_id) 删除指定记忆（同步清理 FTS5 索引）；count(layers=None) 统计条目数；update(entry_id, content) 更新内容。'),
    h.p('代码示例：'),
    h.p('mem = UnifiedMemory(memory_dir="~/.gleanchwah/memories")'),
    h.p("mid = mem.ingest('用户偏好简洁回复', source='system', layer='L3')"),
    h.p('results = mem.search("用户偏好", top_k=3)'),
    h.p('for r in results: print(r.content, r.layer, r.score)'),

    h.h3('2.4.3 ModelFactory（models.py）'),
    h.p('统一 LLM 抽象层，使用 @dataclass 定义，支持多个提供商：'),
    h.bullet('deepseek — DeepSeek API（默认，base_url: https://api.deepseek.com）'),
    h.bullet('openai — OpenAI 兼容 API（base_url: https://api.openai.com/v1）'),
    h.bullet('ollama — 本地 Ollama 服务（base_url: http://localhost:11434）'),
    h.bullet('local — 本地 llama.cpp OpenAI 兼容 server（base_url: http://127.0.0.1:8399/v1，用于 GEP 自我调教）'),
    h.bullet('mock — 测试用模拟提供商（不发起真实网络请求）'),
    h.p('连接池管理：_get_client() 方法懒创建 httpx.AsyncClient 实例并跨调用复用，避免每次请求的 TCP 握手 + TLS 协商开销。配置参数：max_connections=20、max_keepalive_connections=10、keepalive_expiry=30s、timeout=DEFAULT_TIMEOUT（connect=10s）。当事件循环发生变化时（如跨测试会话），自动丢弃旧客户端并创建新实例绑定当前事件循环。aclose() 方法显式关闭客户端（应用关闭时调用）。'),
    h.p('核心方法：chat(provider, model, messages, fallback_providers=None) 异步聊天补全，内置重试机制（MAX_RETRIES 次重试）和回退链（主 provider 失败后按序尝试 fallback_providers，未指定时自动添加 openai 作为回退）；chat_stream(provider, model, messages) 流式输出，逐块 yield 文本；embed(provider, model, text) 文本嵌入。last_usage 属性返回最近一次调用的 token 用量统计。'),
    h.p('代码示例：'),
    h.p('factory = ModelFactory(api_keys={"deepseek": "sk-..."})'),
    h.p('reply = await factory.chat("deepseek", "deepseek-chat", ['),
    h.p('    {"role": "user", "content": "Hello"}'),
    h.p('])'),
    h.p('# 使用回退链：主 provider 失败时自动尝试 openai'),
    h.p('reply = await factory.chat("deepseek", "deepseek-chat", msgs,'),
    h.p('    fallback_providers=["openai"])'),
    h.p('await factory.aclose()  # 应用关闭时释放连接'),

    h.h3('2.4.4 SkillSystem（skills.py）'),
    h.p('线程安全的技能注册表，带状态自动转换。技能状态生命周期：active → stale → archived。'),
    h.p('状态自动转换规则：STALE_DAYS=30（超过 30 天未使用的 active 技能转为 stale）、ARCHIVE_DAYS=90（超过 90 天未使用的 stale 技能转为 archived）。auto_transition() 方法执行批量状态检查和转换。'),
    h.p('核心方法：register(skill) 注册技能；get(name) 按名查询；list() 列出全部；list_active() 列出活跃技能；search(keyword) 关键词搜索；activate(name) 激活技能；archive(name) 归档技能；record_usage(name) 记录使用（更新 use_count 和 last_used_at）；scan_directory(dir_path) 扫描目录自动注册技能。'),
    h.p('内置 SkillMarket 技能市场（class SkillMarket）：支持用户评分（rate）、评论（comment）、有用投票（vote_helpful）和 Top 技能排行（top_rated）。'),

    h.h3('2.4.5 PluginManager（plugin_manager.py）'),
    h.p('插件发现、安装、激活和管理中心。插件生命周期：discovered → loaded → activated → deactivated。'),
    h.p('四层安全门控（install_from_pip 管道）：'),
    h.bullet('第一层 — 命名空间白名单（NAMESPACE_ALLOWLIST）：仅允许安装 first-party 命名空间（如 gleanchwah-plugin-*）的插件，拒绝任意第三方包'),
    h.bullet('第二层 — 静态安全扫描（_static_safety_scan）：扫描插件源码中的危险调用（eval/exec/os.system/subprocess 等），发现则拒绝安装'),
    h.bullet('第三层 — 签名验证（verify_plugin_signature）：HMAC-SHA256 签名验证，使用 hmac.compare_digest 常量时间比较防止时序攻击，签名缺失或不匹配则拒绝安装'),
    h.bullet('第四层 — 隔离虚拟环境（install_into_isolated_venv）：将插件安装到独立 venv，与宿主环境隔离，通过 --target 参数指定安装路径'),
    h.p('其他方法：install_from_dir(path) 从本地目录安装；discover() 发现可用插件；load(name) 加载插件；activate(name) 激活插件；deactivate(name) 停用插件；list_plugins() 列出全部插件及状态。'),

    h.h3('2.4.6 ExpertKits（expert_kits.py）'),
    h.p('预配置技能包，按职业角色（开发者、数据分析师、产品经理等）策划技能集合。支持从 JSON 文件加载和程序化注册。scan_directory() 扫描内置技能包目录。apply(skill_system) 方法将技能包应用到技能系统，批量创建技能。'),

    h.h3('2.4.7 Protocols（protocols.py）'),
    h.p('结构化类型协议（typing.Protocol），为核心抽象定义运行时可检查的接口（@runtime_checkable）。'),
    h.bullet('ModelFactory 协议：定义 chat(provider, model, messages, **kwargs) -> str 方法签名，使任何具有兼容 chat 方法的对象可替代 ModelFactory'),
    h.bullet('MemoryBackend 协议：定义 ingest(content, source, layer="L1") -> int 和 search(query, top_k=5, layers=None) -> list 方法签名，与 UnifiedMemory 的公共接口对齐'),
    h.p('这些协议替代了 ad-hoc Any 类型标注，使静态分析工具和 IDE 能够验证组件接线的正确性。'),

    h.h3('2.4.8 SyncClient（sync_client.py）'),
    h.p('跨设备状态同步，基于 WebSocket 实时同步。借鉴 Omi 的跨设备记忆同步设计。'),
    h.p('SyncHub 轻量级中心 Hub，管理客户端连接和消息广播。SyncClient 客户端连接 Hub，发布/订阅变更。'),
    h.p('特性：自动重连（_reconnect，指数退避策略，最多 5 次重试）；心跳保活（_heartbeat，每 30s 发送 ping，连接断开时自动触发重连）；connect_sync() 同步连接入口（内部创建事件循环）；connected 属性检查连接状态。线程安全事件回调。CRDT 风格增量合并。'),

    h.h3('2.4.9 UIA 控件识别（uia/）'),
    h.p('Windows UI Automation 封装，借鉴 UFO² 的 UIA + 视觉融合设计。'),
    h.p('UIAController：通过 pywinauto 封装 UIA 能力，提供控件树遍历、元素查找、操作执行。VisualRecognizer：视觉识别回退，截图 + 模板匹配定位控件。HybridController：UIA 优先 + 视觉兜底的融合控制器。'),
    h.p('backend.py 提供跨平台抽象层：DesktopBackend 协议定义统一接口，LinuxATSPIBackend（Linux AT-SPI 占位）、MacOSA11yBackend（macOS Accessibility 占位）、create_backend() 工厂方法按操作系统创建合适后端。'),

    h.h3('2.4.10 VirtualDesktop（virtual_desktop.py）'),
    h.p('PiP 虚拟桌面隔离。借鉴 UFO² 的 PiP 设计，在 Electron 中创建独立 BrowserWindow，隔离 Agent 操作与用户正常桌面环境，避免 Agent 误操作影响用户工作。当前为预留框架，完整实现需 Electron 主进程集成。'),

    h.h3('2.4.11 AppAgent（agents/app_agent.py）'),
    h.p('应用专属 Agent 模板，借鉴 UFO² 的 AppAgent 设计。已内置：'),
    h.bullet('ExcelAgent — COM API 层优先，UIA 兜底。支持 read_range/write_range/create_chart/apply_formula/add_sheet'),
    h.bullet('ChromeAgent — Selenium WebDriver 控制。支持 navigate/screenshot/execute_js'),
    h.bullet('WordAgent — Word 文档自动化（预留）'),
    h.bullet('OutlookAgent — Outlook 邮件自动化（预留）'),
    h.p('create_app_agent() 工厂方法按名称创建 Agent，list_app_agents() 列出所有可用 Agent。'),

    h.h3('2.4.12 Config（gleanchwah/config.py）'),
    h.p('配置加载器，从环境变量和 JSON 文件读取配置，提供类型化的配置对象。'),
    h.p('配置类型：LLMConfig（LLM 提供商、API Key、Base URL、模型名称）、MemoryConfig（记忆目录路径、FTS5 配置）、DesktopConfig（桌面应用路径、UIA 设置）、LearningConfig（学习循环开关、评估阈值）。'),
    h.p('加载方式：from_env() 从环境变量加载（GLEANCHWAH_LLM_PROVIDER、GLEANCHWAH_LLM_API_KEY 等）；from_json(path) 从 JSON 配置文件加载；resolve_llm_api_key() 优先环境变量而非明文配置文件中的 API Key，防止敏感信息泄露。'),

    h.h3('2.4.13 LLMRouter（llm_fallback.py）'),
    h.p('LLM 提供商回退路由器，为学习循环的结晶/反思阶段提供 LLM 调用的弹性保障。借鉴 OmniRoute 的多提供商回退设计，确保单个提供商宕机时学习循环不中断。'),
    h.p('核心组件：LLMProvider — 可插拔的 LLM 后端，封装 complete(prompt, **kwargs) -> str 调用接口，通过 weight 控制优先级；MockProvider — 确定性测试用提供商，可配置失败次数以验证重试/断路器逻辑；LLMRouter — 按优先级排序提供商，失败时指数退避重试后回退到下一个提供商。'),
    h.p('弹性机制：指数退避（backoff_base * 2^attempt 秒间隔重试同一提供商）；断路器（breaker_threshold 次连续失败后临时弹出提供商，breaker_cooldown 秒后恢复）；per-provider 重试预算（max_attempts 次）。build_router() 工厂方法默认追加 MockProvider，保证零 LLM 配置时学习循环仍可运行。'),
    h.p('设计原则：零硬依赖——真实后端（OpenAI/Anthropic/DashScope 等）由调用方通过 LLMProvider(name=..., complete=...) 注入，SDK 延迟导入。当前 L0/L1 阶段基于规则和沙箱，不需要 LLM，但 Router 已准备好接入结晶反思步骤。'),

    h.h3('2.4.14 OrchestratorTypes（orchestrator_types.py）'),
    h.p('OrchestratorAgent 的数据模型模块，从 orchestrator.py 中抽取以保持职责清晰。定义了任务编排全流程所需的类型化数据结构。'),
    h.p('枚举类型：TaskStatus（pending/running/completed/failed/handed_off）任务生命周期状态；HandoffReason（capability 能力不足/specialization 更优匹配/escalation 需人工或上级/parallel 并行拆分/recovery 失败后恢复）任务交接原因分类。'),
    h.bullet('Task — 工作单元：id、agent_id、query、context、parent_task_id（支持子任务链）、status、result、error、handoff_chain（交接历史）、tokens_used'),
    h.bullet('TaskGraph — 有向无环图：root_id + nodes（id→Task 映射）+ edges（parent→child 边列表），add_task(task, parent_id) 添加节点和依赖边'),
    h.bullet('AgentCapability — Agent 能力声明：agent_id、name、description、keywords（路由匹配关键词）、skills（绑定技能列表）、priority（多匹配时优先级，值高者优先）'),
    h.bullet('HandoffResult — 交接结果：from_agent、to_agent、reason、task_id、context、success、message'),
    h.bullet('OrchestrationResult — 编排最终结果：response、tasks、task_graph、handoffs、total_tokens、duration_ms、parallel_count'),
    h.p('内置能力预设（DEFAULT_CAPABILITIES）：5 个预配置 AgentCapability——general（通用助手，priority=0，绑定 web_search/calculator/weather）、coder（代码开发，priority=10，绑定 code_execution/file_operations/regex_tool）、analyst（数据分析，priority=10，绑定 db_query/data_table/chart_gen/file_format_convert）、writer（写作文档，priority=5，绑定 doc_processing/email/translate）、researcher（研究搜索，priority=5，绑定 web_search/browser_automation），每个预设绑定对应的技能列表和路由关键词。'),
    h.p('与 OrchestratorAgent 的关系：OrchestratorAgent.route() 使用 AgentCapability.keywords 进行关键词匹配，结合 priority 权重计算混合评分，选择最优 Agent 执行任务。HandoffResult 记录交接链路，HandoffReason 区分交接原因（能力不足/更优匹配/需人工/并行拆分/失败恢复），使每次任务交接可追溯。TaskGraph 管理复杂工作流的子任务依赖，支持并行执行无依赖节点、串行执行有依赖节点。'),
  ];
}

function chapter3() {
  return [
    h.h1('第三章 数据层（gleanchwah/data）'),
    h.p('数据层提供业务数据库的 Schema 定义、自动迁移、统一 CRUD 接口和 FTS5 中文分词能力。'),

    h.h2('3.1 Schema（schema.py）'),
    h.p('业务数据层 Schema 定义和自动迁移引擎。每个迁移是一段纯 SQL 字符串，新表通过追加到 MIGRATIONS 列表添加。auto_migrate() 使用 PRAGMA user_version 作为迁移计数器，仅执行未应用的迁移。get_connection() 返回线程安全的 SQLite 连接。'),

    h.h2('3.2 Repository（repository.py）'),
    h.p('统一的 CRUD 层，所有业务数据操作通过此模块。线程安全（per-instance RLock），所有变更自动提交，除非包裹在 transaction() 上下文管理器中。'),
    h.p('核心方法：query() 执行 SELECT 返回字典列表；query_one() 返回首行；execute() 执行 INSERT/UPDATE/DELETE；insert_rows() 批量插入；upsert_rows() 冲突时替换；export_csv() 导出 CSV。tables() 列出所有注册表，columns() 返回列元数据。'),

    h.h2('3.3 FTSTokenizer（fts_tokenizer.py）'),
    h.p('FTS5 中文分词器，支持 jieba（主）和 cjkchar（回退）两种模式。tokenize() 将文本分词为空格分隔的 Token，用于 FTS5 索引和 MATCH 查询。jieba_available() 检查 jieba 是否安装，reset() 重置缓存状态。白名单净化策略确保 FTS5 查询安全。'),

    h.h2('3.4 Seed（seed.py）'),
    h.p('种子数据初始化，迁移后运行一次，填充维度表（基地、产品等）的默认基线数据。'),

    h.h2('3.5 FTS5 Database（fts5_db/）'),
    h.p('FTS5 数据库存储模块，为知识库提供全文搜索底层支持。'),
  ];
}

function chapter4() {
  return [
    h.h1('第四章 文档处理层（gleanchwah/document）'),
    h.p('文档处理管道，基于 MinerU 实现高质量 PDF/Office/扫描件到结构化数据的转换。包含文件检测、核心解析和 AI 后处理三个阶段。'),

    h.h2('4.1 DocLoader（loader.py）'),
    h.p('文件加载和预处理器。功能：文件类型检测（PDF/Office/图片/文本）、语言自动检测、OCR 必要性判断、大文件分块处理。detect_type() 检测文档类型，needs_ocr() 判断是否需要 OCR，validate() 验证文件有效性，detect_language() 基于字符分布的简单语言检测。'),

    h.h2('4.2 DocParser（parser.py）'),
    h.p('MinerU 核心解析引擎适配器。安装 MinerU SDK 时使用 magic-pdf 进行高质量解析，未安装时回退到轻量模拟模式。process_file() 解析文件并返回 DocumentResult，包含表格、公式、图片等结构化内容。available() 检查 MinerU 引擎是否可用。'),

    h.h2('4.3 PostProcessor（post_processor.py）'),
    h.p('AI 驱动的文档后处理器。MinerU 解析原始内容后，使用 LLM 进行：文档类型分类（报价单/政策/技术文档等）、结构化字段提取、摘要生成。process() 运行完整后处理管道，返回 PostProcessResult。'),

    h.h2('4.4 类型定义（types.py）'),
    h.p('文档管道类型定义。包含 TableData（表格数据）、FormulaData（公式）、ExtractedImage（提取的图片）、DocumentResult（解析结果）、ExtractionField（提取字段）、PostProcessResult（后处理结果）、DocType（文档类型常量）。'),
  ];
}

function chapter5() {
  return [
    h.h1('第五章 分析引擎层（gleanchwah/engine）'),
    h.p('企业级分析引擎，提供 OLAP 多维分析、时间序列预测、异常检测、数据质量评估和自动化报告生成。所有导入均为延迟加载，轻量消费者不会承担重依赖的加载成本。'),

    h.h2('5.1 DataCube（olap/）'),
    h.p('多维 OLAP 分析引擎。支持四种核心操作：drill（钻取/下钻）、slice（切片）、dice（切块）、pivot（透视）。rank() 按指标排名 Top/Bottom N，trend() 时间序列趋势，compare() 维度间对比，describe() 统计描述。'),

    h.h3('5.1.1 Aggregator（olap/aggregator.py）'),
    h.p('统计聚合引擎，补充 DataCube 的分组操作。rolling() 滚动窗口聚合（移动平均/累积求和），cumulative() 累积和，period_over_period() 环比/同比变化，share_of_total() 占比计算。'),

    h.h2('5.2 TrendForecaster（forecasting/）'),
    h.p('时间序列预测引擎，支持多模型回退链：Prophet → ARIMA → 指数平滑 → 朴素预测。predict() 生成未来预测，backtest() 滚动原点回测评估样本外误差（MAE/RMSE/MAPE），detect_trend_change() 趋势变化检测。'),

    h.h3('5.2.1 SeasonalityAnalyzer（forecasting/seasonality.py）'),
    h.p('时间序列季节性分析器。decompose() 将序列分解为趋势、季节和残差分量，detect_seasonality() 检测是否存在显著季节性。'),

    h.h2('5.3 AnomalyDetector（anomaly/）'),
    h.p('多方法异常检测引擎。支持统计方法（Z-score）、机器学习（Isolation Forest）和业务规则（自定义条件表达式）。detect() 运行检测并返回 AnomalyReport，含异常列表和严重度评分。add_rule() 添加业务规则。'),

    h.h3('5.3.1 BusinessRulesEngine（anomaly/rules.py）'),
    h.p('可配置的业务规则引擎。支持 pandas 查询表达式和自定义 Python 可调用对象。evaluate() 对 DataFrame 执行所有启用的规则，生成告警或动作。'),

    h.h2('5.4 DataQualityChecker（quality/）'),
    h.p('自动化数据质量监控。检查完整性、一致性、时效性和有效性。run_check() 运行所有检查并返回 QualityReport，含质量评分和问题列表。'),

    h.h3('5.4.1 QualityReport（quality/report.py）'),
    h.p('格式化质量报告生成器。format_quality_report() 将 QualityReport 格式化为人类可读的字符串。'),

    h.h2('5.5 ReportGenerator（report_generator.py）'),
    h.p('自动化报告生成器，从分析数据生成结构化报告（Markdown → 可选 DOCX/PDF/HTML）。from_olap() 从 OLAP 结果生成，from_forecast() 从预测结果生成，from_anomaly() 从异常检测报告生成，weekly_report() 生成综合周报。'),

    h.h2('5.6 SQLGenerator（sql_gen.py）'),
    h.p('自然语言到 SQL 查询生成器。使用 LLM 或模板模式将自然语言转换为 SQL。validate_schema_access() 白名单校验表/列访问（SQL 注入防护），explain_check() 用 SQLite EXPLAIN 预检生成的 SQL。'),

    h.h2('5.7 ChartGenerator（visualization/）'),
    h.p('自动化图表生成器。支持柱状图、折线图、饼图、散点图、热力图、面积图、堆叠柱状图。save() 保存图片到磁盘。font_config.py 提供 Matplotlib CJK 字体自动配置，消除中文乱码警告。'),
  ];
}

function chapter6() {
  return [
    h.h1('第六章 企业功能层（gleanchwah/enterprise）'),
    h.p('企业功能层提供 SSO 单点登录、计费管理、审计日志、速率限制、配额拦截、数据备份、Webhook 通知和健康探针等企业级能力。通过 setup_enterprise(app) 一行调用即可注册所有企业路由和中间件。'),

    h.h2('6.1 SSO 单点登录（sso.py + sso_routes.py）'),
    h.p('统一 OAuth2 SSO，支持四个身份提供商：企业微信（WeCom）、飞书（Feishu/Lark）、Google、Microsoft Entra ID（Azure AD）。SSOManager 管理提供商注册、授权 URL 生成和 OAuth 回调。支持 mock 模式（测试用）和真实模式。set_user_manager() 附加用户管理器实现 SSO 登录自动创建用户。'),
    h.p('SSO 路由端点：GET /api/sso/providers 列出提供商、GET /api/sso/authorize/{provider} 授权重定向、GET /api/sso/callback/{provider} OAuth 回调签发 JWT、POST /api/sso/register 注册提供商（admin）、DELETE /api/sso/providers/{provider} 删除提供商（admin）。支持 CSRF state 参数验证。'),

    h.h2('6.2 计费管理（billing.py + billing_routes.py）'),
    h.p('Token 用量跟踪和配额管理。BillingManager 记录每次 LLM 调用的 Token 消耗（prompt/completion），按用户/组织统计。set_quota() 设置月度配额，get_quota() 查询配额状态（已用/限额/剩余/百分比/重置时间），check_quota() 检查是否有足够配额。monthly_summary() 日维度月度用量，top_users() Top 消费者排行，org_summary() 组织生命周期汇总。'),
    h.p('计费 API 端点：GET /api/billing/quota、POST /api/billing/quota（admin）、GET /api/billing/usage/monthly、GET /api/billing/usage/top-users、GET /api/billing/summary、GET /api/billing/health。'),

    h.h2('6.3 审计中间件（audit_middleware.py）'),
    h.p('全量 API 请求记录到 SQLite 审计数据库。捕获：时间戳、用户名、HTTP 方法、路径、状态码、耗时（毫秒）、IP、User-Agent。自动跳过健康检查和静态资源。不存储 Authorization/Cookie 等敏感头。支持 WAL 模式和索引优化。'),

    h.h2('6.4 速率限制中间件（rate_limit_middleware.py）'),
    h.p('滑动窗口算法，按角色分级限流。匿名 30/min → viewer 60/min → operator 120/min → admin 300/min。返回标准 X-RateLimit-Limit/Remaining/Reset 头。超限返回 429 + Retry-After。cleanup() 清理过期桶防止内存增长。'),

    h.h2('6.5 配额拦截中间件（quota_middleware.py）'),
    h.p('LLM 调用前检查 Token 配额。拦截 /api/chat 和 /api/agents/*/chat 端点。配额不足返回 429 + 配额详情 + 升级链接。fail-open 设计：计费检查失败时放行但记录日志。'),

    h.h2('6.6 健康探针（health.py）'),
    h.p('三级探针：GET /api/health 存活探针（进程存活即 200）、GET /api/ready 就绪探针（检查 DB/LLM/磁盘/SSO/计费）、GET /api/health/full 详细仪表盘（含 Python 版本、平台、环境变量配置）。'),

    h.h2('6.7 企业集成入口（setup.py）'),
    h.p('setup_enterprise(app) 一行调用注册所有企业路由和中间件。自动从环境变量配置 SSO 提供商。中间件顺序：速率限制（最外层）→ 配额拦截 → 审计（最内层）。所有组件可选，缺失时优雅降级。'),

    h.h2('6.8 审计导出（audit_export.py）'),
    h.p('审计报告导出器。to_csv() 导出 CSV 格式，to_markdown() 导出 Markdown 格式报告（含统计摘要），to_pdf() 导出 PDF（需 weasyprint 或 reportlab）。'),

    h.h2('6.9 数据备份（backup.py）'),
    h.p('全量组织数据导出和备份。export_all() 导出所有数据（用户/技能/记忆/Agent/计费）为结构化字典。save_to_file() 保存为 gzip JSON，save_to_json() 保存为普通 JSON。upload_to_s3() 上传到 S3/MinIO（需 boto3）。cleanup() 保留最近 N 个备份。'),

    h.h2('6.10 Webhook 通知（webhooks.py）'),
    h.p('Webhook 注册和推送。支持企业微信/钉钉/飞书/Slack 多目的地。每个目的地订阅特定事件类型（异常/预测/质量/系统）。notify() 异步推送到所有订阅者。verify_inbound() 验证入站 Webhook 签名（HMAC-SHA256，常量时间比较）。recent_deliveries() 查看最近投递记录。'),
  ];
}

function chapter7() {
  return [
    h.h1('第七章 学习进化层（gleanchwah/learning）'),
    h.p('学习进化层是 GleanChwah 的核心创新之一，包含内联学习循环（Tracker → Evaluator → Reflector → Crystallizer → Nudge）和 GEP 基因表达编程自进化引擎七件套。'),

    h.h2('7.1 LearningLoop（loop.py）'),
    h.p('内联学习管道编排器。每次 Agent 交互后，evaluate() 方法执行完整管道：记录轨迹 → 评估信号 → 反思生成 → 结晶技能 → Nudge 推送。支持 model_factory 参数透传，使 LLM 可参与评估和反思。audit_skills() 运行技能生命周期审计，标记过时技能。'),

    h.h2('7.2 Tracker（tracker.py）'),
    h.p('结构化执行轨迹记录器。将每次 Agent 交互的完整轨迹持久化到 SQLite（工具调用、耗时、成功/失败、Token 用量等）。record() 记录轨迹并返回唯一 ID，get() 按 ID 检索，list_recent() 列出最近轨迹，extract_signal() 计算轻量启发式特征供 Evaluator 使用。'),

    h.h2('7.3 Evaluator（evaluator.py）'),
    h.p('评估执行轨迹是否值得学习。使用 LLM 进行复杂分析，或回退到启发式规则。启发式规则：多工具调用（≥2）→ new_skill(0.55)、单工具调用 → ignore(0.20)、重复工具使用 → skill_refine(0.70)、错误恢复 → new_skill(0.60)。evaluate_batch() 批量评估多条轨迹。'),

    h.h2('7.4 Reflector（reflector.py）'),
    h.p('从执行轨迹生成技能定义。使用 LLM 提取可重复模式，生成结构化技能描述（名称、描述、指令、参数、分类）。启发式回退：从轨迹中提取工具调用序列和关键操作，生成基础技能模板。reflect_batch() 批量生成反思。'),

    h.h2('7.5 Crystallizer（crystallizer.py）'),
    h.p('将反思数据转化为持久化 Skill 对象。crystallize() 方法：将反思字典转换为 Skill 对象 → 写入 SKILL.md 文件到结晶目录 → 注册到技能系统。_sanitize_filename() 正则清理非 ASCII 字符，防止中文技能名导致 OSError。rollback() 回滚已结晶技能（删除文件和注册）。'),

    h.h2('7.6 Nudge（nudge.py）'),
    h.p('自动生成技能的用户反馈循环。当学习循环产生新技能时：propose() 记录提案（pending 状态）→ accept() 用户接受并永久激活 → reject() 拒绝并归档 → modify() 用户修改后接受。pending() 列出所有待处理提案。'),

    h.h2('7.7 NudgeBridge（nudge_bridge.py）'),
    h.p('GEP 自进化的硬门控 + 回滚机制。gate() 验证提案技能：名称 3-64 字符、描述 ≥20 字符、指令 ≥50 字符、置信度 ≥0.6。返回 pass/block/confirm。journal() 记录变异快照用于回滚。rollback() 从快照恢复上次变异。'),

    h.h2('7.8 GEP 基因表达编程引擎（gep/）'),
    h.p('GEP（Gene Expression Programming）是拾遗的核心自进化引擎，由七个模块组成：'),

    h.h3('7.8.1 GeneRegistry（gene_registry.py）'),
    h.p('基因注册和版本管理。基因是技能的可进化最小单元。按 SHA-256 内容指纹去重，相同内容自动复用同一 gene_id。每个 gene_id 对应一条版本链，register() 自动分配 ID 和递增版本号。支持按来源技能和进化链查询。'),

    h.h3('7.8.2 GeneDecomposer（gene_decomposer.py）'),
    h.p('技能到基因的拆解器。将 Skill 按维度拆解为可进化的 Gene 集合：description 段落 → description 基因、instructions 段落 → prompt_segment 基因、关键参数 → parameter 基因。拆解是确定性的，保证进化实验可复现。'),

    h.h3('7.8.3 CapsuleBuilder（capsule_builder.py）'),
    h.p('基因到胶囊的封装器。胶囊（Capsule）是候选技能单元，由一组基因按类型重组为可执行的技能描述。to_skill() 将胶囊还原为 Skill 实例。gene_fingerprint() 生成基因联合指纹用于去重。snapshot() 导出快照用于审计。'),

    h.h3('7.8.4 MutationEngine（mutation_engine.py）'),
    h.p('变异引擎，三种策略：parameter_jitter（参数扰动，微调 role/capabilities）、prompt_rewrite（提示词改写，扩展/精简/换序）、gene_crossover（基因重组，两个亲代胶囊交叉生成子代）。每个策略与 capsule_id 混合随机种子，保证可复现。'),

    h.h3('7.8.5 FitnessEvaluator（fitness_evaluator.py）'),
    h.p('多维度适应度评分器。四个维度：success_rate（执行成功率）、latency（耗时得分）、quality（输出质量，启发式或 LLM 评分）、feedback（用户反馈）。加权总分 0-1。LLMScorer 通过 OpenAI 兼容接口对胶囊质量打分。'),

    h.h3('7.8.6 SelectionEngine（selection_engine.py）'),
    h.p('选择引擎，三种策略：elitism（精英保留，按总分取前 N 名）、tournament（锦标赛选择，随机分组取组内最优）、roulette（轮盘赌选择，按总分比例随机抽取）。'),

    h.h3('7.8.7 EvolutionAudit（evolution_audit.py）'),
    h.p('进化审计：完整 lineage 追溯。记录每次进化事件的完整链路（父代 → 变异策略 → 子代 → 适应度变化 → 门控结果 → 时间戳）。支持查询技能完整进化史、进化链历史、适应度趋势。'),
    h.p('注：除 learning/gep/ 七件套外，顶层 gleanchwah/gep/ 目录包含独立的 evolution_audit.py，为 L2 自动应用阶段提供可追溯的 JSON-lines 审计日志（docs/evolution/lineage.jsonl）。记录完整的来源链路：foraged note（URL/title）→ crystallized skill file → applied（merged into master @ commit SHA）→ optional rolled_back。该审计日志是 L2 lineage-backtrace 护栏的数据基础。'),

    h.h2('7.9 SelfTuner（self_tuner.py）'),
    h.p('自我调教进化闭环，将 GEP 七件套、Nudge 硬门控和可选 LLM 评分串成可直接调用的流水线。evolve() 执行 N 代进化，每代：拆解 → 封装 → 变异 → 评估 → 选择 → 门控。返回 EvolutionReport 含完整进化报告和适应度趋势。'),

    h.h2('7.10 RealMetrics（real_metrics.py）'),
    h.p('真实指标测量器。从技能的 file_path 动态导入 execute 协程，用探测用例实际调用，统计成功率和延迟。与 SelfTuner 配合，把自我调教从固定默认指标升级为真实运行数据驱动。'),

    h.h2('7.11 学习质量度量（metrics.py）'),
    h.p('学习循环质量量化。DriftDetector 检测指标分布漂移。SkillAttribution 技能维度归因指标。OfflineEvaluator 离线评估 Evaluator 准确率（Recall/Precision/F1）。SkillLifecycleAuditor 技能生命周期审计（推荐过时/归档转换）。'),

    h.h2('7.12 Synthesizer（synthesizer.py）'),
    h.p('合并并行任务结果为连贯响应。当编排器并行执行多个子任务时，Synthesizer 使用 LLM 将原始结果合并为统一回复。merge() 方法接收原始查询和任务列表，返回合成结果。'),

    h.h2('7.13 DAG 可视化（dag_viz.py）'),
    h.p('编排流程 DAG 可视化。OrchestrationDAG 从 OrchestrationResult 构建有向无环图，to_mermaid() 导出 Mermaid 图表，to_cytoscape() 导出 Cytoscape.js 格式（供 Web UI 交互式渲染）。'),

    h.h2('7.14 Forage 外环觅食（forage/）'),
    h.p('外环自进化的觅食阶段，包含 L0 只读检索和 L2 自动应用两个子阶段。'),
    h.p('L0 只读觅食：从异构知识源检索可复用的工程模式，不修改任何代码。数据源适配器（oss_adapter.py）：GiteeAdapter 认证访问 Gitee API、WebArticleSource 抓取和清洗公开文章、BrowserSource 通过无头浏览器抓取动态页面、LinkCrawlSource 从种子 URL 出发递归爬取链接。runner.py 运行只读觅食管道，持久化候选笔记和报告。'),
    h.p('L1 草稿生成（l1.py）：将觅食候选转化为技能草稿，在隔离的 git 分支（forage/l1-*）上提交。run_tests_sandboxed() 在子进程中运行测试套件验证草稿质量，evaluate() 综合评估候选笔记的可用性。code_context.py 构建 CodeContextGraph 代码上下文图，抽取函数/类定义与调用关系，blast_radius(func_name, max_depth) 计算变更函数的影响面（上游调用者 + 下游被调用者），为 L1 验证提供客观的代码影响评估。'),
    h.p('L2 自动应用（l2.py）：将 L1 草稿安全地提升到 master 分支。五重护栏：(1) 预合并验证——在隔离子进程中运行测试套件，回归则拒绝；(2) 安全合并——优先 fast-forward，master 前进时先 rebase，从不 force-push；(3) 合并后护栏——重新验证，回归则自动 git reset --hard 回滚并标记受影响技能为 rolled_back；(4) Lineage 追溯——记录 crystallized + applied 事件，携带 foraged 来源（URL/title/source/kind）；(5) 推送门控——合并仅本地生效，push=True 时才推送到远程，L2 从不自动推送。'),
    h.p('AgentSim 多角色门控（agent_sim.py）：在候选技能结晶前运行多角色压力测试。三个角色（Critic 安全审查、Implementer 可执行性评估、User 实用性判断）对候选技能文本达成共识裁决。backend=None 时使用确定性规则评分器（零 LLM 依赖），backend=LLMRouter 时升级为 LLM 对抗辩论。SimVerdict 包含共识分数和各角色关切列表。默认关闭，作为 L1 的可选增强。'),
  ];
}

function chapter8() {
  return [
    h.h1('第八章 多租户层（gleanchwah/multi_tenant）'),
    h.p('多租户层提供用户管理、组织管理、数据隔离、速率限制、技能市场、共享记忆、Agent 模板和协作面板等 SaaS 多租户能力。'),

    h.h2('8.1 UserManager（users.py）'),
    h.p('用户管理器。register() 注册新用户（密码 SHA-256 哈希存储，最小长度 8 位）。支持邮箱/密码认证、按组织隔离、角色分配。用户表含 email、password_hash、name、org_id、role 等字段。'),

    h.h2('8.2 OrgManager（orgs.py）'),
    h.p('组织管理器。创建/查询/更新/删除组织。每个组织有名称、配额限制、SSO 配置等属性。组织是数据隔离的顶层边界。'),

    h.h2('8.3 SQLiteRLS（rls.py）'),
    h.p('SQLite 行级安全实现。基于视图实现行级隔离：setup_rls() 为每张表创建视图，注入 org_id 过滤。org_session() 上下文管理器设置当前组织 ID，视图自动过滤数据。默认拒绝（无 org_id 时返回空集）。'),

    h.h2('8.4 Isolation（isolation.py）'),
    h.p('数据隔离层。inject_org_filter() 为查询注入组织 ID 过滤条件，确保跨租户数据不泄露。'),

    h.h2('8.5 RateLimit（rate_limit.py）'),
    h.p('多租户速率限制器。按组织 + 用户维度限流，支持不同套餐的不同限额。'),

    h.h2('8.6 SkillMarket（skill_market.py）'),
    h.p('技能市场。技能发布、搜索、安装、评分和评论。支持跨组织共享技能。'),

    h.h2('8.7 SharedMemory（shared_memory.py）'),
    h.p('共享记忆系统。组织内用户共享特定层级的记忆（如 L2 语义记忆），实现团队知识积累。'),

    h.h2('8.8 AgentTemplateManager（agent_templates.py）'),
    h.p('Agent 模板系统。预设配置一键克隆。支持内置模板（随产品发布）、组织模板和用户自定义模板。clone() 克隆模板为用户自己的 Agent 实例。'),

    h.h2('8.9 CollabDashboard（collab_dashboard.py）'),
    h.p('协作面板。展示组织内 Agent 使用情况、技能调用统计、团队协作动态等。'),

    h.h2('8.10 Database（db.py）'),
    h.p('多租户数据库初始化和连接管理。创建用户表、组织表、配额表等。'),

    h.h2('8.11 PostgreSQL 迁移（scripts/pg_migrate.py）'),
    h.p('SQLite → PostgreSQL 全量迁移工具。SQLiteInspector 检查 SQLite Schema 和数据。PostgresMigrator 创建 PostgreSQL 表（类型映射）、批量迁移数据、启用 RLS 策略、创建索引。CLI 入口支持 schema-only 和 schema+data 两种模式。'),
  ];
}

function chapter9() {
  return [
    h.h1('第九章 可观测性层（gleanchwah/observability）'),
    h.p('可观测性层提供日志、指标、连接池和链路追踪能力，使系统运行状态可监控、可诊断。'),

    h.h2('9.1 Logging（logging.py）'),
    h.p('统一日志配置。结构化日志格式，支持 DEBUG/INFO/WARNING/ERROR/CRITICAL 级别。日志轮转和持久化。敏感信息自动脱敏。'),

    h.h2('9.2 Metrics（metrics.py）'),
    h.p('系统指标采集。API 请求计数/延迟分布、LLM 调用次数/Token 用量、技能执行成功率/延迟、内存使用量等。兼容 Prometheus 格式导出。'),

    h.h2('9.3 ConnectionPool（pool.py）'),
    h.p('HTTP 连接池管理。httpx.Client 实例复用，避免频繁创建/销毁连接。支持连接数限制和超时配置。'),

    h.h2('9.4 Tracing（tracing.py）'),
    h.p('分布式链路追踪。记录请求在多个组件间的流转路径，支持回放和瓶颈分析。'),
  ];
}

function chapter10() {
  return [
    h.h1('第十章 插件系统（gleanchwah/plugin）'),
    h.p('插件系统提供插件发现、安装、激活和管理能力，以及 MCP 协议适配器。'),

    h.h2('10.1 PluginManager（core/plugin_manager.py）'),
    h.p('（详见第 2.11 节）插件生命周期管理：discovered → loaded → activated → deactivated。支持 PyPI 安装（含安全门控）、目录安装、隔离虚拟环境安装。插件签名验证。'),

    h.h2('10.2 Plugin SDK（plugin/sdk.py）'),
    h.p('插件开发 SDK。定义插件基类和生命周期钩子：on_load() 加载后初始化、on_unload() 卸载时清理、on_event() 事件处理。插件通过继承 SDK 基类实现自定义逻辑。'),

    h.h2('10.3 EventBus Plugin（plugin/event_bus_plugin.py）'),
    h.p('事件总线插件。将插件接入 EventBus，使插件可以订阅和发布系统事件。'),

    h.h2('10.4 Plugin Installer（plugin/installer.py）'),
    h.p('插件安装器。从 PyPI/目录/URL 安装插件，含安全扫描和签名验证。'),

    h.h2('10.5 MCP 适配器（plugin/adapters/mcp_adapter.py）'),
    h.p('MCP（Model Context Protocol）适配器。借鉴 Goose 的 MCP 设计，将外部工具协议适配为 GleanChwah 统一接口。支持 protocol/registry/transport 三层架构。'),

    h.h2('10.6 Sana 适配器（plugin/adapters/sana_adapter.py）'),
    h.p('Sana 图像生成后端适配器。将 Sana 模型适配为 GleanChwah 的图像生成能力。'),
  ];
}

function chapter11() {
  return [
    h.h1('第十一章 RAG 知识管理（gleanchwah/rag）'),
    h.p('RAG（Retrieval-Augmented Generation）模块提供端到端的知识库管理、向量存储、混合检索和检索质量评估能力。'),

    h.h2('11.1 KBManager（kb_manager.py）'),
    h.p('知识库生命周期管理。创建/列出/删除知识库，添加文本或文件（解析 → 分块 → 嵌入 → 存储），搜索（支持纯向量/混合模式）。evaluate_retrieval() 使用标注数据集评估检索质量（Recall@k/Precision@k/MRR/nDCG@k）。rebuild_bm25_index() 重建 BM25 索引。'),

    h.h2('11.2 VectorStore（vector_store.py）'),
    h.p('Chroma 向量数据库封装。集合（Collection）对应知识库。支持添加/删除/搜索嵌入向量（余弦相似度）。持久化存储。list/create/delete/get knowledge_base 方法。'),

    h.h2('11.3 FTS5VectorStore（fts5_store.py）'),
    h.p('SQLite FTS5 回退存储。当 chromadb 不可用时，使用 FTS5 文本搜索替代向量相似度。提供与 VectorStore 相同的接口。零额外依赖。'),

    h.h2('11.4 Retriever（retriever.py）'),
    h.p('混合检索引擎。组合三种检索方式：密集检索（向量相似度，Chroma）、稀疏检索（BM25 关键词匹配）、重排序（交叉编码器或词法重排序）。retrieve() 运行混合管道，retrieve_vector_only() 纯向量搜索。build_bm25_index() 构建 BM25 索引。'),

    h.h2('11.5 Embedder（embedder.py）'),
    h.p('文本嵌入引擎。三种模式：BGE 模型（sentence-transformers，本地 CPU 友好）、LLM API 嵌入（远程）、哈希嵌入（零依赖回退）。embed() 嵌入单条文本，embed_batch() 批量嵌入，similarity() 计算余弦相似度。'),

    h.h2('11.6 TextSplitter（splitter.py）'),
    h.p('智能文档分块器。三种策略：heading（按 Markdown 标题切分，保留文档结构）、semantic（按句子边界，大小约束）、fixed（固定大小）。split_by_headings_with_content() 保持标题层级。'),

    h.h2('11.7 LexicalReranker（rerank.py）'),
    h.p('词法重排序器。无依赖回退方案，当交叉编码器不可用时使用。按查询与文档块的词法重叠度重排序，保留原始排序的相对顺序。'),

    h.h2('11.8 RetrievalEvaluator（evaluation.py）'),
    h.p('检索质量评估。纯函数实现 Recall@k、Precision@k、MRR、nDCG@k 指标。RetrievalEvaluator 运行标注评估集，生成 EvalReport 聚合报告。使"检索质量好不好"可量化而非拍脑袋。'),

    h.h2('11.9 类型定义（types.py）'),
    h.p('RAG 类型定义。Chunk（文本块）、KnowledgeBase（知识库）、KBConfig（配置）、RetrievalResult（检索结果）、SplitOptions（分块选项）。'),

    h.h2('11.10 HypergraphStore（hypergraph.py）'),
    h.p('超图增强检索模块，借鉴 Hyper Extract 的 Hyper-RAG 思路。传统切片向量 RAG 把文档拆成独立片段，丢失跨片段的 N 元关系。本模块以超图（hypergraph）补这一层：每篇文档作为一个超边（Hyperedge）绑定多个实体节点（标识符、关键词、candidate_patterns），查询先命中实体，再沿超图多跳扩展，从而保留跨文档关联。'),
    h.p('核心方法：extract_entities(text) 轻量实体抽取（kebab-case 标识符 + 下划线标识符 + 2-4 字中文术语，内置停用词过滤）；add_document(doc_id, text, metadata) 索引文档并自动提取实体构建超边；query(entities, hops=1) 实体查询 + 多跳扩展；expand(doc_id, hops) 从文档出发沿超图扩展关联文档；retrieve_augmented(query, base_results) 在向量/BM25 召回之后做超图提权融合。'),
    h.p('设计为对 Retriever 的可选增强，不改变其默认行为。纯 Python 零依赖实现，支持 JSON 持久化（save/load）。'),
  ];
}

function chapter12() {
  return [
    h.h1('第十二章 安全体系（gleanchwah/security）'),
    h.p('安全体系是 GleanChwah 的核心支柱之一，提供 JWT 认证、RBAC 权限矩阵、AES-256-GCM 加密存储、安全子进程、提示注入防护、密钥管理和安全审计能力。'),

    h.h2('12.1 JWTManager（jwt.py）'),
    h.p('JWT 访问令牌管理。HS256 签名，HKDF 密钥派生。Access Token 短时效（≤1小时），Refresh Token 长时效（≤30天），存储哈希到 SQLite。create_access_token() / create_refresh_token() 签发令牌，verify() 验证令牌返回 Payload 或 None，refresh() 刷新令牌对，logout() 撤销所有 Refresh Token。'),
    h.p('Role 枚举：ADMIN / OPERATOR / VIEWER / ANONYMOUS。at_least() 角色级别比较。'),

    h.h2('12.2 RBAC（rbac.py）'),
    h.p('基于角色的访问控制。deny-by-default 策略。has_permission(role, resource, action) 检查权限。4 级角色 × 10 资源 × 4 操作（CRUD）的完整权限矩阵。资源别名自动归一化（skill→skills, kb→knowledge_base）。'),
    h.p('FastAPI 依赖注入：require_role(minimum) 粗粒度角色要求，require_permission(resource, action) 细粒度权限要求，get_current_user() 非强制获取当前用户。'),

    h.h2('12.3 SecureVault（vault.py）'),
    h.p('AES-256-GCM 加密存储。encrypt() 加密字符串返回 base64 密文，decrypt() 解密。每次加密使用不同 nonce（随机数），相同明文产生不同密文。is_encrypted() 启发式判断。protect_config() / reveal_config() 加密/解密配置字典中的敏感字段。'),

    h.h2('12.4 SafeSubprocess（safe_subprocess.py）'),
    h.p('安全子进程执行。禁止 shell=True（抛 UnsafeShellError），使用 shlex.split() 分割命令字符串。run() 执行 argv 列表，exec_shell() 兼容旧调用者（shlex.split 后调用 run）。从根本上消除命令注入风险。'),

    h.h2('12.5 HardenedSandbox（hardened_sandbox.py）'),
    h.p('加固沙箱执行器。内存限制（max 512MB）、CPU 时间限制、扩展阻止列表（os.system/subprocess/socket 等）。exec_python() 在资源限制下执行 Python 代码，exec_shell() 安全执行 Shell 命令。'),

    h.h2('12.6 PromptGuard（prompt_guard.py）'),
    h.p('提示注入防护。检测常见注入模式：系统指令覆盖（"ignore previous instructions"）、角色劫持、指令提取、编码混淆等。scan() 扫描单条文本，scan_messages() 扫描对话中所有用户消息。返回 GuardResult（safe/detected_patterns/confidence）。'),

    h.h2('12.7 Secrets（secrets.py）'),
    h.p('密钥解析。优先级：环境变量 > SecretVault > 明文配置。resolve_secret() 按优先级解析密钥。redact() 脱敏（仅显示最后 N 位字符）。SecretVault 内存密钥存储，支持从 0600 权限 JSON 文件加载。'),

    h.h2('12.8 AuditLogger（audit.py）'),
    h.p('线程安全 SQLite 审计日志。记录每个 API 调用：who（用户/角色）、what（方法+路径）、when（时间戳）、status（状态码）、duration（耗时）、IP、User-Agent。所有敏感字段（密码/令牌）存储前脱敏。query() 支持按用户/方法/时间查询。AuditMiddleware 是 Starlette 中间件封装。'),
  ];
}

function chapter13() {
  return [
    h.h1('第十三章 技能体系（gleanchwah/skills）'),
    h.p('技能是 GleanChwah 的基本能力单元。每个技能是一个 Python 文件，定义 execute(args, context) 协程。内置 29 个技能，覆盖文件操作、数据处理、网络通信、系统管理、文档处理等多个领域。所有技能独立导入，单个技能依赖缺失不影响其他技能加载。'),

    h.h2('13.1 内置技能目录'),

    h.table({
      widths: [1200, 2500, 1500, 4300],
      header: ['#', '技能名', '分类', '功能描述'],
      rows: [
        ['1', 'api_call', '网络', 'HTTP 请求（GET/POST/PUT/DELETE），支持任意 URL'],
        ['2', 'browser_automation', '自动化', 'Playwright 浏览器自动化：截图、HTML 提取、元素操作'],
        ['3', 'calculator', '工具', '安全数学表达式求值，支持四则运算和数学函数'],
        ['4', 'calendar', '日程', '日历事件管理：创建/查询/删除事件'],
        ['5', 'chart_gen', '可视化', '生成图表（ASCII/HTML），柱状图/折线图/饼图'],
        ['6', 'code_execution', '开发', '沙箱子进程执行 Python/JS/Shell 代码'],
        ['7', 'compress_tool', '文件', 'ZIP/TAR/GZ 压缩和解压缩'],
        ['8', 'data_table', '数据', '读取/筛选/排序/聚合/导出 CSV/Excel 数据'],
        ['9', 'db_query', '数据', '执行 SQL 查询 SQLite 数据库'],
        ['10', 'doc_processing', '文档', '读写和转换 DOCX/PDF/MD/HTML 文档'],
        ['11', 'email', '通信', 'IMAP/SMTP 收发邮件'],
        ['12', 'file_format_convert', '文件', 'CSV/JSON/XML/YAML 格式互转'],
        ['13', 'file_operations', '文件', '文件和目录操作：创建/读取/写入/删除/移动/复制'],
        ['14', 'flint_chart', '可视化', 'Flint 图表引擎桥接，语义化图表编译'],
        ['15', 'image_processing', '图像', '图片处理：缩放/裁剪/旋转/滤镜/格式转换'],
        ['16', 'json_yaml_editor', '开发', 'JSON/YAML 读取/编辑/验证（延迟导入 yaml）'],
        ['17', 'knowledge_base', '知识', '知识库管理：创建/搜索/添加文档'],
        ['18', 'log_analyzer', '运维', '日志文件分析：错误提取/模式匹配/统计'],
        ['19', 'markdown_render', '文档', 'Markdown 转 HTML 渲染'],
        ['20', 'network_diag', '运维', '网络诊断：ping/traceroute/DNS/端口检测'],
        ['21', 'notes', '工具', '笔记管理：创建/编辑/搜索/删除笔记'],
        ['22', 'password_manager', '安全', '密码管理：生成/存储/检索加密密码'],
        ['23', 'pdf_processing', '文档', 'PDF 处理：提取文本/合并/拆分/旋转'],
        ['24', 'regex_tool', '开发', '正则表达式测试和匹配工具'],
        ['25', 'scheduled_tasks', '系统', '定时任务管理：创建/查看/删除 cron 任务'],
        ['26', 'system_info', '系统', '系统信息查询：CPU/内存/磁盘/网络/进程'],
        ['27', 'translate', '通信', '多语言翻译（LLM 驱动）'],
        ['28', 'weather', '通信', '天气查询（Open-Meteo API）'],
        ['29', 'web_search', '网络', '网络搜索：关键词搜索和结果提取'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('13.2 技能详细说明'),

    h.h3('13.2.1 api_call'),
    h.p('发起 HTTP 请求到任意 URL。支持 GET/POST/PUT/DELETE 方法，自定义请求头和请求体。参数：url（必填）、method（默认 GET）、headers、body、timeout。返回状态码、响应头和响应体。'),

    h.h3('13.2.2 browser_automation'),
    h.p('基于 Playwright 的浏览器自动化。支持三种动作：screenshot（截图）、html（提取页面 HTML）、interact（元素交互）。需要安装 playwright 包。'),

    h.h3('13.2.3 calculator'),
    h.p('安全数学表达式求值。使用 AST 解析而非 eval()，仅允许数学运算和 math 模块函数。防止代码注入。'),

    h.h3('13.2.4 calendar'),
    h.p('日历事件管理。支持创建、查询和删除事件。事件存储在 SQLite 数据库中。字段：标题、描述、开始时间、结束时间、地点。'),

    h.h3('13.2.5 chart_gen'),
    h.p('图表生成器。支持 ASCII 图表（终端友好）和 HTML 图表（浏览器渲染）。类型：柱状图、折线图、饼图。输入数据为键值对列表。'),

    h.h3('13.2.6 code_execution'),
    h.p('代码执行技能。在沙箱子进程中执行 Python、JavaScript 或 Shell 代码。语言参数：python/python3/js/node/shell。安全限制：超时、内存限制、禁止危险导入。'),

    h.h3('13.2.7 compress_tool'),
    h.p('压缩工具。支持 ZIP、TAR、GZ 格式。动作：compress（压缩）和 extract（解压）。可指定压缩级别。'),

    h.h3('13.2.8 data_table'),
    h.p('表格数据处理。读取 CSV/Excel 文件，支持筛选、排序、聚合和导出。动作：read（读取展示）、filter（筛选）、sort（排序）、aggregate（聚合）、export（导出）。'),

    h.h3('13.2.9 db_query'),
    h.p('SQL 查询执行器。对 SQLite 数据库执行 SQL 查询。参数：db_path（数据库路径）、query（SQL 语句）、params（绑定参数）。返回查询结果为字典列表。'),

    h.h3('13.2.10 doc_processing'),
    h.p('文档处理。读写和转换 DOCX、PDF、MD、HTML 文档。动作：read（读取内容）、write（写入内容）、convert（格式转换）。'),

    h.h3('13.2.11 email'),
    h.p('邮件收发。通过 IMAP 收取邮件，SMTP 发送邮件。配置从 context 或 args 获取：smtp_server/smtp_port/smtp_user/smtp_password/imap_server/imap_port。'),

    h.h3('13.2.12 file_format_convert'),
    h.p('文件格式转换。支持 CSV、JSON、XML、YAML 四种格式互转。自动检测输入格式。'),

    h.h3('13.2.13 file_operations'),
    h.p('文件和目录操作。动作：create（创建文件/目录）、read（读取文件）、write（写入文件）、delete（删除）、move（移动）、copy（复制）、list（列出目录）、info（文件信息）。'),

    h.h3('13.2.14 flint_chart'),
    h.p('Flint 图表引擎桥接。通过 Node.js 子进程调用 Flint 编译器，将自然语言数据描述编译为 ECharts spec。是 Chart Engine 抽象层的首个实例化技能。'),

    h.h3('13.2.15 image_processing'),
    h.p('图片处理。基于 Pillow 库。操作：resize（缩放）、crop（裁剪）、rotate（旋转）、filter（滤镜：模糊/锐化/边缘检测）、convert（格式转换）。'),

    h.h3('13.2.16 json_yaml_editor'),
    h.p('JSON/YAML 编辑器。读取、编辑和验证 JSON/YAML 文件。yaml 采用延迟导入，未安装 PyYAML 时仅支持 JSON。'),

    h.h3('13.2.17 knowledge_base'),
    h.p('知识库管理。创建知识库、添加文档（文本或文件）、搜索知识库。底层调用 KBManager，支持向量检索和混合检索。'),

    h.h3('13.2.18 log_analyzer'),
    h.p('日志分析器。动作：errors（提取错误行）、pattern（模式匹配）、stats（统计：级别分布/时间分布/Top 错误）。支持正则表达式。'),

    h.h3('13.2.19 markdown_render'),
    h.p('Markdown 渲染器。将 Markdown 文本转换为 HTML。支持表格、代码高亮、图片等扩展语法。'),

    h.h3('13.2.20 network_diag'),
    h.p('网络诊断工具。动作：ping、traceroute、dns（DNS 查询）、port（端口检测）、ip（IP 信息）。'),

    h.h3('13.2.21 notes'),
    h.p('笔记管理。创建、编辑、搜索和删除笔记。笔记存储在 SQLite 中，支持全文搜索（FTS5）。'),

    h.h3('13.2.22 password_manager'),
    h.p('密码管理器。生成强密码、加密存储和检索密码。使用 SecureVault 加密。'),

    h.h3('13.2.23 pdf_processing'),
    h.p('PDF 处理。提取文本、合并多个 PDF、拆分 PDF、旋转页面。基于 PyPDF2/pdfplumber。'),

    h.h3('13.2.24 regex_tool'),
    h.p('正则表达式工具。测试正则表达式、匹配文本、提取捕获组、替换文本。支持标志位（IGNORECASE/MULTILINE/DOTALL）。'),

    h.h3('13.2.25 scheduled_tasks'),
    h.p('定时任务管理。创建、查看和删除 cron 风格的定时任务。任务存储在 SQLite 中，由后台调度器执行。'),

    h.h3('13.2.26 system_info'),
    h.p('系统信息查询。CPU 使用率/核心数、内存使用量/总量、磁盘使用量、网络接口、运行进程列表。基于 psutil。'),

    h.h3('13.2.27 translate'),
    h.p('多语言翻译。通过 LLM 驱动，支持任意语言对翻译。参数：text（待翻译文本）、from_lang（源语言）、to_lang（目标语言）。'),

    h.h3('13.2.28 weather'),
    h.p('天气查询。通过 Open-Meteo API 获取实时天气数据。支持按城市名或经纬度查询。返回温度、湿度、风速、降水概率等。'),

    h.h3('13.2.29 web_search'),
    h.p('网络搜索。关键词搜索并提取结果摘要。支持指定搜索引擎和结果数量。'),

    h.h2('13.3 结晶技能（crystallized/）'),
    h.p('结晶技能是学习循环自动生成的技能。当 Evaluator 判定一次交互值得学习时，Reflector 提取可重复模式，Crystallizer 将其写入 crystallized/ 目录的 SKILL.md 文件，并注册到技能系统。经过 Nudge 用户确认后永久激活。当前已验证的结晶技能包括：calculate-and-search-meaning、multi-region-gdp-aggregation、read-and-validate-yaml-config、sales-analysis-by-region 等。'),
  ];
}

function chapter14() {
  return [
    h.h1('第十四章 桌面应用（desktop）'),
    h.p('桌面应用层包含 FastAPI 后端服务、Electron 桌面壳和 React 前端 UI 三部分。'),

    h.h2('14.1 API 服务（desktop/server/api.py）'),
    h.p('FastAPI 后端服务。提供 REST API 和 SSE 流式输出。核心端点：'),
    h.bullet('POST /api/chat — Agent 对话（支持 SSE 流式）'),
    h.bullet('GET /api/agents — Agent 列表和 CRUD'),
    h.bullet('GET /api/skills — 技能列表和搜索'),
    h.bullet('GET /api/memory — 记忆搜索'),
    h.bullet('POST /api/knowledge-base — 知识库操作'),
    h.bullet('GET /api/health — 健康检查'),
    h.bullet('静态文件服务 — SPA catch-all 路由'),
    h.p('UI 静态文件搜索路径优先级：desktop/ui/dist 优先于 gleanchwah/ui_dist。sys.path 使用 append 避免覆盖开发目录。'),

    h.h2('14.2 认证（desktop/server/auth.py）'),
    h.p('API 认证模块。JWT 令牌验证、RBAC 权限检查、用户会话管理。'),

    h.h2('14.3 Electron 桌面壳（desktop/electron/）'),
    h.p('Electron 跨平台桌面壳。main.js 主进程，preload.js 预加载脚本，updater.js 自动更新。创建 BrowserWindow 加载 React 前端。'),

    h.h2('14.4 React 前端 UI（desktop/ui/）'),
    h.p('React + Vite + TailwindCSS 前端。组件包括：'),
    h.bullet('ChatPanel — 对话面板（支持 SSE 流式）'),
    h.bullet('AgentPanel — Agent 管理面板'),
    h.bullet('Dashboard — 仪表盘'),
    h.bullet('KnowledgeBase — 知识库管理'),
    h.bullet('OrchestratorDAG — 编排流程 DAG 可视化'),
    h.bullet('Settings — 设置面板'),
    h.bullet('Sidebar — 侧边栏导航'),
    h.bullet('SkillsStore — 技能商店'),
    h.bullet('SupplyChainDashboard — 产销数据面板'),
    h.bullet('AgentActivity — Agent 活动监控'),
    h.bullet('ArtifactsPanel — 产物面板'),
    h.bullet('DocumentViewer — 文档查看器'),
    h.bullet('ErrorBoundary — 错误边界'),
    h.bullet('Toast — 通知提示'),
    h.p('Vite 构建：npx vite build → dist/（JS 244KB + CSS 26KB + index.html），1539 modules。useStore.ts 状态管理（Zustand 风格）。'),

    h.h2('14.5 E2E 测试（desktop/e2e/）'),
    h.p('Playwright E2E 冒烟测试（smoke.spec.ts）。playwright.config.ts 测试配置。'),

    h.h2('14.6 语音交互（gleanchwah/speech/）'),
    h.p('语音交互模块，提供 TTS（文本转语音）和 STT（语音转文本）能力，为桌面应用提供语音输入输出通道。'),
    h.p('TTS 类：优先使用 edge-tts（微软 Edge 在线语音合成，支持 zh-CN-XiaoxiaoNeural 等中文语音），未安装时回退到操作系统原生 TTS（Windows SAPI / macOS say / Linux espeak）。convert(text) 异步返回 WAV 音频字节。'),
    h.p('STT 类：优先使用 OpenAI Whisper（本地模型，支持中文），未安装时回退到 speech_recognition 库（Google 语音识别 API）。transcribe(audio_bytes) 异步返回识别文本。'),
    h.p('便捷函数：speak(text) 同步 TTS 封装：listen(file_path) 同步 STT 封装。所有可选依赖缺失时优雅降级，不抛异常。'),

    h.h2('14.7 沙箱执行器（gleanchwah/sandbox/）'),
    h.p('隔离子进程执行器。SandboxExecutor 将所有子进程调用委托给 gleanchwah.security.safe_subprocess，遵循 shell-free 执行策略（§5.5），避免维护两套并行的子进程实现。'),
    h.p('核心方法：exec_python(code, timeout) 将代码写入临时文件并以 sys.executable -u 执行，返回含 stdout/stderr/returncode 的字典；exec_shell(cmd, timeout) 安全执行 Shell 命令。安全限制：默认超时 30 秒、输出截断 100KB、资源限制。'),
  ];
}

function chapter15() {
  return [
    h.h1('第十五章 开发需求文档'),

    h.h2('15.1 功能需求（FR）'),
    h.table({
      widths: [800, 4200, 800, 3000],
      header: ['编号', '需求', '优先级', '来源'],
      rows: [
        ['FR-01', 'HostAgent FSM 任务状态机', 'P0', 'UFO²'],
        ['FR-02', 'Blackboard Agent 间通信', 'P0', 'UFO²'],
        ['FR-03', 'Puppeteer API/GUI 混合执行', 'P0', 'UFO²'],
        ['FR-04', 'Chart Engine 语义化图表编译', 'P0', 'Flint'],
        ['FR-05', 'API 鉴权 + 审计 + 加密', 'P0', '安全门槛'],
        ['FR-06', 'UIA + 视觉混合控件识别', 'P1', 'UFO²'],
        ['FR-07', 'Speculative 多步规划', 'P1', 'UFO²'],
        ['FR-08', 'GEP 技能进化引擎', 'P1', 'Evolver'],
        ['FR-09', 'Nudge Bridge 硬门控 + 回滚', 'P1', '安全门槛'],
        ['FR-10', 'MCP 扩展协议适配', 'P1', 'Goose'],
        ['FR-11', 'AppAgent 应用专属知识库', 'P2', 'UFO²'],
        ['FR-12', '跨设备状态同步', 'P2', 'Omi'],
        ['FR-13', 'Prompt Kits 私有部署', 'P2', 'prompts.chat'],
        ['FR-14', 'Sana 图像生成后端', 'P2', 'Sana'],
        ['FR-15', 'PiP 虚拟桌面隔离', 'P3', 'UFO²'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('15.2 非功能需求（NFR）'),
    h.table({
      widths: [1000, 3000, 5500],
      header: ['编号', '需求', '指标'],
      rows: [
        ['NFR-01', '性能', 'API 响应 <100ms p95'],
        ['NFR-02', '安全', 'OWASP Top 10 全覆盖；0 高危漏洞'],
        ['NFR-03', '测试覆盖', '核心模块 ≥80% 行覆盖'],
        ['NFR-04', '许可证', 'MIT，上游 7 项目兼容性审计通过'],
        ['NFR-05', '供应链', 'SBOM 生成 + 依赖锁定 + 漏洞扫描'],
        ['NFR-06', '可观测', '全链路审计日志 + FSM 轨迹回放'],
        ['NFR-07', '跨平台', 'Windows 优先，Linux/macOS 兼容'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('15.3 质量目标'),
    h.table({
      widths: [2500, 1000, 1000, 1000, 4000],
      header: ['评估维度', '权重', '初始', '目标', '关键举措'],
      rows: [
        ['技术架构', '30%', '8.0', '9.5', 'FSM+Puppeteer / MCP / Planner / UIA / AppAgent'],
        ['安全合规', '30%', '8.0', '9.5', 'JWT+RBAC+Audit+Vault / Nudge / PromptGuard'],
        ['产品商业化', '20%', '6.5', '9.0', 'Electron+React / PiP / Sync / Sana'],
        ['社区生态', '20%', '7.0', '9.0', '仓库+治理+SBOM+CI / v0.4.0 tag'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
  ];
}

function chapter16() {
  return [
    h.h1('第十六章 开发文档'),

    h.h2('16.1 版本规划'),
    h.table({
      widths: [1500, 3000, 5500],
      header: ['版本', '核心命题', '关键交付'],
      rows: [
        ['v0.5.0（规划中）', '整合 + Chart Engine + UIP', '消除双实现、Chart Engine 抽象层、UIP 统一接口'],
        ['v0.6.0', 'UIA + Speculative + MCP', '自动化核心：控件识别、多步规划、MCP 适配'],
        ['v0.7.0', 'GEP 自进化 + AppAgent', '智能进化核心：基因进化、应用专属 Agent'],
        ['v0.8.0', '生态整合', 'Omi 同步/捕获、Prompt Kits、Sana'],
        ['v1.0.0', '产品化 + 复评 9.5/10', '完整产品化、社区建设、复评'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('16.2 目录结构'),
    h.p('项目根目录结构如下：'),
    h.bullet('gleanchwah/ — Python 核心包（17 个顶层模块）'),
    h.bullet('desktop/ — 桌面应用（Electron + React + FastAPI）'),
    h.bullet('docs/ — 项目文档（需求/计划/档案/评估/教程）'),
    h.bullet('deploy/ — 部署配置（Nginx/Prometheus/Helm/env.example）'),
    h.bullet('scripts/ — 开发辅助脚本'),
    h.bullet('tests/ — 测试文件'),
    h.bullet('Dockerfile / docker-compose.yml — 容器化配置'),
    h.bullet('pyproject.toml — Python 项目配置'),

    h.h2('16.3 开发规范'),
    h.p('命名规范：项目名 GleanChwah（拾遗），Python 包名 gleanchwah，旧称 gleanchwah/拾遗/glean 一律废弃。'),
    h.p('提交规范：Conventional Commits（feat/fix/refactor/docs/test/chore）。'),
    h.p('安全规范：禁止 shell=True、禁止明文存储密钥、禁止 except:pass（改为 logger.debug）、所有 API 端点需 RBAC 保护。'),
    h.p('测试规范：核心模块 ≥80% 行覆盖，900 个测试用例（53 个测试文件），0 失败。'),

    h.h2('16.4 Docker 部署'),
    h.p('多阶段构建：Stage 1（builder）安装依赖编译，Stage 2（runtime）仅含运行时。非 root 用户（gleanchwah），tini 信号处理，健康检查。'),
    h.p('Docker Compose 服务矩阵：API（默认）、PostgreSQL（multi-tenant profile）、Redis（multi-tenant）、Nginx（production profile）、Prometheus + Grafana（monitoring profile）。'),

    h.h2('16.5 CI/CD'),
    h.p('CI 流水线：代码检查 → 测试 → 构建 → 部署。依赖锁定 + SBOM 生成 + 漏洞扫描。跨平台兼容性矩阵（Windows/Linux）。'),
  ];
}

function chapter17() {
  return [
    h.h1('第十七章 进度档案'),

    h.h2('17.1 版本演进里程碑'),
    h.table({
      widths: [1500, 2500, 1500, 4500],
      header: ['版本/阶段', '核心内容', '测试数', '关键变更'],
      rows: [
        ['v0.1.0', 'gleanchwah 初始版本', '61', '27 skills, 41 API（v0.1 时）, Electron shell'],
        ['v0.1.1', '流式 SSE 输出', '61', 'Server-Sent Events 流式输出'],
        ['v0.1.2', 'Token 计数', '61', 'Token counting'],
        ['v0.2.0', '统一业务数据库', '61', 'business.db 统一数据层'],
        ['v0.3.0', 'CJK 分词 + API 认证', '61', 'FTS5 jieba 分词, API 认证'],
        ['v0.4.0', 'GEP 自进化引擎', '96', '自进化引擎, MCP 适配器, AppAgent'],
        ['深度打磨', 'CI + 命名 + README', '751', 'CI 修复, 命名统一, 审查报告'],
        ['P0-P3 修复', '34 项全量修复', '751', 'SQL 注入, RBAC, RLS, 语义路由'],
        ['真实 API 调试', 'DeepSeek 验证', '751', '4 bug 修复, 15 轮验证 100%'],
        ['FTS5 重构', '白名单净化', '751', '白名单模式 + phrase-wrap + 25 测试'],
        ['文档 + 说明书', '62 处修复', '757', '三轮文档修正 + 8 章产品说明书'],
        ['阶段一', 'UI 构建', '757', 'Vite 构建 + 静态服务 + 依赖安装'],
        ['阶段二', '学习循环验证', '757', 'model_factory 透传 + 5 场景 E2E'],
        ['阶段三', '企业适配', '828', 'SSO 路由 + 安全中间件 + 计费 API'],
        ['阶段四', 'SaaS 就绪', '828', 'OWASP 测试 + PG 迁移 + Docker 加固'],
        ['Forage+L2', '外环觅食+L2自应用', '900', 'BrowserSource, LinkCrawl, AgentSim, code-context-graph'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('17.2 测试演进'),
    h.table({
      widths: [3500, 1500, 1500, 1500, 1500],
      header: ['里程碑', '测试数', '通过', '跳过', '失败'],
      rows: [
        ['初始评估', '61', '61', '0', '0'],
        ['P0 修复后', '96', '96', '0', '0'],
        ['深度测试套件', '751', '751', '12', '0'],
        ['跨平台修复后', '751', '751', '12', '0'],
        ['第一阶段后', '757', '757', '4', '0'],
        ['第三+四阶段后', '828', '828', '4', '0'],
        ['Forage+L2 后', '900', '900', '4', '0'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('17.3 评分演进'),
    h.p('初始评估 5.4/10 → 系统性审查 7.1/10 → 深度打磨后 7.5+/10。关键提升：安全（RBAC+RLS+OWASP）、架构（FSM+Puppeteer+GEP）、测试（61→900，53 个测试文件）、文档（62 处修复 + 产品说明书）、部署（Docker+Nginx+监控）。'),
  ];
}

function chapter18() {
  return [
    h.h1('第十八章 实施档案'),

    h.h2('18.1 P0-P3 问题修复记录'),
    h.table({
      widths: [800, 3000, 6200],
      header: ['级别', '问题', '修复方案'],
      rows: [
        ['P0', 'SQL 注入风险', '新增 validate_schema_access() 白名单校验'],
        ['P0', '技能名不一致', '统一技能注册名与文件名'],
        ['P1', '重复 HTTP 客户端创建', '抽取公共 httpx.Client 连接池复用'],
        ['P1', '沙箱降级无告警', '降级时输出 WARNING 级别日志'],
        ['P1', 'skills 注册逻辑重复', '统一注册入口'],
        ['P1', '线程安全问题', '添加 RLock 保护共享状态'],
        ['P1', '异常处理缺失', '补充 try/except 和错误恢复'],
        ['P2', '缺少 RBAC 权限矩阵', '新增 security/rbac.py，4 级角色 × 10 资源 × 4 操作'],
        ['P2', '缺少语义路由', '新增语义路由模块'],
        ['P2', '学习循环无验证', '新增端到端验证脚本'],
        ['P2', '缺少数据库级 RLS', '新增 multi_tenant/rls.py，SQLite 视图行级隔离'],
        ['P2', '插件管理重复', '移除废弃的重复管理器，统一插件逻辑'],
        ['P2', 'MemoryBackend 协议缺失', '新增 protocols.py 结构化类型协议'],
        ['P2', '环境配置不统一', '统一 env/config 约定'],
        ['P3', '文档错误', '三轮修复 62 处'],
        ['P3', '代码风格', '类型注解补充、长函数拆分'],
        ['P3', '测试补全', 'jieba skipif、容错导入、mock 修复'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('18.2 真实 API 调试记录'),
    h.p('使用 DeepSeek API（deepseek-chat 模型）进行 15 轮真实 LLM 调用验证，发现并修复 4 个运行时 Bug：'),
    h.bullet('模型名错误：代码硬编码 deepseek-coder，API 已更新为 deepseek-chat。全量替换 31 处。'),
    h.bullet('FTS5 特殊字符：查询未转义导致失败。重构为白名单净化 + phrase-wrap。'),
    h.bullet('技能名不匹配：注册名与调用名不一致。统一映射。'),
    h.bullet('验证脚本缺失：无端到端验证。新增 verify_api.py。'),

    h.h2('18.3 学习循环端到端验证'),
    h.p('5 个场景通过 DeepSeek LLM 实测，4/5 成功结晶技能，1/5 正确跳过：'),
    h.table({
      widths: [2500, 1500, 1200, 3000, 1800],
      header: ['场景', '信号类型', '置信度', '技能名称', '结果'],
      rows: [
        ['多步骤工具链', 'new_skill', '0.85', 'calculate-and-search-meaning', '结晶成功'],
        ['重复工具使用', 'new_skill', '0.90', 'multi-region-gdp-aggregation', '结晶成功'],
        ['错误恢复', 'new_skill', '0.85', 'read-and-validate-yaml-config', '结晶成功'],
        ['简单单步查询', 'ignore', '0.20', 'N/A', '正确跳过'],
        ['数据分析流水线', 'new_skill', '0.95', 'sales-analysis-by-region', '结晶成功'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('18.4 OWASP Top 10 安全验证'),
    h.table({
      widths: [3000, 7000],
      header: ['OWASP 类别', '验证结果'],
      rows: [
        ['A01: Broken Access Control', 'RBAC 权限矩阵 7 项测试通过，RLS 租户隔离验证通过'],
        ['A02: Cryptographic Failures', 'Vault 加解密、nonce 唯一性、JWT 过期/签名校验 6 项通过'],
        ['A03: Injection', 'SQL 注入防护、命令注入防护、FTS5 过滤 6 项通过'],
        ['A04: Insecure Design', '速率限制、审计、配额拦截存在性 4 项通过'],
        ['A05: Security Misconfiguration', 'SSO mock 默认关闭、Docker 非 root、Webhook 签名 6 项通过'],
        ['A07: Auth Failures', 'JWT 短时效、密码哈希、密码最小长度 4 项通过'],
        ['A09: Logging Failures', '审计 DB 初始化、敏感头不存储 4 项通过'],
        ['A10: SSRF', 'Webhook 管理、OAuth redirect_uri、CSRF state 3 项通过'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
  ];
}

function chapter19() {
  return [
    h.h1('第十九章 参考项目与文档'),

    h.h2('19.1 参考项目'),
    h.p('GleanChwah 借鉴了以下开源项目的设计理念和技术方案：'),
    h.table({
      widths: [2000, 2000, 6000],
      header: ['项目', '借鉴内容', '在拾遗中的实现'],
      rows: [
        ['微软 UFO²', 'HostAgent FSM、Blackboard、Puppeteer、AppAgent、Speculative Planner、PiP 虚拟桌面', 'core/fsm/ 三件套 + agents/app_agent.py + planner/speculative.py + virtual_desktop.py'],
        ['Flint', '语义化图表编译引擎、ECharts spec 生成', 'engine/visualization/ + skills/builtin/flint_chart.py'],
        ['Goose', 'MCP（Model Context Protocol）扩展协议', 'plugin/adapters/mcp_adapter.py'],
        ['Omi', '跨设备记忆同步、CRDT 合并、全量捕获', 'core/sync_client.py（SyncHub + SyncClient）'],
        ['Evolver', '基因表达编程自进化引擎', 'learning/gep/ 七件套'],
        ['prompts.chat', 'Prompt Kits 私有部署', 'core/expert_kits.py（预配置技能包）'],
        ['Sana', '图像生成后端', 'plugin/adapters/sana_adapter.py'],
        ['OpenClaw', '四层记忆架构（L0-L3）', 'core/memory.py（UnifiedMemory）'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('19.2 项目文档索引'),
    h.table({
      widths: [4000, 6000],
      header: ['文档', '内容'],
      rows: [
        ['PROJECT_MASTER_DOC.md', '完整开发文档（需求+技术+计划三合一总纲）'],
        ['PROJECT_REQUIREMENTS.md', '统一开发需求文档（三份源文档整合）'],
        ['DEVELOPMENT_PLAN.md', '开发方案（v0.5.0 四周计划）'],
        ['DEVELOPMENT_ARCHIVE.md', '统一开发档案（设想与代码逐条对照）'],
        ['ARCHITECTURE_UPGRADE_v0.4.0.md', '五层融合架构 + Flint 底层预留 + UIP 接口设计'],
        ['SYSTEMATIC_REVIEW_v0.5.0.md', '系统性审查报告（16 维度扫描）'],
        ['ISSUE_LIST_v0.5.0.md', '问题清单（34 项 P0-P3）'],
        ['DEEP_REVIEW_20260725.md', '深度审查报告'],
        ['EXECUTIVE_BRIEFING.md', '执行摘要'],
        ['SYSTEM_AUDIT_REPORT.md', '系统审计报告'],
        ['PROJECT_COMPREHENSIVE_REPORT.md', '项目综合报告'],
        ['CONVENTIONAL_COMMITS.md', '提交规范'],
        ['OPEN_SOURCE_LICENSE_GUIDE.md', '开源许可证指南'],
        ['SIGNING.md', '代码签名指南'],
        ['PIA.md', '隐私影响评估'],
        ['FORAGE_REPORT_20260727T005120Z.md', '觅食报告'],
        ['FUSION_SYMPHONY_OPENSPACE.md', '融合交响开放空间'],
        ['merge-map.md', '合并映射图'],
        ['progress-report.md', '进度报告'],
        ['hermes-analysis.md', 'Hermes 分析'],
        ['CHANGELOG.md', '变更记录（92 commits 全索引）'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('19.3 归档文档'),
    h.p('docs/archive/ 目录包含以下归档文档：EVALUATION_REPORT.md（评估报告）、EVALUATION_REPORT_DEEP.md（深度评估）、EVAL_DEEP_20260725.md、EVAL_FIX_REPORT_20260725.md、EVAL_FULL_20260724.md、EVAL_FULL_20260725.md、FINAL_REPORT.md（最终报告）、GLEANCHWAH_FULL_EVALUATION.md、IMPLEMENTATION_REPORT.md（实施报告）、OLAP_BUG_FIX.md、PRODUCTION_READINESS_REPORT.md（生产就绪报告）、PROJECT_PROGRESS_EVAL.md、RENAME_REPORT.md（重命名报告）、SENIOR_DEV_EVALUATION.md（高级开发者评估）、TEAM_CODE_QUALITY_STANDARDS.md、UI_UPGRADE_REPORT.md、VERIFY_20260725.md。'),

    h.h2('19.4 博客与教程'),
    h.p('docs/blog/ 包含三篇技术博客：architecture-design.md（架构设计）、enterprise-security.md（企业安全）、learning-loop.md（学习循环）。docs/tutorials/ 包含两个 Jupyter Notebook 教程：quickstart.ipynb（快速入门）和 plugin-dev.ipynb（插件开发）。'),

    h.h2('19.5 部署配置'),
    h.p('deploy/ 目录包含生产部署配置：nginx.conf（Nginx 反向代理，TLS 硬化 + 安全头 + 速率限制）、prometheus.yml（Prometheus 监控配置）、env.example（环境变量模板）、helm/（Helm Charts，Kubernetes 部署）。'),
  ];
}

function chapter20() {
  return [
    h.h1('第二十章 附录'),

    h.h2('20.1 CLI 命令'),
    h.table({
      widths: [3500, 6500],
      header: ['命令', '功能'],
      rows: [
        ['gleanchwah run', '启动交互式会话'],
        ['gleanchwah config', '查看或设置配置'],
        ['gleanchwah skills', '列出或搜索技能'],
        ['gleanchwah agents', '列出或管理 Agent'],
        ['gleanchwah kits', '列出或应用专家技能包'],
        ['gleanchwah learning', '查看学习轨迹和待处理提案'],
        ['gleanchwah evolve', '对指定技能执行 GEP 自我调教进化'],
        ['gleanchwah desktop', '启动桌面 API + UI 服务'],
        ['gleanchwah install-deps', '安装可选重依赖'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('20.2 API 端点汇总'),
    h.table({
      widths: [1000, 4500, 1500, 3000],
      header: ['方法', '路径', '权限', '功能'],
      rows: [
        ['POST', '/api/chat', '认证', 'Agent 对话（支持 SSE）'],
        ['GET', '/api/agents', '认证', 'Agent 列表'],
        ['POST', '/api/agents', 'admin', '创建 Agent'],
        ['GET', '/api/skills', '公开', '技能列表'],
        ['GET', '/api/memory', '认证', '记忆搜索'],
        ['GET', '/api/health', '公开', '存活探针'],
        ['GET', '/api/ready', '公开', '就绪探针'],
        ['GET', '/api/sso/providers', '公开', 'SSO 提供商列表'],
        ['GET', '/api/sso/authorize/{provider}', '公开', 'SSO 授权重定向'],
        ['GET', '/api/sso/callback/{provider}', '公开', 'SSO OAuth 回调'],
        ['POST', '/api/sso/register', 'admin', '注册 SSO 提供商'],
        ['GET', '/api/billing/quota', 'config:read', '查询配额'],
        ['POST', '/api/billing/quota', 'config:update', '设置配额'],
        ['GET', '/api/billing/usage/monthly', 'config:read', '月度用量'],
        ['GET', '/api/billing/summary', 'config:read', '组织汇总'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('20.3 速率限制配置'),
    h.table({
      widths: [2500, 2000, 5500],
      header: ['角色', '请求/分钟', '说明'],
      rows: [
        ['anonymous', '30', '未认证用户'],
        ['viewer', '60', '只读用户'],
        ['operator', '120', '日常操作用户'],
        ['admin', '300', '管理员'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('20.4 提交记录统计'),
    h.table({
      widths: [4000, 2000, 4000],
      header: ['阶段', 'Commit 数', '关键 Commit'],
      rows: [
        ['原始项目', '42', '2b7a9f8 → c891ab7'],
        ['深度打磨', '1', 'd46b8e9'],
        ['P0 修复', '1', '8eb36c8'],
        ['P1 修复', '1', '313c935'],
        ['P2 修复', '1', 'f14b6fd'],
        ['真实 API 调试', '2', '1713bca, 83fcfe6'],
        ['FTS5 重构', '1', '56017e1'],
        ['代码库检查', '3', '49bd696, e3542f0, 5b1a84e'],
        ['文档修正', '3', '92cf99d, eacf652, 0546ee2'],
        ['系统性审查', '2', 'fd24e5b, 1addfd6'],
        ['P0-P3 全量修复', '5', 'dedaa9a, 0ea5638 等'],
        ['跨平台与测试+重构', '7', '55193c2, e752420, 77d21a5, d787b7f, d92312e, 0024324, d860718'],
        ['产品说明书', '1', 'a2157e2'],
        ['第一阶段', '1', 'b41e3a4'],
        ['第二阶段', '2', '84de907, c23ca98'],
        ['第三+四阶段', '1', '134832f'],
        ['变更记录+演进图', '2', 'c2a826c, 8b2b00d'],
        ['版本演进图浅色主题', '1', 'ba7f0b9'],
        ['多源觅食+学习循环增强', '2', '109611d, f7f539c'],
        ['code-context-graph', '1', 'a42fb18'],
        ['全景技术文档', '1', 'd68eeaf'],
        ['核心引擎层重写', '1', '59f46ed'],
        ['异常处理说明', '1', 'd5f8bb4'],
        ['L2+Forage+AgentSim', '3', 'd284f19, c1df154, 32208ab'],
        ['L1 Windows 路径修复', '1', '5f1f518'],
        ['L1-L2 集成测试', '1', '5dc72fc'],
        ['P0-P3 文档修正', '4', '495e6f1, 0e41584, 4a95ac6, 523f6e1'],
        ['合计', '92', '—'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),

    h.h2('20.5 许可证'),
    h.p('MIT License。上游 7 个参考项目的许可证兼容性审计已通过。详细审计记录见 docs/OPEN_SOURCE_LICENSE_GUIDE.md。'),

    h.h2('20.6 项目仓库'),
    h.p('Gitee: https://gitee.com/koko0200/glean-chwah.git'),
    h.p('文档日期: 2026-07-27'),
    h.p('版本: v0.4.0'),
    h.p('最终测试: 900 passed, 4 skipped, 0 failed'),
  ];
}

h.build({
  sections: [
    { noPageNumber: true, children: coverSection() },
    { ...hf, children: tocSection() },
    { ...hf, children: [
      ...chapter1(), ...chapter2(), ...chapter3(), ...chapter4(), ...chapter5(),
      ...chapter6(), ...chapter7(), ...chapter8(), ...chapter9(), ...chapter10(),
      ...chapter11(), ...chapter12(), ...chapter13(), ...chapter14(), ...chapter15(),
      ...chapter16(), ...chapter17(), ...chapter18(), ...chapter19(), ...chapter20(),
    ] },
  ],
}, [
  { type: 'coverColor', colors: ['1A5276', '2E86C1'], direction: 'vertical' },
]);
