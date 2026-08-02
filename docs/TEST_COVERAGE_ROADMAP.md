# GleanChwah Phase 2-4 测试覆盖路线图

## 目标：14 个模块，300+ 测试用例，冲击 100% 覆盖率

---

## Phase 2（P0 优先级）— 4 个核心模块 ✅

### 1. `test_orchestrator.py` — OrchestratorAgent
- **源文件**: `gleanchwah/core/orchestrator.py` (~500 行)
- **测试用例**: ~50
- **覆盖范围**:
  - ✅ 初始化与能力加载（默认/agent 列表/自定义覆盖）
  - ✅ 能力管理（register/remove/overwrite）
  - ✅ 路由：关键词匹配、大小写、技能名、语义路由、退化到纯关键词
  - ✅ route_async：embedding 缓存、无缓存退化
  - ✅ 任务分解：短查询跳过 LLM、LLM 分解成功、LLM 失败回退
  - ✅ _parse_task_json：合法 JSON、markdown 代码块、无效 JSON、非列表 JSON
  - ✅ _build_decomposition_prompt：含可用 agent 列表
  - ✅ _build_task_graph：单节点、多节点含依赖
  - ✅ 任务图执行：单任务、并行、死锁检测
  - ✅ _run_agent_task：成功、agent 不存在、异常
  - ✅ 结果组装：单任务、多任务、全部失败、空列表、部分失败
  - ✅ Handoff API：成功、自定义原因、带上下文
  - ✅ FSM 生命周期：Blackboard、bridge.complete、bridge.fail
  - ✅ _cosine_similarity：各种边界情况
  - ✅ 语义路由辅助：无 embeddings、无 model_factory、已缓存
  - ✅ 边界条件：空查询、特殊字符、None context

### 2. `test_bootstrap.py` — AppContext & bootstrap()
- **源文件**: `gleanchwah/core/bootstrap.py` (~110 行)
- **测试用例**: ~11
- **覆盖范围**:
  - ✅ AppContext 创建与所有字段
  - ✅ __post_init__ 设置 nudge
  - ✅ bootstrap() 完整初始化流程
  - ✅ 自定义 data_dir
  - ✅ 默认 data_dir (~/.gleanchwah/)
  - ✅ 种子数据插入（空库）/ 跳过（已有数据）
  - ✅ builtin skills 加载 / 跳过（目录不存在）
  - ✅ ModelFactory 使用正确 api_key 和 provider
  - ✅ 空 config / 默认值
  - ✅ 默认 permission_mode

### 3. `test_billing.py` — BillingManager
- **源文件**: `gleanchwah/enterprise/billing.py` (~210 行)
- **测试用例**: ~38
- **覆盖范围**:
  - ✅ 初始化：创建 DB、建表、建索引、默认路径
  - ✅ 自定义默认配额
  - ✅ close 连接关闭
  - ✅ conn 属性缓存
  - ✅ record：存储所有字段、返回 row ID、零值、大数值
  - ✅ set_quota：创建/覆盖
  - ✅ get_quota：默认配额、used/limit/remaining/percent/reset_at
  - ✅ check_quota：充足/不足/默认/零限额
  - ✅ monthly_summary：列表、字段、空数据、年末
  - ✅ top_users：列表、排序、limit、空 org
  - ✅ org_summary：所有字段、空 org、total_tokens 计算
  - ✅ 边界条件：负 org_id、零值、大量记录、WAL 模式、零配额 percent

### 4. `test_sso.py` — SSOManager
- **源文件**: `gleanchwah/enterprise/sso.py` (~240 行)
- **测试用例**: ~40
- **覆盖范围**:
  - ✅ State 管理：生成、消费、过期、重复消费、唯一性
  - ✅ Provider 工厂：wecom/feishu/google/microsoft
  - ✅ SSOManager 初始化：默认/自定义 org_id
  - ✅ register：合法/未知 provider、覆盖、全量注册
  - ✅ authorize_url：参数、scope、wecom 特殊后缀、自定义 state
  - ✅ callback（mock 模式）：4 种 provider、自动创建用户
  - ✅ callback 错误：无效 state、空 state、provider 不匹配、未注册
  - ✅ _exchange_code：正常、空 code
  - ✅ _fetch_userinfo：正常、wecom
  - ✅ Mock 辅助函数
  - ✅ OAuthConfig 默认值与自定义值
  - ✅ 边界条件：auto-provision 异常不中断、重复注册覆盖

