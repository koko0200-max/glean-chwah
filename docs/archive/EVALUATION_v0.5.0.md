# GleanChwah（拾遗）v0.5.0 重新评估报告

> **评估日期**：2026-07-27  
> **评估版本**：v0.5.0（commit `83a5881`，tag `v0.5.0`）  
> **评估环境**：Windows + Python 3.12.13 + Node.js v24.17.0  
> **LLM 后端**：DeepSeek API（deepseek-v4-flash）  
> **评估方式**：代码审查 + 自动化测试 + 真实 API 调用 + HTTP 端点测试

---

## 一、综合评分

| 维度 | v0.4.0 评分 | v0.5.0 评分 | 变化 | 说明 |
|------|------------|------------|------|------|
| 架构设计 | 6.5 | 8.0 | +1.5 | 四层架构清晰，模块边界明确 |
| 代码质量 | 5.0 | 7.5 | +2.5 | except:pass 清零，长函数拆分，命名统一 |
| 测试覆盖 | 4.0 | 7.5 | +3.5 | 12→56 测试文件，~300→901 用例 |
| 安全性 | 4.5 | 7.5 | +3.0 | SQL注入修复，RBAC deny-by-default，RLS |
| 文档完整性 | 5.0 | 8.5 | +3.5 | 20章全景文档 + CHANGELOG + RELEASE_NOTES |
| 可运行性 | 5.5 | 7.5 | +2.0 | Bootstrap 成功，CLI 可用，API 可启动 |
| 功能完整度 | 7.0 | 8.0 | +1.0 | 29 技能 + GEP 自进化 + Forage 学习闭环 |
| 企业就绪度 | 4.0 | 6.5 | +2.5 | SSO + 计费 + 审计 + Docker + 多租户 |
| **综合** | **5.4** | **7.5** | **+2.1** | 从"功能原型"升级为"生产候选" |

---

## 二、真实 API 跑评结果

### 2.1 Agent 直连调用（5/5 通过）

通过 `UnifiedAgent.run_stream()` 直接调用 DeepSeek API，测试 5 个场景：

| 测试用例 | 状态 | 延迟 | 响应摘要 |
|---------|------|------|---------|
| 基础对话 | PASS | 3.54s | 正确自我介绍，提及工具调用能力 |
| 数学计算 | PASS | 0.88s | 正确生成 calculator 工具调用指令 |
| 技能调用-天气 | PASS | 0.97s | 正确生成 weather 工具调用指令 |
| 知识问答 | PASS | 1.68s | 准确解释 RBAC 概念 |
| 代码生成 | PASS | 2.46s | 生成正确的斐波那契 Python 函数 |

- **通过率**：100%（5/5）
- **平均延迟**：1.91s
- **API 调用**：全部返回 HTTP 200，流式输出正常

### 2.2 HTTP API 端点测试

启动 FastAPI 服务器（uvicorn @ 127.0.0.1:8765），测试 REST API：

| 端点 | 方法 | 状态 | 结果 |
|------|------|------|------|
| `/api/health` | GET | PASS | 返回版本、技能数、模块数、运行时间 |
| `/api/skills` | GET | PASS | 返回 29 个技能完整列表 |
| `/api/chat` | POST | PASS | 真实 LLM 调用，返回完整回复 |
| `/api/agents` | GET | PASS | 返回 3 个预置 Agent |
| `/docs` | GET | PASS | Swagger UI 可访问 |

### 2.3 CLI 命令测试

| 命令 | 状态 | 说明 |
|------|------|------|
| `gleanchwah run` | PASS | 交互式会话可用 |
| `gleanchwah config show` | PASS | 正确显示配置 |
| `gleanchwah skills` | PASS | 列出 29 个技能 |
| `gleanchwah agents list` | PASS | 列出 3 个 Agent |
| `gleanchwah evolve --help` | PASS | GEP 进化命令可用 |
| `gleanchwah skills list` | FAIL | **CLI 参数解析 bug**：`skills` 子命令不接受 `list` 参数 |

### 2.4 自动化测试套件

```
901 passed, 5 skipped, 0 failed (59.31s)
```

- **通过率**：100%（901/901）
- **跳过**：5 个（jieba 未安装场景 + 可选集成测试）
- **测试文件**：56 个
- **测试代码**：13,936 行

---

## 三、本机可运行性评估

### 3.1 环境兼容性

| 检查项 | 状态 | 说明 |
|--------|------|------|
| Python 3.12 | PASS | 核心依赖全部已安装 |
| Node.js v24 | PASS | 前端构建工具链可用 |
| DeepSeek API | PASS | 网络可达，API Key 有效 |
| SQLite | PASS | 内存/文件模式均正常 |
| jieba 分词 | PASS | 已安装，FTS5 中文分词可用 |
| FastAPI + Uvicorn | PASS | API 服务器可启动 |
| Electron | N/A | 未测试桌面端打包 |

### 3.2 已发现的问题

