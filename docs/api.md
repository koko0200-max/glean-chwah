# GleanChwah API 参考

> 版本：v0.9.2 · Base URL：`http://127.0.0.1:8765` · 自动生成的 OpenAPI 模式见 [`openapi.json`](openapi.json)（亦可访问运行时 `/openapi.json`）。

所有请求/响应均为 `application/json`（除明确说明外）。错误响应形如：

```json
{ "error": "message", "detail": "..." }
```

## 健康检查

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 返回 `{"status":"ok","version":"0.9.2",...}` |

## 认证（Auth）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/login` | 登录，返回 token |
| POST | `/api/auth/logout` | 登出 |
| POST | `/api/auth/refresh` | 刷新 token |

## 对话（Chat）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/chat` | 发起一轮对话（同步） |
| POST | `/api/chat/stream` | 流式对话（SSE） |

## 技能与套件（Skills / Kits）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/skills` | 列出内置技能 |
| GET | `/api/kits` | 列出专家套件 |
| POST | `/api/kits/{kit_name}/apply` | 应用某个专家套件 |

## 智能体（Agents）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET, POST | `/api/agents` | 列出 / 创建 Agent |
| DELETE | `/api/agents/{agent_id}` | 删除 Agent |
| POST | `/api/agents/{agent_id}/switch` | 切换当前 Agent |
| GET | `/api/agents/activity` | Agent 活动流 |

## 知识库与文档（RAG / Documents）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET, POST | `/api/rag/kbs` | 列出 / 创建知识库 |
| DELETE | `/api/rag/kbs/{name}` | 删除知识库 |
| POST | `/api/rag/add` | 向知识库添加文档 |
| POST | `/api/rag/search` | 混合检索（向量 + BM25 + 重排序） |
| POST | `/api/document/extract` | 抽取文档内容 |
| POST | `/api/document/parse` | 解析文档（PDF/DOCX/PPTX/...） |
| GET | `/api/memory/search` | 记忆检索 |
| GET | `/api/memory/stats` | 记忆统计 |

## 引擎（Engine）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/engine/olap` | OLAP 多维分析（drill/slice/dice/pivot/rank） |
| POST | `/api/engine/forecast` | 时间序列预测 |
| POST | `/api/engine/anomaly` | 异常检测（zscore / rule） |
| POST | `/api/engine/sql` | 自然语言 → SQL（EXPLAIN 预检） |
| GET | `/api/engine/quality` | 数据质量报告 |

## 学习循环（Learning）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/learning/traces` | 执行轨迹（产物面板数据源） |
| GET | `/api/learning/pending` | 待确认技能 |
| GET, POST | `/api/learning/accept/{skill_name}` | 接受候选技能 |
| POST | `/api/learning/reject/{skill_name}` | 拒绝候选技能 |

## 插件（Plugins）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/plugins` | 列出已安装插件 |
| GET | `/api/plugins/available` | 检索可安装插件 |
| POST | `/api/plugins/install` | 安装插件（如 `pip:name`） |
| POST | `/api/plugins/{plugin_name}/load` | 加载插件 |
| POST | `/api/plugins/{plugin_name}/activate` | 激活插件 |
| POST | `/api/plugins/{plugin_name}/deactivate` | 停用插件 |
| DELETE | `/api/plugins/{plugin_name}` | 卸载插件 |

## 编排（Orchestrator）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/orchestrate` | 执行多 Agent 编排 |
| GET | `/api/orchestrate/route` | 路由建议 |

## 市场（Market）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET, POST | `/api/market/skills` | 浏览 / 搜索市场技能 |
| POST | `/api/market/skills/{skill_name}/install` | 安装市场技能 |
| POST | `/api/market/skills/{skill_name}/rate` | 评分 |

## 配置与管理（Config / Admin）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET, PUT | `/api/config` | 读取 / 更新配置 |
| GET | `/api/admin/audit` | 审计日志 |

## 依赖安装（Install）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/install-deps` | 触发依赖安装 |
| GET | `/api/install-deps/status` | 查询安装状态 |

## 通用页面

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 桌面桥接索引页 |
| GET | `/{full_path}` | SPA 资源回退 |
