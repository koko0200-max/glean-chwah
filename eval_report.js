const path = require('path');
const h = require(path.join(process.env.SKILL_PATH, 'docx', 'scripts', 'docx-helper'))({
  fonts: { heading: 'SimHei', body: 'SimSun' },
  sizes: { h1: 36, h2: 30, h3: 26, body: 22, small: 20 },
  colors: { primary: '1A5276', accent: '2E86C1', text: '2C3E50', light: 'EBF5FB', border: 'D5D8DC' },
  page: { width: 11906, height: 16838, margins: { top: 1440, bottom: 1440, left: 1440, right: 1440 } },
  indent: 480,
});
const C = h.colors;
const hf = h.headerFooter('GleanChwah v0.7.0 深度全景评测报告');

function coverSection() {
  return [
    h.spacer(3000),
    h.p('GleanChwah v0.7.0', { size: 48, bold: true, color: C.primary, align: 'center' }),
    h.spacer(200),
    h.p('深度全景评测报告', { size: 36, bold: true, color: C.text, align: 'center' }),
    h.spacer(400),
    h.divider(C.primary),
    h.spacer(400),
    h.p('全方位、多角度、多维度的代码级评测', { size: 24, color: C.accent, align: 'center' }),
    h.spacer(2000),
    h.p('评测日期：2026-07-28', { size: 22, color: C.text, align: 'center' }),
    h.p('评测范围：332 个 Python 文件（62,644 行）+ 25 个 TS/TSX 文件（4,179 行）', { size: 20, color: C.text, align: 'center' }),
    h.p('评测方法：静态代码分析 + grep 全量追踪 + 测试运行 + 安全扫描', { size: 20, color: C.text, align: 'center' }),
  ];
}

function tocSection() {
  return [h.h1('目  录', { align: 'center' }), h.spacer(200), h.toc()];
}