---

## Phase 3（P1 优先级）— 6 个模块 ✅

### 5. `test_audit_export.py` — AuditExporter
- **源文件**: `gleanchwah/enterprise/audit_export.py` (~170 行)
- **测试用例**: ~25
- **覆盖范围**:
  - ✅ 初始化、自定义路径、~ 展开
  - ✅ _connect 返回连接
  - ✅ _build_where：无过滤、各字段过滤、组合过滤、全量过滤
  - ✅ to_csv：字符串、表头、过滤、bytes、空库
  - ✅ to_markdown：字符串、章节、统计、过滤、空库
  - ✅ to_pdf：HTML 降级、markdown 降级
  - ✅ 边界条件：None 值、% 特殊字符、method 大写转换

### 6. `test_billing_routes.py` — FastAPI Billing Routes
- **源文件**: `gleanchwah/enterprise/billing_routes.py` (~120 行)
- **测试用例**: ~15
- **覆盖范围**:
  - ✅ 初始化：设置全局变量、503 错误
  - ✅ /health：healthy/not_configured
  - ✅ GET /quota：返回 QuotaResponse、默认 org_id
  - ✅ POST /quota：成功设置、参数传递
  - ✅ GET /usage/monthly：列表、默认日期
  - ✅ GET /usage/top-users：列表、limit 参数
  - ✅ GET /summary：OrgSummaryResponse
  - ✅ 模型验证：QuotaSetRequest 字段约束、reset_day 范围

### 7. `test_quota_middleware.py` — QuotaMiddleware
- **源文件**: `gleanchwah/enterprise/quota_middleware.py` (~100 行)
- **测试用例**: ~19
- **覆盖范围**:
  - ✅ 初始化：启用/禁用/自定义 min_tokens
  - ✅ _is_llm_call：POST chat、agents/chat、GET、PUT、非 chat 路径
  - ✅ _get_org_id：从 state、默认值
  - ✅ dispatch：非 LLM 放行、禁用模式、额度充足/不足、429/Retry-After
  - ✅ fail open：检查异常时放行
  - ✅ 常量验证

### 8. `test_sso_routes.py` — FastAPI SSO Routes
- **源文件**: `gleanchwah/enterprise/sso_routes.py` (~140 行)
- **测试用例**: ~18
- **覆盖范围**:
  - ✅ 初始化：全局变量、去除末尾斜杠、503 错误
  - ✅ GET /providers：列表、未配置
  - ✅ GET /authorize/{provider}：302 重定向、未注册 404
  - ✅ GET /callback/{provider}：含 token 重定向、未注册、SSO 错误
  - ✅ POST /register：成功、无效 provider
  - ✅ DELETE /providers/{provider}：存在/不存在
  - ✅ 模型验证

### 9. `test_translator.py` — Translator
- **源文件**: `gleanchwah/i18n/translator.py` (~160 行)
- **测试用例**: ~25
- **覆盖范围**:
  - ✅ 初始化：有/无 model_factory
  - ✅ translate：成功、空文本、空白、无 model_factory、自定义 source
  - ✅ 缓存：命中、不同 target、缓存驱逐
  - ✅ 错误处理：LLM 失败、引号去除、日文引号
  - ✅ translate_batch：成功、空列表、无 model_factory、错误、部分解析
  - ✅ translate_for_report：en_US 无操作、无 model_factory、嵌套 dict、URL 跳过
  - ✅ get_translator 工厂函数

### 10. `test_skill_desc.py` — Skill Description
- **源文件**: `gleanchwah/i18n/skill_desc.py` (~65 行)
- **测试用例**: ~15
- **覆盖范围**:
  - ✅ 映射表：键值验证、skill. 前缀、唯一性
  - ✅ 分类映射表：键值验证、skill.category. 前缀
  - ✅ get_skill_desc：已知/未知、fallback、翻译缺失
  - ✅ get_skill_category：已知/未知、翻译缺失
  - ✅ 边界条件：空键、全部已知技能

---

