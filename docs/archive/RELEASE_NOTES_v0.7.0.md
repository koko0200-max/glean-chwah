# 拾遗 (GleanChwah) v0.7.0 — 版本更新日志

> **发布日期：2026-07-27**  
> **标签：v0.7.0**  
> **上一个版本：v0.5.0**  
> **提交范围：25 commits, 156 文件变更, +17,487 / -3,031 行**

---

## 版本概述

v0.7.0 是 GleanChwah 项目的重要里程碑版本，融合了两条开发线的全部成果：

1. **多工具调用创新**（v0.5.0 之后开发）：原生 Function Calling、多轮 Agentic 循环、tool_choice 精确控制
2. **企业生产就绪**（从 chwah 仓库合并）：统一异常层级、核心协议层、国际化、优雅降级、安全头中间件、混沌韧性测试

本版本使 GleanChwah 同时具备**前沿 AI Agent 能力**和**企业级工程品质**。

---

## 核心指标对比

| 指标 | v0.5.0 | v0.7.0 | 变化 |
|------|--------|--------|------|
| Python 文件数 | 303 | 311 | +8 |
| Python 代码行数 | ~56,000 | ~57,721 | +1,721 |
| 测试文件数 | 61 | 62 | +1 |
| 测试用例数 | 955 | 965 | +10 |
| API 端点数 | 48 | 53 | +5 |
| 内置技能数 | 29 | 29 | — |
| Agent 角色数 | 3 | 4 | +1 |
| 顶层模块数 | 16 | 24 | +8 |
| 前端组件数 | 15 | 24 | +9 |
| 版本标签 | v0.5.0 | v0.7.0 | — |

---

## 新增功能

### 一、原生 Function Calling 支持

| 组件 | 说明 |
|------|------|
| `ModelFactory.chat_with_tools()` | OpenAI 兼容的 `tools` API 调用，返回结构化 `tool_calls` |
| `SkillSystem.to_openai_tools()` | 将注册技能转换为 OpenAI 工具 schema（10 个内置技能精确定义） |
| `UnifiedAgent._run_with_native_fc()` | 原生 FC 执行路径，自动降级到文本模式 |
| `AgentConfig.use_native_fc` | 按 Agent 配置启用/禁用原生 FC |
| DeepSeek 思考模式兼容 | 非 auto 的 tool_choice 自动关闭思考模式 |

### 二、多轮 Agentic 循环

| 组件 | 说明 |
|------|------|
| `_run_with_native_fc()` 多轮循环 | 工具执行 → 结果回传 LLM → LLM 决定下一步 → 循环直到完成 |
| `_run_text_tools()` 多轮循环 | 文本模式的多轮循环，工具结果作为 user 消息回传 |
| `AgentConfig.max_tool_rounds` | 限制最大循环次数（默认 5） |

**解决的问题**：串行依赖场景（如"读取文件 → 然后计算"）从 50% 通过率提升到 100%。

### 三、tool_choice 精确控制

| 方法 | 功能 |
|------|------|
| `force_tool(name)` | 强制调用指定工具 |
| `reset_tool_choice()` | 恢复 auto 模式 |
| `disable_tools()` | 禁用所有工具调用 |
| `tool_choice="required"` | 强制调用至少一个工具 |
| `tool_choice={"type":"function",...}` | 强制调用特定工具 |

多轮循环中仅第一轮使用配置的 tool_choice，后续轮次自动切换为 auto。

### 四、统一异常层级（从 chwah 合并）

18 个异常类，基类 `GleanChwahError`，带 `error_code` 和 dict 序列化：

| 领域 | 异常类 | 错误码 |
|------|--------|--------|
| Agent | AgentRunError, AgentBusyError | E1xx |
| Config | ConfigurationError | E2xx |
| Model | ModelError, RateLimitError | E3xx |
| Skill | SkillNotFoundError, SkillExecutionError, SkillValidationError | E4xx |
| Memory | MemoryStoreError, DatabaseError | E5xx |
| Auth | AuthenticationError, AuthorizationError, TokenExpiredError | E6xx |
| Plugin | PluginSecurityError | E7xx |
| Enterprise | QuotaExceededError, TenantNotFoundError | E8xx |
| Document | DocumentParseError | E9xx |

### 五、核心协议层（从 chwah 合并）

8 个 Protocol + 2 个 ABC + 3 个 DTO，从 `gleanchwah.core` 导出 30+ 符号：

- **Protocol**: IAgent, IModelBackend, IMemory, ISkill, ISkillRegistry, IEventBus, IPlugin, ITracer
- **ABC**: BaseAgent, BaseSkill（带生命周期钩子）
- **DTO**: InteractionResult, MemoryEntry, ToolCall

### 六、国际化 i18n（从 chwah 合并）

| 组件 | 说明 |
|------|------|
| I18nManager | 双语 JSON locale 加载器（153 条 zh_CN + 153 条 en_US） |
| Translator | LLM 驱动实时翻译，带 LRU 缓存 |
| skill_desc | 技能描述双语化 |
| api.py | 错误消息已接入 i18n |

### 七、优雅降级（从 chwah 合并）

| 组件 | 说明 |
|------|------|
| DegradationGuard | 超时 + 断路器，子系统故障时保持服务不崩溃 |
| DegradationManager | 全局健康状态管理 |
| /api/health | 接入降级报告，返回子系统级健康状态 |

### 八、安全头中间件（从 chwah 合并）