| 严重度 | 问题 | 影响 | 修复建议 |
|--------|------|------|---------|
| P1 | `~/.gleanchwah/config.json` 中残留 `test-key` | 覆盖 .env 中的真实 API Key，导致 LLM 调用失败 | 已修复：更新为真实 API Key |
| P2 | `gleanchwah skills list` CLI 参数不兼容 | 用户直觉输入 `skills list` 会报错 | 将 `skills` 子命令改为接受可选 `action` 参数，或添加 `list` 别名 |
| P2 | API `/api/health` 返回 `version: "0.4.0"` | 版本号未更新为 v0.5.0 | 修改 `desktop/server/api.py` 中硬编码的版本号 |
| P3 | API chat 端点 `trace_id` 始终为空 | 无法追踪请求链路 | 在 `agent.run()` 返回的 `AgentResult` 中提取 `trace_id` |
| P3 | 日志输出过多 INFO 级 bootstrap 信息 | 影响用户体验 | 将 bootstrap 日志降为 DEBUG 级别 |
| P3 | `.env` 使用短名（`LLM_PROVIDER`）而非 `GLEANCHWAH_LLM_PROVIDER` | 与文档中描述的前缀不一致 | `.env.example` 已用正确前缀，但 `.env` 文件使用短名（config.py 有兼容逻辑，不影响功能） |

### 3.3 可在本电脑上真实运行

**结论：可以**。本机环境完全满足项目运行要求：

1. **CLI 交互模式**：`PYTHONPATH=. python -m gleanchwah.cli run` 可启动交互式 AI 对话
2. **API 服务器**：`PYTHONPATH=. python -c "import uvicorn; from desktop.server.api import app; uvicorn.run(app, port=8765)"` 可启动 HTTP API
3. **前端 UI**：`desktop/ui/dist` 已有构建产物，API 服务器自动提供静态文件服务
4. **GEP 自进化**：`PYTHONPATH=. python -m gleanchwah.cli evolve calculator -g 3` 可运行技能进化

> **注意**：运行前需确保 `~/.gleanchwah/config.json` 中的 `api_key` 为有效 DeepSeek API Key。

---

## 四、代码规模与架构

### 4.1 代码统计

| 指标 | 数值 |
|------|------|
| Python 文件 | 272 |
| Python 代码行 | 46,711 |
| 测试代码行 | 13,936（占比 29.8%） |
| 顶层模块 | 17 |
| 内置技能 | 29 |
| 专家套件 | 7 |
| API 端点 | 75 |
| CLI 命令 | 9 |
| Git 提交 | 94 |
| 版本标签 | 2（v0.4.0, v0.5.0） |

### 4.2 模块分布

| 模块 | 文件数 | 代码行 | 核心职责 |
|------|--------|--------|---------|
| core | 26 | 6,662 | 运行时核心：Agent、Memory、ModelFactory、Orchestrator |
| learning | 29 | 6,112 | Forage 觅食学习闭环 + GEP 自进化引擎 |
| tests | 58 | 13,936 | 自动化测试套件 |
| skills | 33 | 3,798 | 29 个内置技能实现 |
| engine | 15 | 2,672 | OLAP/SQL/forecasting/anomaly 分析引擎 |
| multi_tenant | 11 | 2,470 | 多租户隔离 + 组织管理 |
| enterprise | 13 | 2,204 | SSO/计费/审计/健康检查 |
| plugin | 7 | 1,288 | 插件管理 + 四层安全 |
| security | 9 | 1,496 | RBAC/JWT/审计/密钥管理 |
| rag | 11 | 1,863 | 超图增强检索 + FTS5 知识库 |
| observability | 5 | 703 | 指标采集 + 结构化日志 |

### 4.3 架构亮点

1. **UnifiedAgent 统一入口**：8 层容错策略（重入守卫 → 记忆检索 → LLM 调用 → 流式输出 → 工具执行 → 学习循环 → 事件发布 → 顶层兜底）
2. **TaskFSM 状态机**：7 状态流转（IDLE → PARSING → DISPATCHING → EXECUTING → AWAITING_INPUT → COMPLETED/FAILED）
3. **Forage 三阶段学习闭环**：L0 只读检索 → L1 草稿生成（blast-radius 分析）→ L2 自动应用（五重护栏）
4. **LLM 回退路由器**：DeepSeek → OpenAI → Ollama → Mock，指数退避 + 断路器
5. **四层插件安全**：命名空间白名单 → 静态安全扫描 → HMAC-SHA256 签名验证 → 隔离 venv

---

## 五、改进建议（优先级排序）

### P0：必须修复

1. **`desktop/server/api.py` 版本号硬编码**：`/api/health` 返回 `0.4.0` 而非 `0.5.0`，需从 `pyproject.toml` 或 `gleanchwah.__version__` 动态读取

### P1：建议修复

2. **CLI `skills list` 兼容性**：用户直觉输入 `gleanchwah skills list` 会报错，应添加 `list` 作为可选参数或别名
3. **chat 端点 trace_id 为空**：`agent.run()` 返回的 `AgentResult` 含 `trace_id`，但 API 响应未包含