## Phase 4（P2 优先级）— 4 个模块 ✅

### 11. `test_agent_supplement.py` — UnifiedAgent 补充
- **源文件**: `gleanchwah/core/agent.py` (~600 行)
- **测试用例**: ~30
- **覆盖范围**:
  - ✅ _search_memories：成功、失败、自定义 top_k
  - ✅ _build_messages：基本、含历史、截断
  - ✅ _make_execution_trace：成功、错误、工具调用、工具调用错误
  - ✅ 工具选择控制：force_tool、reset_tool_choice、disable_tools
  - ✅ 对话历史：reset_history、history 属性副本
  - ✅ _clean_response_for_history：移除 tool 块、工具结果、工具错误
  - ✅ _build_system_prompt：基本、含 context、含记忆、含技能、native_fc
  - ✅ _parse_tool_calls：单/多/单行/无效 JSON/空块
  - ✅ _prepare/_finalize：运行时检查、运行标志、AgentResult
  - ✅ 边界条件：model_label、无 event_bus、记忆为空

### 12. `test_memory_promotion_supplement.py` — MemoryPromotionTask
- **源文件**: `gleanchwah/core/memory_promotion.py` (~180 行)
- **测试用例**: ~28
- **覆盖范围**:
  - ✅ PromotionConfig：默认值、自定义值
  - ✅ memory_lock：有锁/无锁
  - ✅ track_access：增量、新条目、不存在、异常
  - ✅ _should_promote：阈值之上/之下、无日期、过期、无效日期
  - ✅ _run_once：无条目、有符合条目、max 限制、DB 错误
  - ✅ 生命周期：start 重复、禁用、stop 未运行、is_running、活跃任务取消
  - ✅ 工厂函数：default/test

### 13. `test_setup.py` — setup_enterprise()
- **源文件**: `gleanchwah/enterprise/setup.py` (~95 行)
- **测试用例**: ~12
- **覆盖范围**:
  - ✅ 返回组件字典
  - ✅ 自动创建默认 manager
  - ✅ 注册 SSO/Billing 路由
  - ✅ 中间件：启用/禁用、环境变量控制
  - ✅ 从环境变量自动注册 provider
  - ✅ 自定义 UI base URL
  - ✅ 边界：全部 None、全部禁用

### 14. `test_im_gateway_init.py` — im_gateway/__init__.py
- **源文件**: `gleanchwah/im_gateway/__init__.py` (~30 行)
- **测试用例**: ~8
- **覆盖范围**:
  - ✅ 包导入
  - ✅ __all__ 导出验证
  - ✅ 所有类可导入
  - ✅ GatewayError 是 Exception 子类
  - ✅ IncomingMessage 是 dataclass
  - ✅ base 模块符号验证
  - ✅ 文档字符串

---

## 汇总统计

| 阶段 | 模块数 | 测试文件数 | 测试用例数 |
|------|--------|------------|-----------|
| Phase 2 (P0) | 4 | 4 | ~139 |
| Phase 3 (P1) | 6 | 6 | ~117 |
| Phase 4 (P2) | 4 | 4 | ~78 |
| **总计** | **14** | **14** | **~334** |

### 测试文件清单

```
generated_tests_phase2/
├── COVERAGE_ROADMAP.md
├── test_orchestrator.py              # Phase 2
├── test_bootstrap.py                 # Phase 2
├── test_billing.py                   # Phase 2
├── test_sso.py                       # Phase 2
├── test_audit_export.py              # Phase 3
├── test_billing_routes.py            # Phase 3
├── test_quota_middleware.py          # Phase 3
├── test_sso_routes.py                # Phase 3
├── test_translator.py                # Phase 3
├── test_skill_desc.py                # Phase 3
├── test_agent_supplement.py          # Phase 4
├── test_memory_promotion_supplement.py # Phase 4
├── test_setup.py                     # Phase 4
└── test_im_gateway_init.py           # Phase 4
```

### 测试策略
- **正常路径**：每个公开函数/方法的正常执行路径
- **边界条件**：空输入、None 值、极限值、缓存命中/未命中
- **错误路径**：异常处理、降级回退、mock 隔离
- **测试风格**：中文 docstring、pytest.mark.asyncio、MagicMock、tmp_path