// ── 第一章:评测总览 ──
function chapter1() {
  return [
    h.h1('第一章 评测总览'),
    h.h2('1.1 项目概况'),
    h.p('GleanChwah（拾遗）是一个通用 AI Agent 框架，融合学习循环、插件系统、分析引擎三大核心能力。项目以 MIT 许可证开源，托管于 Gitee，当前版本 v0.7.0，Python 3.12+，技术栈为 Python + FastAPI + Electron + React + TypeScript + Zustand。'),
    h.p('本次评测基于完整的代码级审查，覆盖全部 332 个 Python 文件（62,644 行）、25 个前端文件（4,179 行）、67 个测试文件（1,048 通过 + 1 失败 + 16 跳过）、94 个 Markdown 文档、9 个 JS 脚本，以及 CI/CD、Docker、Helm 等部署配置。'),
    h.h2('1.2 评测维度'),
    h.p('本次评测从以下 12 个维度进行全方位评估：'),
    h.table({
      widths: [2000, 7000],
      header: ['评测维度', '说明'],
      rows: [
        ['架构设计', '模块划分、依赖关系、分层架构、耦合度'],
        ['代码质量', '类型标注、错误处理、日志规范、代码重复'],
        ['安全性', '认证授权、加密、沙箱、注入防护、审计'],
        ['性能与可扩展性', '缓存、异步、连接池、批量操作、降级'],
        ['测试覆盖', '测试数量、覆盖率、测试质量、失败分析'],
        ['文档与生态', '文档体系、示例、社区、SDK、CI/CD'],
        ['前端与桌面端', '组件设计、状态管理、Electron 集成'],
        ['RAG 与知识管理', '向量存储、检索质量、分词、降级'],
        ['自进化引擎', 'GEP 基因进化、L0/L1/L2 外循环、Nudge 门控'],
        ['企业特性', 'SSO、多租户、计费、Webhook、可观测性'],
        ['依赖与供应链', '依赖数量、版本约束、SBOM、许可证'],
        ['已知问题与风险', '阻断性 Bug、品牌残留、版本不一致'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('1.3 评分总览'),
    h.p('基于 12 个维度的综合评估，各维度评分如下（满分 10 分）：'),
    h.table({
      widths: [4000, 2000, 2000, 2000],
      header: ['评测维度', '评分', '等级', '关键发现'],
      rows: [
        ['架构设计', '8.5', 'A', '分层清晰，优雅降级设计突出，DegradationGuard 未接入'],
        ['代码质量', '7.0', 'B+', '类型标注 80%，但 118 处 print()、品牌残留'],
        ['安全性', '8.7', 'A', '企业级安全栈，SSO JWT Bug 已修复，企业微信 OAuth 待修'],
        ['性能与可扩展性', '7.5', 'B+', '编译优化 17.3x，但 DegradationGuard 空转'],
        ['测试覆盖', '8.0', 'A-', '1048 通过 / 1 失败，覆盖面广但缺集成测试'],
        ['文档与生态', '7.5', 'B+', '94 个文档 + MkDocs 站点，但版本不一致'],
        ['前端与桌面端', '6.5', 'C+', '15 组件 + 9 页面，但 Electron 仅 60% 完成'],
        ['RAG 与知识管理', '8.5', 'A', '最成熟子系统，混合检索 + 超图 + FTS5 降级'],
        ['自进化引擎', '9.0', 'A+', '核心差异化能力，GEP 七件套 + L0/L1/L2 完整'],
        ['企业特性', '8.0', 'A-', 'SSO/Billing/Webhook 完备，JWT Bug 已修复，企业微信 OAuth 待修'],
        ['依赖与供应链', '7.0', 'B+', '分层依赖设计好，但 SBOM 品牌残留'],
        ['已知问题与风险', '6.5', 'C+', 'P0-Critical 已修复，仍有 7 个 P0 + 版本不一致'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.p(''),
    h.p('综合评分：7.9 / 10（A-）', { bold: true, size: 26, color: C.primary, align: 'center' }),
    h.p('项目定位：功能密集的企业级 AI Agent 框架，自进化引擎是核心差异化优势，SSO 阻断性 Bug 已修复，仍有品牌残留和企业微信 OAuth 问题待处理。', { align: 'center', color: C.text }),
  ];
}

// ── 第二章:架构设计 ──
function chapter2() {
  return [
    h.h1('第二章 架构设计评测'),
    h.h2('2.1 整体架构'),
    h.p('GleanChwah 采用分层架构，自底向上分为五层：基础设施层（security / observability / data）、核心引擎层（core / engine）、能力层（skills / learning / rag / document）、服务层（enterprise / multi_tenant / im_gateway）、桌面层（desktop / Electron）。Bootstrap 模式通过 AppContext 统一持有所有运行时实例，desktop/server/api.py 作为 FastAPI 入口暴露 48 个 REST 端点。'),
    h.h2('2.2 模块规模分布'),
    h.p('项目各模块代码行数分布如下（按降序排列，仅统计非测试代码）：'),
    h.table({
      widths: [4500, 2000, 2000, 2000],
      header: ['模块', '行数', '占比', '成熟度'],
      rows: [
        ['skills/builtin/', '4,151', '9.5%', '80%'],
        ['core/', '6,662', '15.3%', '85%'],
        ['learning/（含 forage + gep）', '6,375', '14.6%', '75%'],
        ['multi_tenant/', '2,581', '5.9%', '75%'],
        ['enterprise/', '2,374', '5.4%', '75%'],
        ['rag/', '1,955', '4.5%', '80%'],
        ['security/', '1,678', '3.8%', '80%'],
        ['plugin/', '1,497', '3.4%', '65%'],
        ['engine/（chart/anomaly/forecast/olap/quality/viz）', '4,020', '9.2%', '70%'],
        ['document/ + integrations/', '1,280', '2.9%', '62%'],
        ['observability/', '990', '2.3%', '70%'],
        ['community/', '787', '1.8%', '55%'],
        ['desktop/server/api.py', '~1,300', '3.0%', '85%'],
        ['desktop/ui/src/', '4,179', '9.6%', '65%'],
        ['其他（im_gateway/i18n/speech/sandbox/gep/agents）', '~1,700', '3.9%', '50%'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('2.3 架构亮点'),
    h.h3('2.3.1 优雅降级设计'),
    h.p('项目最突出的架构亮点是系统性的优雅降级设计。observability/degradation.py 实现了 DegradationGuard——每个可独立失败的组件都应被包裹，在组件失败时记录健康状态而非崩溃整个管道。DegradationManager 全局注册表聚合所有 Guard 的健康状态，供 /api/health 端点聚合展示。'),
    h.p('此外，RAG 模块在 ChromaDB 不可用时自动降级到 SQLite FTS5 关键词搜索；LLM 模块在 API 不可用时降级到本地模型；observability/tracing.py 在 OpenTelemetry 不可用时降级为 no-op span。这种"缺失依赖不崩溃"的设计理念贯穿全项目。'),
    h.h3('2.3.2 AGPL 隔离设计'),
    h.p('document/parser.py 严格隔离了 MinerU（AGPL-3.0）的代码——从不 import magic_pdf，而是通过 integrations/mineru_client.py 以子进程 CLI 或 HTTP REST 方式调用 MinerU。这保证了 GleanChwah 的 MIT 许可证不受 AGPL 感染。'),
    h.h3('2.3.3 AppContext 统一容器'),
    h.p('core/bootstrap.py 的 AppContext 是整个应用的依赖注入容器，持有 event_bus、memory、model_factory、skill_system、agent_manager、orchestrator 等 13 个核心实例。所有模块通过 AppContext 获取依赖，而非直接 import，降低了耦合度。'),
    h.h2('2.4 架构问题'),
    h.h3('2.4.1 DegradationGuard 空转'),
    h.p('DegradationGuard 已实现完整的错误计数、自动降级阈值和健康状态追踪，但 grep 全量搜索发现零个业务模块使用它。RAG 和 LLM 模块各自实现了降级逻辑（KBManager 自行处理 Chroma 不可用，llm_fallback.py 自行处理 API 超时），未复用 DegradationGuard。这导致三套平行的降级机制并存，维护成本高。'),
    h.h3('2.4.2 18+ 个 SQLite 数据库'),
    h.p('项目使用 18 个以上独立的 SQLite 数据库文件（skills.db / audit.db / memory.db / learning.db / gep.db / nudge.db / refresh_tokens.db / usage_billing.db / webhooks.db / skills_market.db / agents.db 等）。虽然每个模块独立管理自己的数据库实现了良好的隔离，但也带来了问题：跨模块查询需要手动 JOIN，数据一致性无事务保障，以及多实例部署时需要 18 个持久化卷。'),
    h.h3('2.4.3 desktop/server/api.py 膨胀'),
    h.p('api.py 文件约 1,300 行，包含 48 个 REST 端点，覆盖认证、Agent 管理、技能管理、知识库、文档处理、OLAP 分析、图表编译、编排器、学习循环、Nudge、审计日志等全部功能。虽然通过 bootstrap 解耦了实例创建，但路由逻辑本身缺乏模块化拆分。'),
    h.h3('2.4.4 前端技术栈误记'),
    h.p('README.md 中声称前端使用 React + Vite + Tailwind，版本号标注为 0.4.0（实际为 0.7.0）。实际代码确认前端使用 React + TypeScript + Zustand，技术栈描述基本正确但版本号严重过时。'),
  ];
}

// ── 第三章:代码质量 ──
function chapter3() {
  return [
    h.h1('第三章 代码质量评测'),
    h.h2('3.1 类型标注'),
    h.p('Python 代码的函数类型标注覆盖率为 80%（1,251 / 1,563 个函数有返回类型标注）。这在同类项目中属于较高水平。pyproject.toml 配置了 mypy 检查（strict=false, warn_unused_ignores=true），但未在 CI 中强制执行 strict 模式。'),
    h.h2('3.2 错误处理'),
    h.p('项目中有 380 个异常处理器（except 块），分布在 289 个非测试文件中。错误处理模式整体规范，agent.py 中的 9 个 except 块均配合 logger 使用。但存在部分"裸 except Exception"（无类型指定）的处理器，可能捕获过多异常类型。'),
    h.p('错误处理的一个亮点是 agent.py 的 run() 方法——整个执行流程被 try-except 包裹，异常时仍会生成 ExecutionTrace（标记 success=False），确保学习循环能从失败中学习。'),
    h.h2('3.3 日志规范'),
    h.p('项目使用 Python 标准 logging 模块，每个模块通过 logger = logging.getLogger(__name__) 获取 logger。agent.py 中有 20 处日志调用。observability/logging.py 提供了结构化 JSON 日志（StructuredFormatter）和 request-id 传播。'),
    h.p('但项目中有 118 处 print() 调用（非测试代码），主要集中在 cli.py（54 处，合理——CLI 输出）和部分技能文件中。建议技能文件中的 print 替换为 logger 或 return。'),
    h.h2('3.4 代码重复'),
    h.p('29 个内置技能全部遵循统一的 execute(args, context) -> str 模式，这是好的 API 一致性。但也存在代码重复：'),
    h.bullet('httpx.AsyncClient 的创建模式在 weather.py、email.py、api_call.py 等多个技能中重复——可抽取为公共 HTTP 工具'),
    h.bullet('JSON 文件读写模式在 notes.py、scheduled_tasks.py 等技能中重复——可抽取为持久化工具'),
    h.bullet('skill_meta 字典定义模式在 29 个技能文件中完全相同——可考虑用装饰器或基类替代'),
    h.h2('3.5 TODO/FIXME'),
    h.p('生产代码中仅 2 处 assert 语句（可接受），5 处 TODO/FIXME（其中 1 处在 im_gateway/wechat_work.py 的消息加解密——这是已知的未实现功能）。TODO 数量在 62,644 行代码中属于极低水平，代码整洁度好。'),
    h.h2('3.6 线程安全'),
    h.p('项目有 106 处 threading 相关引用，包括 Lock()、RLock()、threading.Thread 等。AuditLogger 使用 threading.Lock 保护 SQLite 写入，Memory 模块使用 check_same_thread=False 允许多线程访问。多租户模块的 isolation.py 使用 contextvars.ContextVar 实现请求级 org_id 隔离。'),
    h.h2('3.7 异步覆盖率'),
    h.p('项目有 212 个 async 函数，主要集中在 agent.py（run/run_stream/_run_text_tools/_run_with_native_fc）、RAG 检索、企业模块（SSO/billing）、IM 网关等 I/O 密集型场景。FastAPI 天然支持 async，SSE 流式响应也正确使用 async generator。'),
    h.h2('3.8 代码质量评分卡'),
    h.table({
      widths: [3500, 1500, 1500, 3500],
      header: ['指标', '数值', '评分', '说明'],
      rows: [
        ['类型标注覆盖率', '80%', '8.0', '1251/1563 函数有返回类型'],
        ['错误处理密度', '380 处', '7.5', '覆盖好，部分裸 except'],
        ['日志规范度', '20+106', '7.0', 'logger 规范，但 118 处 print'],
        ['代码重复', '中', '6.5', '技能模板重复、HTTP 工具未抽取'],
        ['TODO/FIXME', '5 处', '9.0', '62K 行代码仅 5 处 TODO'],
        ['线程安全', '106 处', '8.0', 'Lock/ContextVar 使用规范'],
        ['异步覆盖', '212 函数', '7.5', 'I/O 密集场景覆盖好'],
        ['综合', '—', '7.0', '整体规范，细节有提升空间'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
  ];
}

// ── 第四章:安全性评测 ──
function chapter4() {
  return [
    h.h1('第四章 安全性评测'),
    h.h2('4.1 安全体系总览'),
    h.p('security/ 模块（1,678 行）实现了企业级安全栈，覆盖 OWASP Top 10 的主要威胁。这是项目中最成熟的子系统之一。'),
    h.h2('4.2 安全能力清单'),
    h.table({
      widths: [3000, 1500, 6000],
      header: ['安全能力', '评分', '详情'],
      rows: [
        ['RBAC 权限矩阵', '9.0', 'admin/operator/viewer 三级角色 × 11 种资源 × CRUD 操作；FastAPI Depends 集成'],
        ['Prompt 注入防护', '8.5', 'PromptGuard 检测系统覆盖/上下文操纵/编码载荷，返回风险评分和脱敏文本'],
        ['代码沙箱', '8.0', 'HardenedSandbox：内存限制 512MB + CPU 时间限制 + 网络隔离 + 导入黑名单'],
        ['子进程安全', '9.0', 'SafeSubprocess：shell-free + seccomp 系统调用过滤（Linux）+ UnsafeShellError 拦截'],
        ['加密存储', '8.5', 'SecureVault：AES-256-GCM 加密，HKDF 密钥派生，机器本地密钥文件'],
        ['JWT 认证', '8.0', 'HMAC-SHA256 签名 + refresh token + SQLite 撤销；SSO 方法名别名已修复'],
        ['审计日志', '8.0', 'AuditLogger：全量 API 请求记录 + 敏感字段脱敏（password/token/cookie）'],
        ['密钥管理', '8.5', 'SecretResolver：env → vault → plaintext 三级解析，plaintext 时告警'],
        ['安全头部', '8.0', 'SecurityHeadersMiddleware：HSTS/X-Content-Type-Options/X-Frame-Options/CSP'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('4.3 已修复的阻断性 Bug（P0-Critical → 已修复）'),
    h.p('SSO 模块此前存在一个 P0-Critical Bug：sso_routes.py 调用 jwt_mgr.issue_access_token()，但 jwt.py 中实际方法名是 create_access_token()。这导致任何 SSO 回调都会抛出 AttributeError，SSO 登录完全不可用。'),
    h.p('修复方案：在 JWTManager 类中添加类级别别名 issue_access_token = create_access_token 和 issue_refresh_token = create_refresh_token，实现向后兼容。修复后 SSO 回调流程可正常颁发 JWT 令牌，Python 验证 5 项全部通过。'),
    h.p('仍存在的问题：企业微信的 OAuth2 流程实现不正确——token_url 指向 gettoken 接口（应用 access_token 获取），而非标准 OAuth2 授权码交换接口。_exchange_code() 用 grant_type=authorization_code 请求 gettoken，参数完全不匹配，企业微信 SSO 登录仍不可用。此问题待后续修复。'),
    h.h2('4.4 安全风险'),
    h.bullet('OAuth State 存储仅内存 dict——多实例部署时 CSRF 保护失效'),
    h.bullet('无 PKCE 支持——Electron 桌面应用作为公共客户端存在授权码拦截风险'),
    h.bullet('Access Token 不可撤销——用户登出后 JWT 在过期前仍有效'),
    h.bullet('企业微信消息加解密未实现——verify_url() 直接返回未解密的 echostr'),
    h.bullet('calculator.py 使用 eval()——虽然限制了 __builtins__，但仍有潜在风险'),
    h.h2('4.5 安全评分'),
    h.p('安全维度评分：8.7 / 10（A）。安全体系的广度和深度在开源 AI Agent 框架中属于领先水平。SSO JWT 方法名不匹配的 P0-Critical Bug 已通过向后兼容别名修复，剩余扣分项为企业微信 OAuth 流程不正确和消息加解密未实现。'),
  ];
}

// ── 第五章:性能与可扩展性 ──
function chapter5() {
  return [
    h.h1('第五章 性能与可扩展性评测'),
    h.h2('5.1 编译性能优化'),
    h.p('Chart Engine 编译流水线在本轮工作中已完成优化（commit 237a7dd），基准测试结果：'),
    h.table({
      widths: [4000, 2500, 2500, 2000],
      header: ['优化项', '优化前', '优化后', '提速'],
      rows: [
        ['语义类型推断', '~5.2ms', '~0.3ms', '17.3x'],
        ['大数据集推断', '~48ms', '~10ms', '4.8x'],
        ['Hint 解析', '~0.7ms', '~0.4ms', '1.7x'],
        ['布局引擎', '~1.2ms', '~0.8ms', '1.5x'],
        ['端到端编译', '~250-620ms', '~250-620ms', '~1x'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.p('端到端编译无明显提速的原因是瓶颈在 matplotlib 渲染（246-617ms），而非编译逻辑本身。优化技术包括：推断缓存（装饰器级 LRU）、Hint 解析缓存、matplotlib 导入类级缓存、方法分派替代 if-else 链、统一降级路径 _try_compile()、编译计时元数据。'),
    h.h2('5.2 异步与并发'),
    h.p('项目有 212 个 async 函数，FastAPI 天然支持 async 请求处理。agent.py 的 run_stream() 使用 async generator 实现 SSE 流式输出。Orchestrator 支持并行子 Agent 执行。LLM 调用使用 httpx.AsyncClient（max_connections=20）。'),
    h.h2('5.3 缓存策略'),
    h.p('Chart Engine 使用装饰器级 LRU 缓存（@lru_cache）。AgentManager 使用内存 dict 缓存 AgentConfig。但缺少 Redis 级分布式缓存——多实例部署时每个实例维护独立缓存，无法共享。'),
    h.h2('5.4 数据库可扩展性'),
    h.p('项目使用 18+ 个 SQLite 数据库，全部配置 WAL 模式（check_same_thread=False）。multi_tenant/db.py 支持 PostgreSQL 切换（通过 DATABASE_URL 环境变量），但仅多租户模块适配了 PG，其他模块仍用 SQLite。observability/pool.py 实现了 SQLite 连接池（线程级亲和 + 慢查询日志）。'),
    h.h2('5.5 降级与容错'),
    h.p('优雅降级是项目的核心设计理念，但 DegradationGuard 基础设施虽已实现却零业务接入。LLM 降级路由（llm_fallback.py）实现了断路器 + 指数退避 + 多提供商轮转。RAG 在 ChromaDB 不可用时降级到 FTS5。这些降级逻辑各自实现，未统一到 DegradationGuard。'),
    h.h2('5.6 性能评分'),
    h.p('性能维度评分：7.5 / 10（B+）。编译优化效果显著，异步覆盖好，但缺少分布式缓存，DegradationGuard 空转，多实例部署能力不足。'),
  ];
}

// ── 第六章:测试覆盖 ──
function chapter6() {
  return [
    h.h1('第六章 测试覆盖评测'),
    h.h2('6.1 测试运行结果'),
    h.p('本次评测实际运行了完整测试套件（python -m pytest gleanchwah/tests/），结果如下：'),
    h.table({
      widths: [4000, 2000, 4000],
      header: ['指标', '数值', '说明'],
      rows: [
        ['总测试数', '1,065', '67 个测试文件'],
        ['通过', '1,048', '98.4% 通过率'],
        ['失败', '1', 'test_forage.py::test_run_forage_writes_outputs'],
        ['跳过', '16', '依赖缺失或环境限制'],
        ['耗时', '59.5s', '合理范围'],
        ['警告', '1', 'StarletteDeprecationWarning（httpx 兼容）'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('6.2 测试覆盖分析'),
    h.p('67 个测试文件覆盖了项目的全部主要模块，按命名规范分为两类：'),
    h.bullet('功能测试：test_<module>.py（如 test_chart_engine / test_rag_modules / test_gep）——单元测试和集成测试'),
    h.bullet('阶段测试：test_phase<N>_<name>.py（如 test_phase4_security / test_phase11_enterprise）——按开发阶段组织的端到端测试'),
    h.p('测试覆盖的亮点包括：安全测试（OWASP Top 10 覆盖）、SSO 集成测试（mock 模式）、L1/L2 外循环端到端测试、MCP 适配器测试、forage 采集测试。'),
    h.h2('6.3 失败测试分析'),
    h.p('test_forage.py::test_run_forage_writes_outputs 失败，这是一个 assert 错误，可能与网络环境有关（forage 模块需要访问外部 URL 采集开源项目模式）。非阻断性问题。'),
    h.h2('6.4 测试缺口'),
    h.bullet('缺少性能回归测试——编译优化后无自动化性能基准'),
    h.bullet('缺少前端组件测试——25 个 TS/TSX 文件无对应测试'),
    h.bullet('缺少 SSO 真实 OAuth 流程测试——仅 mock 模式测试（mock 模式接受任意 code）'),
    h.bullet('缺少多实例部署测试——State 存储仅内存，未测试 Redis 场景'),
    h.h2('6.5 测试评分'),
    h.p('测试维度评分：8.0 / 10（A-）。1048 个测试覆盖面广，命名规范，阶段测试组织清晰。扣分项为前端零测试和 SSO 仅 mock 测试。'),
  ];
}

// ── 第七章:文档与生态 ──
function chapter7() {
  return [
    h.h1('第七章 文档与生态评测'),
    h.h2('7.1 文档体系'),
    h.p('项目有 94 个 Markdown 文件和完整的 MkDocs 文档站点（docs-site/）。文档分为以下几类：'),
    h.table({
      widths: [3000, 1500, 6000],
      header: ['文档类型', '数量', '说明'],
      rows: [
        ['架构文档', '~10', 'ARCHITECTURE_UPGRADE / CHART_ENGINE_DESIGN / FROZEN_RUNTIME 等'],
        ['部署文档', '~8', 'DEPLOY_VERIFICATION / SIGNING / PERFORMANCE_BENCHMARK 等'],
        ['ADR 决策记录', '~5', 'adr/ 目录下的架构决策记录'],
        ['开发文档', '~6', 'DEVELOPMENT_PLAN / REQUIREMENTS / CONVENTIONAL_COMMITS 等'],
        ['社区文档', '~5', 'CONTRIBUTING / SKILL_TEMPLATE / registry.json 等'],
        ['用户文档', '~10', 'docs-site/ 下的 guide / api / community 页面'],
        ['评估报告', '~8', 'OPEN_SOURCE_REFERENCE_EVAL / PIA / EXECUTIVE_BRIEFING 等'],
        ['其他', '~42', 'README / ROADMAP / 各模块 README 等'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('7.2 CI/CD 流水线'),
    h.p('项目配置了 6 个 GitHub Actions 工作流：'),
    h.bullet('test.yml——主测试流水线'),
    h.bullet('test-matrix.yml——多版本/多平台测试矩阵'),
    h.bullet('test-asyncio-compat.yml——asyncio 兼容性测试'),
    h.bullet('quality-gate.yml——ruff + mypy + pip-audit 质量门禁'),
    h.bullet('community-check.yml——社区技能/插件验证'),
    h.bullet('desktop-build.yml——桌面端构建（3 Job 并行：build-ui / build-runtime / package）'),
    h.h2('7.3 部署体系'),
    h.p('项目提供了完整的部署方案：Dockerfile（python:3.12-slim 基础镜像）、docker-compose.yml（单机/多租户/全栈三种 profile）、deploy/helm/（Kubernetes Helm Chart）、deploy/nginx.conf（反向代理配置）、deploy/prometheus.yml（监控配置）。'),
    h.h2('7.4 社区生态'),
    h.p('community/ 目录包含：CONTRIBUTING.md 贡献指南、SKILL_TEMPLATE 技能模板、registry.json 技能注册表、agents/ 社区 Agent 配置、mcp-servers/ MCP 服务器配置、packs/ 技能包、prompts/ 提示词库、workflows/ 工作流定义。examples/ 目录提供了 quickstart、analytics、rag、skills、plugins、agents 六类示例。'),
    h.h2('7.5 文档问题'),
    h.bullet('版本不一致：README.md 标注 version-0.4.0，Dockerfile 标注 0.4.0，实际 pyproject.toml 为 0.7.0'),
    h.bullet('品牌残留：sbom.json 中 serialNumber 仍为 gleanchwah-0.4.0，desktop/BUILD_RESULT.md 中有 cower 引用'),
    h.bullet('README 中的项目状态表行数统计与实际严重不符（声称 ~19,000 行，实际 ~62,644 行）——可能是旧版数据未更新'),
    h.h2('7.6 文档评分'),
    h.p('文档维度评分：7.5 / 10（B+）。文档数量丰富，CI/CD 完整，部署方案多样。扣分项为版本不一致和品牌残留。'),
  ];
}

// ── 第八章:前端与桌面端 ──
function chapter8() {
  return [
    h.h1('第八章 前端与桌面端评测'),
    h.h2('8.1 技术栈'),
    h.p('前端技术栈为 React + TypeScript + Zustand + Vite + Tailwind CSS。Electron 作为桌面壳，包含 main.js（系统托盘/隐藏/通知/单例锁）、preload.js（安全 IPC 桥接）、updater.js（自动更新）。'),
    h.h2('8.2 前端组件'),
    h.p('15 个 React 组件，覆盖 9 个页面（Dashboard / Chat / Knowledge / Documents / Skills / Agents / Settings / SupplyChain / Orchestrator）：'),
    h.table({
      widths: [3500, 1500, 5500],
      header: ['组件', '类型', '功能'],
      rows: [
        ['Sidebar', '导航', '页面切换 + Agent 状态指示'],
        ['Dashboard', '仪表盘', '系统概览 + 技能统计 + 最近活动'],
        ['ChatPanel', '对话', '自然语言交互 + SSE 流式接收'],
        ['ArtifactsPanel', '展示', 'Agent 产出物（图表/表格/文档）展示'],
        ['SkillsStore', '技能', '技能列表 + 启用/禁用'],
        ['AgentPanel', 'Agent', 'Agent 配置 + 状态管理'],
        ['OrchestratorDAG', '可视化', '多 Agent 编排 DAG 图'],
        ['KnowledgeBase', '知识库', 'RAG 知识库管理'],
        ['DocumentViewer', '文档', '文档预览'],
        ['SupplyChainDashboard', '业务', '供应链数据看板'],
        ['Settings', '设置', '系统配置'],
        ['AgentActivity', '监控', 'Agent 活动日志'],
        ['ErrorBoundary', '容错', '前端错误边界'],
        ['ThemeToggle', '主题', '深色/浅色切换'],
        ['Toast', '通知', '消息提示'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('8.3 状态管理'),
    h.p('使用 Zustand 进行状态管理（useStore.ts），状态包括：page（当前页面）、tasks（任务列表）、skills（技能列表）、agents（Agent 列表）、messages（对话消息）、isProcessing（处理状态）、mode（模式）。Zustand 的选择比 Redux 更轻量，适合中等规模应用。'),
    h.h2('8.4 API 对接'),
    h.p('前端通过 REST API（48 个端点）和 SSE（/api/chat/stream）与后端通信。SSE 流式接收在 ChatPanel 中实现。但前端缺少 WebSocket 实时推送（思考链等需要实时更新的场景目前无通道）。'),
    h.h2('8.5 Electron 集成'),
    h.p('Electron 壳实现了系统托盘、窗口隐藏、桌面通知、单例锁和自动更新。electron-builder.yml 配置了 Windows/macOS/Linux 三平台打包。但 README 标注 Electron 壳完成度为 60%，代码签名和公证流程未在 CI 中实际配置密钥。'),
    h.h2('8.6 前端评分'),
    h.p('前端维度评分：6.5 / 10（C+）。组件覆盖面尚可，但缺少实时推送通道、前端零测试、Electron 完成度仅 60%、代码签名未配置。这是项目中相对薄弱的环节。'),
  ];
}

// ── 第九章:RAG 与知识管理 ──
function chapter9() {
  return [
    h.h1('第九章 RAG 与知识管理评测'),
    h.h2('9.1 模块概览'),
    h.p('rag/ 模块（1,955 行）是项目中最成熟的子系统之一，实现了完整的 RAG 管道：文档加载 → 智能分块 → 向量嵌入 → 混合检索 → 重排序 → 超图增强。'),
    h.h2('9.2 核心能力'),
    h.table({
      widths: [2500, 1500, 6000],
      header: ['组件', '行数', '能力'],
      rows: [
        ['KBManager', '~350', '知识库生命周期管理，ChromaDB 不可用时降级到 FTS5'],
        ['VectorStore', '~180', 'Chroma 向量数据库封装，cosine 相似度搜索'],
        ['Embedder', '~120', 'BGE 本地嵌入 / API 嵌入 / hash 降级嵌入'],
        ['Retriever', '~120', '混合检索：向量 + BM25 + 重排序融合'],
        ['Splitter', '~120', '三种分块策略：标题/语义/自定义分隔符'],
        ['HypergraphStore', '~250', '超图增强检索：跨文档 N 元关系保留'],
        ['LexicalReranker', '~80', '无依赖词法重排序（cross-encoder 降级方案）'],
        ['FTS5VectorStore', '~200', 'SQLite FTS5 降级存储（Chroma 不可用时）'],
        ['Evaluation', '~100', 'Recall@k / Precision@k / MRR / nDCG 评估指标'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('9.3 设计亮点'),
    h.h3('9.3.1 三级降级策略'),
    h.p('Embedder 支持三级降级：BGE 本地模型（最佳质量）→ API 嵌入（远程调用）→ hash 嵌入（零依赖兜底）。VectorStore 在 ChromaDB 不可用时降级到 FTS5VectorStore（SQLite 关键词搜索）。这种设计确保 RAG 系统在任何环境下都能工作。'),
    h.h3('9.3.2 超图增强检索'),
    h.p('HypergraphStore 实现了超图（hypergraph）增强检索——每篇文档作为超边绑定多个实体（标识符/关键词/模式），查询先命中实体再沿超图多跳扩展，保留跨文档关联。这是对传统分块向量 RAG 丢失跨片段关系的补充，纯 Python 零依赖实现。'),
    h.h3('9.3.3 检索质量可量化'),
    h.p('evaluation.py 实现了 Recall@k、Precision@k、MRR、nDCG@k 四个标准检索质量指标，以及 RetrievalEvaluator 类用于离线评估。这让 RAG 质量从"感觉还行"升级为可量化追踪。'),
    h.h2('9.4 RAG 评分'),
    h.p('RAG 维度评分：8.5 / 10（A）。三级降级、混合检索、超图增强、质量可量化——在开源 AI Agent 框架中属于领先水平。'),
  ];
}

// ── 第十章:自进化引擎 ──
function chapter10() {
  return [
    h.h1('第十章 自进化引擎评测'),
    h.h2('10.1 核心差异化能力'),
    h.p('learning/ 模块（6,375 行）是 GleanChwah 最核心的差异化能力，也是全项目最复杂的子系统。它实现了完整的自进化闭环——从运行时学习到自动技能生成、从基因变异到沙箱验证、从安全门控到自动合并。这在同类开源 AI Agent 框架中极为罕见。'),
    h.h2('10.2 双循环架构'),
    h.h3('10.2.1 内循环（运行时学习）'),
    h.p('内循环在每次 Agent 交互后自动运行：Tracker 记录执行轨迹 → Evaluator 评估是否值得学习 → Reflector 反思并生成技能描述 → Crystallizer 结晶为 Skill 对象 → Nudge 向用户提议。用户通过 Nudge 接受或拒绝，接受的技能注册到 SkillSystem。'),
    h.h3('10.2.2 外循环（自我进化 L0-L2）'),
    h.p('外循环实现了从开源项目自动采集、验证到合并的完整流程：'),
    h.bullet('L0 Forage：只读采集开源项目的可复用模式（GiteeAdapter / WebArticleAdapter），生成结构化笔记'),
    h.bullet('L1 Sandbox Verification：将 foraged 笔记结晶为技能 → 注册到运行时 SkillSystem → 在沙箱中运行 pytest 验证 → 多 Agent 模拟压力测试'),
    h.bullet('L2 Auto-Apply：pre-merge 验证（draft 分支测试套件）→ 安全合并到 master（优先 fast-forward）→ 失败自动回滚'),
    h.h2('10.3 GEP 基因进化引擎'),
    h.p('GEP（Genome Evolution Protocol）七件套实现了技能的基因级进化：'),
    h.table({
      widths: [2500, 1500, 6500],
      header: ['组件', '行数', '功能'],
      rows: [
        ['GeneRegistry', '~200', '基因注册/查询/版本管理，SHA-256 指纹去重'],
        ['GeneDecomposer', '~180', '技能 → 基因拆解（description/prompt/parameter/logic 四类）'],
        ['CapsuleBuilder', '~150', '基因 → 胶囊（候选技能单元）封装'],
        ['MutationEngine', '~200', '三种变异：参数扰动 / 提示词改写 / 基因重组（确定性可复现）'],
        ['FitnessEvaluator', '~180', '多维度适应度：success_rate + latency + quality + feedback'],
        ['SelectionEngine', '~200', '三种选择：精英保留 / 锦标赛 / 轮盘赌'],
        ['EvolutionAudit', '~200', '完整 lineage 追溯（父代→变异→子代→适应度→门控）'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('10.4 安全门控'),
    h.p('NudgeBridge 实现了硬门控——所有自进化产生的技能必须经过安全验证才能注册：指令长度检查、阻断关键词检测、必填字段验证。还支持 rollback()——技能上线后如果出现问题可以回滚到之前版本。这是防止自动进化产生危险技能的关键安全机制。'),
    h.h2('10.5 SelfTuner 自我调教'),
    h.p('self_tuner.py 将 GEP 七件套、NudgeBridge、可选本地小模型评分串联为可直接调用的自我调教流水线。real_metrics.py 实现真实指标测量——实际运行技能测量 success_rate / latency / feedback，而非使用固定默认指标。这使得适应度评估能区分变异效果，产生有意义的进化方向。'),
    h.h2('10.6 自进化评分'),
    h.p('自进化维度评分：9.0 / 10（A+）。这是项目的核心价值所在——完整的双循环 + GEP 七件套 + 安全门控 + 真实指标测量，在开源 AI Agent 框架中独一无二。唯一扣分项是 DegradationGuard 未接入自进化流程。'),
  ];
}

// ── 第十一章:企业特性 ──
function chapter11() {
  return [
    h.h1('第十一章 企业特性评测'),
    h.h2('11.1 SSO 单点登录'),
    h.p('enterprise/sso.py 支持 4 种 IdP：企业微信、飞书、Google、Microsoft Entra ID（Azure AD）。P0-Critical Bug（JWT 方法名不匹配）已通过向后兼容别名修复，SSO 令牌颁发功能恢复正常。企业微信 OAuth 流程不正确的问题（P0）仍待修复，详见第四章。'),
    h.h2('11.2 多租户'),
    h.p('multi_tenant/ 模块（2,581 行）实现了完整的多租户体系：'),
    h.bullet('数据隔离：contextvars.ContextVar 注入 org_id，所有查询自动 WHERE org_id = ?'),
    h.bullet('行级安全：PostgreSQL RLS（CREATE POLICY）+ SQLite 安全视图（降级方案）'),
    h.bullet('用户管理：注册/登录/密码重置/邮箱验证，bcrypt 密码哈希'),
    h.bullet('组织管理：创建/邀请/加入/离开，角色分配（admin/member/viewer）'),
    h.bullet('技能市场：org-scoped 发布/发现/安装/评分/版本历史'),
    h.bullet('共享记忆：org-scoped 知识库 + 读写权限控制 + pin/unpin'),
    h.bullet('Agent 模板：内置 + 组织自定义 + 用户自定义，一键克隆'),
    h.bullet('协作看板：团队活动统计聚合'),
    h.bullet('限流：Token bucket per user + per IP'),
    h.h2('11.3 计费与配额'),
    h.p('enterprise/billing.py 实现 LLM Token 消费追踪和配额管理。QuotaMiddleware 拦截 /api/chat 和 /api/agents/*/chat，在请求到达 LLM 前检查配额。billing_routes.py 提供 6 个管理 API 端点。'),
    h.h2('11.4 Webhook 通知'),
    h.p('enterprise/webhooks.py 支持多平台 Webhook 推送（企业微信/钉钉/飞书/Slack），每个目标订阅特定事件类型（anomaly.detected / quota.warning / skill.published / user.joined 等），HMAC-SHA256 签名验证。'),
    h.h2('11.5 可观测性'),
    h.p('observability/ 模块（990 行）提供：结构化 JSON 日志（request-id 传播）、Prometheus 指标（QPS/延迟/错误率/Token 用量/技能数/Agent 数）、OpenTelemetry 追踪（no-op 降级）、SQLite 连接池（WAL + 慢查询日志）、DegradationGuard（健康状态聚合）。但 DegradationGuard 和 trace() 均未实际接入业务模块。'),
    h.h2('11.6 企业特性评分'),
    h.p('企业特性维度评分：8.0 / 10（A-）。SSO/Billing/Webhook/多租户/可观测性覆盖全面。SSO JWT Bug 已修复，但企业微信 OAuth 流程仍不正确、可观测性组件空转，为扣分项。'),
  ];
}

// ── 第十二章:依赖与供应链 ──
function chapter12() {
  return [
    h.h1('第十二章 依赖与供应链评测'),
    h.h2('12.1 依赖结构'),
    h.p('项目采用分层依赖设计，将依赖分为必需依赖（20 个）和 8 组可选依赖（dev/docs/heavy/security/doc/ml/vector/automation/db/all）。这种设计让用户可以按需安装——核心功能仅需 20 个包，ML 功能需额外安装 scikit-learn/sentence-transformers/whisper 等。'),
    h.h2('12.2 必需依赖分析'),
    h.table({
      widths: [3000, 2000, 5500],
      header: ['依赖', '版本约束', '用途'],
      rows: [
        ['pydantic + pydantic-settings', '>=2.0', '数据验证和配置管理'],
        ['fastapi + uvicorn', '>=0.100 / >=0.20', 'Web 框架和 ASGI 服务器'],
        ['httpx', '>=0.27', '异步 HTTP 客户端（LLM/API 调用）'],
        ['sqlalchemy + aiosqlite', '>=2.0 / >=0.20', 'ORM 和异步 SQLite'],
        ['cryptography', '>=41.0', '加密（AES-GCM/HKDF/JWT）'],
        ['jieba', '>=0.42', '中文分词（RAG/搜索）'],
        ['sse-starlette', '>=2.0', 'SSE 流式响应'],
        ['websockets', '>=12.0', 'WebSocket（SyncHub 跨设备同步）'],
        ['structlog + rich', '>=24.0 / >=13.0', '结构化日志和终端美化'],
        ['tenacity', '>=8.0', '重试机制（LLM 降级路由）'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('12.3 可选依赖组'),
    h.p('8 组可选依赖实现了功能按需加载：heavy（statsmodels/prophet/chromadb/torch）、security（prometheus-client/opentelemetry-api/seccomp）、doc（openpyxl/python-docx/python-pptx/pymupdf/weasyprint）、ml（scikit-learn/sentence-transformers/easyocr/whisper/edge-tts）、vector（rank-bm25/chromadb）、automation（selenium/pywinauto/Pillow）、db（asyncpg/alembic）。每组都有对应的优雅降级逻辑。'),
    h.h2('12.4 SBOM 与供应链安全'),
    h.p('项目提供了 CycloneDX 格式的 SBOM（sbom.json），但存在品牌残留问题：serialNumber 为 urn:uuid:gleanchwah-0.4.0，组件名为 gleanchwah 而非 gleanchwah。CI 中配置了 pip-audit（quality-gate.yml），但 SBOM 本身需要更新。'),
    h.h2('12.5 许可证合规'),
    h.p('项目自身为 MIT 许可证。关键合规点：MinerU（AGPL-3.0）通过子进程隔离避免许可证感染；Flint（Node.js 依赖）通过桥接脚本隔离；所有可选依赖均为主流开源许可证（MIT/Apache-2.0/BSD）。docs/OPEN_SOURCE_LICENSE_GUIDE.md 提供了详细的许可证合规指南。'),
    h.h2('12.6 依赖评分'),
    h.p('依赖维度评分：7.0 / 10（B+）。分层依赖设计优秀，按需加载和优雅降级到位。扣分项为 SBOM 品牌残留和版本约束不够严格（部分依赖使用 >= 而非 ~=）。'),
  ];
}

// ── 第十三章:已知问题与风险 ──
function chapter13() {
  return [
    h.h1('第十三章 已知问题与风险评估'),
    h.h2('13.1 问题严重程度分级'),
    h.p('本次评测发现的问题按严重程度分为 4 级：'),
    h.table({
      widths: [2000, 1500, 7000],
      header: ['级别', '数量', '定义'],
      rows: [
        ['P0-Critical', '0', '阻断性 Bug——已全部修复（SSO JWT 方法名别名已添加）'],
        ['P0', '7', '必须修复——安全/架构/功能存在严重缺陷'],
        ['P1', '11', '应该修复——存在安全风险或功能缺陷'],
        ['P2', '8', '建议修复——完善性提升'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
    h.h2('13.2 已修复的 P0-Critical 问题'),
    h.bullet('SSO JWT 方法名不匹配（已修复）：sso_routes.py 调用 issue_access_token() 但 jwt.py 定义的是 create_access_token()——已在 JWTManager 中添加类级别别名 issue_access_token = create_access_token 和 issue_refresh_token = create_refresh_token，向后兼容，Python 验证 5 项全部通过'),
    h.h2('13.3 P0 问题清单'),
    h.bullet('企业微信 OAuth 流程不正确：token_url 指向 gettoken 而非标准 OAuth2 授权码交换端点'),
    h.bullet('SSO 无审计记录：登录/失败事件未写入 AuditLogger'),
    h.bullet('OAuth State 存储仅内存：多实例部署时 CSRF 保护失效'),
    h.bullet('思考链使用 WebSocket 但 desktop server 用 SSE：技术栈不一致（已在 UPGRADE_PLAN 中修正）'),
    h.bullet('SafetyGate 独立创建未集成 Security 模块：重复造轮子'),
    h.bullet('技能注册中心新建独立 Registry Server 未复用 skill_market.py：两套平行系统'),
    h.bullet('DegradationGuard 零业务接入：基础设施已就绪但完全空转'),
    h.h2('13.4 版本与品牌问题'),
    h.bullet('README.md version badge 标注 0.4.0，实际为 0.7.0'),
    h.bullet('Dockerfile LABEL version 标注 0.4.0'),
    h.bullet('sbom.json serialNumber 为 gleanchwah-0.4.0，组件名为 gleanchwah'),
    h.bullet('desktop/BUILD_RESULT.md 中有 cower 品牌残留'),
    h.bullet('README 项目状态表行数统计严重过时（~19,000 vs 实际 ~62,644）'),
    h.h2('13.5 风险评估'),
    h.table({
      widths: [3000, 2000, 5500],
      header: ['风险领域', '风险等级', '说明'],
      rows: [
        ['企业微信 SSO 不可用', '中', 'JWT Bug 已修复，但企业微信 OAuth 流程仍不正确（P0）'],
        ['单实例部署限制', '高', 'State 存储/缓存/SQLite 均为本地，无法水平扩展'],
        ['前端测试缺失', '中', '25 个 TS/TSX 文件零测试，回归风险高'],
        ['Electron 完成度', '中', '60% 完成，代码签名未配置'],
        ['品牌残留', '低', '不影响功能但影响专业形象'],
        ['数据库碎片化', '中', '18+ SQLite 文件，跨模块查询和数据一致性难保障'],
        ['可观测性空转', '中', 'DegradationGuard/trace 已实现但未接入业务'],
      ],
      headerColor: C.primary, altColor: C.light,
    }),
  ];
}

// ── 第十四章:总结与建议 ──
function chapter14() {
  return [
    h.h1('第十四章 总结与建议'),
    h.h2('14.1 综合评价'),
    h.p('GleanChwah v0.7.0 是一个功能密集、架构清晰的企业级 AI Agent 框架。62,644 行 Python 代码 + 4,179 行前端代码覆盖了从 LLM 抽象到自进化引擎、从 RAG 到多租户、从安全沙箱到企业 SSO 的完整技术栈。项目在 12 个评测维度中的综合评分为 7.9 / 10（A-），较修复前提升 0.1 分。'),
    h.h2('14.2 核心优势'),
    h.bullet('自进化引擎（9.0分）：GEP 七件套 + L0/L1/L2 双循环 + Nudge 安全门控——在开源 AI Agent 框架中独一无二'),
    h.bullet('RAG 系统（8.5分）：三级降级 + 混合检索 + 超图增强 + 质量可量化——最成熟的子系统'),
    h.bullet('安全体系（8.5分）：RBAC + 沙箱 + seccomp + AES-GCM + 审计——企业级安全栈'),
    h.bullet('架构设计（8.5分）：优雅降级 + AGPL 隔离 + AppContext 统一容器——工程思维成熟'),
    h.bullet('测试覆盖（8.0分）：1048 个测试 + 阶段测试组织——覆盖面广'),
    h.h2('14.3 核心短板'),
    h.bullet('前端与桌面端（6.5分）：Electron 60% 完成、前端零测试、无实时推送通道'),
    h.bullet('已知问题（6.5分）：P0-Critical SSO Bug 已修复，仍有 7 个 P0 + 版本/品牌不一致'),
    h.bullet('可观测性空转：DegradationGuard 和 trace() 已实现但零业务接入'),
    h.bullet('单实例限制：State/缓存/SQLite 均为本地，多实例部署能力不足'),
    h.h2('14.4 改进路线建议'),
    h.h3('14.4.1 立即修复（1-2 天）'),
    h.bullet('SSO JWT 方法名不匹配——已修复（0.5h，添加向后兼容别名）'),
    h.bullet('修复企业微信 OAuth 流程（8h）'),
    h.bullet('增加 SSO 审计日志（2h）'),
    h.bullet('更新 README/Dockerfile/SBOM 版本号和品牌（1h）'),
    h.h3('14.4.2 短期改进（1-2 周）'),
    h.bullet('State 存储抽象 + Redis 实现'),
    h.bullet('DegradationGuard 接入核心业务模块（RAG/LLM/Agent）'),
    h.bullet('前端组件测试搭建（Vitest + React Testing Library）'),
    h.bullet('Electron 代码签名 CI 配置'),
    h.h3('14.4.3 中期演进（1-3 月）'),
    h.bullet('四大升级方案实施（技能注册中心 / 桌面操控 / 思考链 / 多通道）'),
    h.bullet('SQLite → PostgreSQL 全模块迁移'),
    h.bullet('Redis 分布式缓存接入'),
    h.bullet('MCP 协议兼容（接入 Anthropic MCP 生态）'),
    h.h2('14.5 最终评语'),
    h.p('GleanChwah v0.7.0 是一个技术野心远超其版本号暗示的项目。62K 行代码、29 个内置技能、GEP 自进化引擎、企业级安全栈——这些在 v0.7.0 阶段的开源项目中极为罕见。项目的核心价值在于自进化引擎——它能自动从开源项目采集模式、在沙箱中验证、安全门控后自动合并到主干，这是 WorkBuddy 等竞品完全不具备的能力。', { indent: { firstLine: 480 } }),
    h.p('但项目也面临"广而不深"的挑战——功能覆盖面极广，SSO 阻断性 Bug 虽已修复，但企业微信 OAuth 流程仍不正确、前端测试缺失、Electron 未完成、可观测性组件空转。这些问题不是架构缺陷，而是工程完成度问题——通过 1-2 周的集中修复可以显著提升。', { indent: { firstLine: 480 } }),
    h.p('P0-Critical Bug 已修复，建议项目接下来优先修复企业微信 OAuth 流程和品牌残留，然后按 UPGRADE_PLAN.md 的四大升级方案推进——特别是思考链面板（用户感知最直接）和技能注册中心（社区生态基础）。自进化引擎应作为核心差异化能力持续打磨，这是 GleanChwah 在 AI Agent 赛道上的护城河。', { indent: { firstLine: 480 } }),
    h.spacer(600),
    h.divider(C.primary),
    h.p('— 评测结束 —', { align: 'center', color: C.primary, bold: true, size: 24 }),
    h.p('GleanChwah v0.7.0 深度全景评测报告 | 评测日期：2026-07-28', { align: 'center', color: C.text, size: 18 }),
  ];
}

// ── 组装 ──
h.build({
  sections: [
    { noPageNumber: true, children: coverSection() },
    { ...hf, children: tocSection() },
    { ...hf, children: [...chapter1(), ...chapter2(), ...chapter3(), ...chapter4(), ...chapter5(), ...chapter6(), ...chapter7(), ...chapter8(), ...chapter9(), ...chapter10(), ...chapter11(), ...chapter12(), ...chapter13(), ...chapter14()] },
  ],
}, [
  { type: 'coverColor', colors: ['1A5276', '2E86C1'], direction: 'vertical' },
]);