### P2：可改进

4. **bootstrap 日志降噪**：29 个技能注册日志降为 DEBUG，避免 CLI 输出被 INFO 日志淹没
5. **`.env` 环境变量前缀统一**：`.env` 使用短名 `LLM_PROVIDER`，`.env.example` 使用 `GLEANCHWAH_LLM_PROVIDER`，虽有兼容逻辑但不一致
6. **前端 UI 构建产物陈旧**：`ui_dist/` 仅有 1 行代码，需要重新构建前端

### P3：长期优化

7. **Electron 桌面端**：未测试 Electron 打包流程，需验证 `npm run build:electron` 是否可用
8. **重依赖安装**：`heavy`（torch/prophet）和 `ml`（whisper/easyocr）可选依赖未安装，相关技能会在调用时优雅降级
9. **PostgreSQL 迁移**：企业级数据库迁移脚本存在但未在本机验证

---

## 六、评估结论

### 6.1 项目成熟度

GleanChwah v0.5.0 已从"AI 辅助生成的功能原型"（v0.4.0，评分 5.4/10）升级为**"生产候选版本"**（评分 7.5/10）。核心改进体现在：

- **代码质量跃升**：通过 P0-P3 四级修复（34 项问题）+ except:pass 清零 + 长函数拆分，代码可维护性显著提升
- **测试覆盖大幅提升**：从 ~300 个测试用例增长到 901 个，覆盖核心业务逻辑
- **安全加固完成**：SQL 注入修复、RBAC deny-by-default、FTS5 白名单净化、插件四层安全
- **真实 API 验证通过**：DeepSeek API 调用 100% 成功，CLI/API Server/Agent 三条路径均可运行

### 6.2 落地可行性

| 场景 | 可行性 | 前提条件 |
|------|--------|---------|
| 个人 AI 助手（本地运行） | 高 | Python 3.12+，DeepSeek API Key |
| 团队协作平台（API 模式） | 中高 | 服务器部署 + PostgreSQL + Nginx |
| 企业 SaaS 部署 | 中 | 完成 SSO 对接 + 计费系统 + 合规审计 |
| 桌面应用（Electron） | 中低 | 需验证 Electron 打包 + 代码签名 |

### 6.3 在本电脑上的运行方式

```bash
# 方式1：CLI 交互模式
cd glean-chwah
PYTHONPATH=. python -m gleanchwah.cli run

# 方式2：API 服务器
PYTHONPATH=. python -c "import uvicorn; from desktop.server.api import app; uvicorn.run(app, host='127.0.0.1', port=8765)"
# 然后访问 http://127.0.0.1:8765/docs

# 方式3：GEP 自进化
PYTHONPATH=. python -m gleanchwah.cli evolve calculator -g 3
```

---

*评估人：灵犀 AI 助手 | 评估日期：2026-07-27 | 版本：v0.5.0*


## 7. 多工具串联测试（补充）

### 7.1 测试范围

使用真实 DeepSeek API（deepseek-v4-flash）测试 10 个多工具串联场景，覆盖计算器并行、数据读取+计算、翻译+计算、JSON处理、文件操作、笔记记录等组合。

### 7.2 测试结果

| 指标 | 结果 |
|------|------|
| 总场景数 | 10 |
| PASS | 7 (70%) |
| PARTIAL | 1 (10%) |
| FAIL | 2 (20%) |
| 平均延迟 | 3.84s |

### 7.3 发现并修复的问题

| 优先级 | 问题 | 修复方案 | 状态 |
|--------|------|---------|------|
| P0 | Skill 数据类无 run() 方法 | skills.py 新增 run_skill() + _execute_funcs 缓存 | 已修复 |
| P0 | 解析器不兼容单行多 tool block | 重写为正则表达式 | 已修复 |
| P1 | translate LLM 模式调用方式错误 | 改用 model_factory.chat() | 已修复 |
| P1 | calculator 参数名不匹配 (expr vs expression) | 兼容两种参数名 | 已修复 |
| P1 | 多轮上下文污染 | 新增 _clean_response_for_history() 清理历史 | 已修复 |
| P2 | LLM 倾向生成单个工具调用 | 优化 system prompt 多工具提示 | 已优化 |

### 7.4 剩余 LLM 行为问题

剩余 2 个 FAIL 场景均为 LLM 行为问题（非框架 bug）：
- 场景2：LLM 读取数据后直接回答，未调用 calculator
- 场景8：LLM 直接在文本中给出计算结果，未生成 tool 块

这些是 LLM 提示工程的固有挑战，需要进一步优化 system prompt 或引入 function calling 原生支持来解决。

### 7.5 工具执行统计

| 工具 | 调用次数 |
|------|---------|
| calculator | 13 |
| data_table | 3 |
| translate | 4 |
| json_yaml_editor | 3 |
| file_operations | 4 |
| notes | 1 |

---

*评估人：灵犀 AI 助手 | 评估日期：2026-07-27 | 版本：v0.5.0 | 更新：多工具串联测试补充*