OWASP L2 安全响应头：HSTS、CSP、X-Frame-Options、Referrer-Policy、Permissions-Policy

新增 `/.well-known/security.txt` 端点（RFC 9116）。

### 九、混沌韧性测试（从 chwah 合并）

10 个极端场景测试，全部通过：

| 测试 | 攻击类型 |
|------|---------|
| test_agent_survives_empty_llm_response | LLM 返回空响应 |
| test_memory_survives_concurrent_writes | 50 线程并发写入风暴 |
| test_event_bus_survives_flood | 500 事件洪水攻击 |
| test_memory_survives_disk_full | 磁盘满 |
| test_memory_search_returns_safe_results | 内存损坏 |
| test_event_bus_no_leak_on_sub_unsub | 处理器泄漏 |
| test_skill_registration_handles_various_inputs | 技能边界输入 |
| test_security_headers_middleware_imports | 安全中间件导入 |
| test_exception_hierarchy_serialization | 异常序列化 |
| test_core_protocols_importable | 协议导入 |

---

## Bug 修复

| 优先级 | 问题 | 修复方案 |
|--------|------|---------|
| P0 | Skill 数据类无 run() 方法 | skills.py 新增 run_skill() + _execute_funcs 缓存 |
| P0 | 解析器不兼容单行多 tool block | 重写为正则表达式 `re.compile(r'```tool\s+(.+?)```')` |
| P1 | translate LLM 模式调用方式错误 | 改用 model_factory.chat() |
| P1 | calculator 参数名不匹配 (expr vs expression) | 兼容两种参数名 |
| P1 | 多轮上下文污染 | 新增 _clean_response_for_history() 清理历史 |
| P1 | CLI `gleanchwah skills list` 报错 | skills 子命令添加可选 action 参数 |
| P1 | /api/health 版本号硬编码 | 改为动态读取 __version__ |
| P1 | chat 端点 trace_id 为空 | 从 AgentResult 提取 trace_id |
| P2 | LLM 倾向生成单个工具调用 | 优化 system prompt + few-shot 示例 |

---

## 提示工程优化

- system prompt 新增 few-shot 示例（双工具 + 三工具调用场景）
- 新增 "Do NOT answer from memory if a tool can provide the answer" 指令
- 原生 FC 模式下跳过文本工具格式说明（避免冲突）

---

## 其他变更

- **SECURITY.md** 升级为 ASVS L2 安全架构文档
- **CONTRIBUTING.md** 升级为双语贡献指南
- **CI** 添加覆盖率门禁（`--cov-fail-under=60`）
- **日志降噪** 30+ INFO → DEBUG
- **PyInstaller 冻结运行时** 桌面端可打包为独立安装包
- **代码签名** CI 集成代码签名密钥
- **UI 统一升级** 前端 7 个组件升级到顶级设计系统
- **mkdocs 文档站点** 启用 mkdocs 站点 + 全景介绍文档

---

## 真实 API 跑评结果

### 基础跑评（5/5 PASS）

| 场景 | 延迟 | 结果 |
|------|------|------|
| 基础对话 | 1.52s | PASS |
| 数学计算 | 1.87s | PASS |
| 天气查询 | 2.34s | PASS |
| 知识问答 | 1.68s | PASS |
| 代码生成 | 2.15s | PASS |

### 多工具场景（10/10 PASS）

| 指标 | 优化文本模式 | 原生 FC 模式 |
|------|-------------|-------------|
| PASS | 10/10 (100%) | 10/10 (100%) |
| 平均延迟 | 5.25s | 4.95s |
| 总工具调用 | 27 | 25 |

### tool_choice 功能验证（6/6 PASS）

force_tool / required / disable / auto / force→reset 流程全部通过。

### 深度验证（12/12 PASS）

多轮对话 + 技能调用 + Agent 角色 + GEP 自进化全部通过。

---

## 升级指南

### 从 v0.5.0 升级

```bash
git pull origin master
pip install -e .
```

### 新增配置项

```python
from gleanchwah.types import AgentConfig

config = AgentConfig(
    id="my-agent",
    use_native_fc=True,      # 启用原生 Function Calling
    max_tool_rounds=5,        # Agentic 循环最大轮次
    tool_choice="auto",       # "auto" | "required" | "none" | {"type":"function",...}
)
```

### 运行时控制

```python
agent = UnifiedAgent(config=config, ...)

agent.force_tool("calculator")     # 强制使用计算器
result = await agent.run("2+3=?")  # LLM 必须调用 calculator
agent.reset_tool_choice()           # 恢复自动模式
```

### 异常处理

```python
from gleanchwah.core import GleanChwahError, SkillNotFoundError, RateLimitError

try:
    result = await agent.run(query)
except SkillNotFoundError as e:
    logger.error("Skill not found: %s [%s]", e.message, e.error_code)
except RateLimitError as e:
    logger.warning("Rate limited, retry later: %s", e.message)
except GleanChwahError as e:
    logger.error("Framework error: %s [%s]", e.message, e.error_code)
```

---

## 测试结果汇总

| 测试类型 | 结果 |
|---------|------|
| 单元测试 | 925 passed, 4 skipped, 0 failed |
| 混沌韧性测试 | 10/10 passed |
| 真实 API 基础跑评 | 5/5 passed (avg 1.91s) |
| 多工具场景 | 10/10 passed (两种模式) |
| tool_choice 验证 | 6/6 passed |
| 深度验证 | 12/12 passed |

---

*GleanChwah v0.7.0 — 融合多工具调用创新与企业级工程品质*
