# REST API 概览

> 拾遗提供 100+ 个 REST 端点，覆盖所有核心功能

## 基础信息

- **Base URL**：`http://127.0.0.1:8765`
- **认证**：JWT（可选，启用时需 `Authorization: Bearer <token>`）
- **数据格式**：JSON（UTF-8）
- **超时**：默认 60s

## 启动 API 服务器

```bash
python -m desktop.server.api
# 或 Docker
docker compose up -d
# 或桌面端自动启动
cd desktop && npm run dev
```

## 端点分类

### 🏥 系统

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `GET` | `/api/health` | 健康检查（返回状态、版本、运行时间） |
| `GET` | `/api/ready` | 就绪探针 |
| `GET` | `/api/health/full` | 详细健康信息 |

### 💬 对话

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `POST` | `/api/chat` | 单轮对话 |
| `POST` | `/api/chat/stream` | 流式对话（SSE）|
| `POST` | `/api/orchestrate` | 多 Agent 编排 |
| `GET` | `/api/orchestrate/route` | 查询路由 |

### 🧠 记忆

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `GET` | `/api/memory/search` | 语义检索 |
| `GET` | `/api/memory/stats` | 统计 |

### 🤖 Agent

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `GET` | `/api/agents` | 列出所有 Agent |
| `POST` | `/api/agents` | 创建 Agent |
| `DELETE` | `/api/agents/{id}` | 删除 Agent |
| `POST` | `/api/agents/{id}/switch` | 切换当前 Agent |
| `GET` | `/api/agents/activity` | 活动时间线 |

### 🧩 技能

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `GET` | `/api/skills` | 列出所有技能 |
| `GET` | `/api/skills/{name}` | 技能详情 |
| `POST` | `/api/skills` | 注册新技能 |

### 🧬 学习循环

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `GET` | `/api/learning/traces` | 轨迹记录 |
| `GET` | `/api/learning/pending` | 待确认技能 |
| `POST` | `/api/learning/approve/{id}` | 批准新技能 |
| `POST` | `/api/learning/reject/{id}` | 拒绝技能 |

### 📚 知识库 (RAG)

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `GET` | `/api/rag/kbs` | 列出知识库 |
| `POST` | `/api/rag/kbs` | 创建知识库 |
| `POST` | `/api/rag/kbs/{name}/ingest` | 上传文档 |
| `POST` | `/api/rag/kbs/{name}/search` | 语义搜索 |

### 📊 分析引擎

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `POST` | `/api/engine/olap` | OLAP 多维分析 |
| `POST` | `/api/engine/sql` | SQL 生成 |
| `POST` | `/api/engine/forecast` | 时序预测 |
| `POST` | `/api/engine/anomaly` | 异常检测 |
| `GET` | `/api/engine/quality` | 数据质量评分 |

### 🔌 插件

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `GET` | `/api/plugins` | 列出已安装插件 |
| `POST` | `/api/plugins/install` | 从 PyPI 安装 |
| `POST` | `/api/plugins/{name}/activate` | 激活 |
| `POST` | `/api/plugins/{name}/deactivate` | 停用 |
| `DELETE` | `/api/plugins/{name}` | 卸载 |

### ⚙️ 配置

| 方法 | 路径 | 说明 |
|:---:|:---|------|
| `GET` | `/api/config` | 读取当前配置 |
| `PUT` | `/api/config` | 更新配置（部分更新）|

## 示例调用

### 健康检查

```bash
curl http://127.0.0.1:8765/api/health
```

```json
{
  "status": "ok",
  "uptime_seconds": 12.3,
  "version": "0.9.2"
}
```

### 单轮对话

```bash
curl -X POST http://127.0.0.1:8765/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "query": "解释什么是装饰器",
    "agent_id": "default",
    "model": "deepseek-v4-flash"
  }'
```

```json
{
  "reply": "装饰器是 Python 的高级特性...",
  "trace_id": "abc123",
  "skills_used": ["calculator"]
}
```

### OLAP 分析

```bash
curl -X POST http://127.0.0.1:8765/api/engine/olap \
  -H "Content-Type: application/json" \
  -d '{
    "operation": "drill",
    "measure": "shortage_rate",
    "rows": ["base", "month"],
    "agg": "avg"
  }'
```

### 流式对话

```bash
curl -N -X POST http://127.0.0.1:8765/api/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"query": "写一首诗", "agent_id": "default"}'
```

返回 Server-Sent Events：

```
data: {"content": "床"}
data: {"content": "前"}
data: {"content": "明"}
data: {"content": "月"}
data: [DONE]
```

## 错误处理

所有端点使用统一错误格式：

```json
{
  "detail": "Error description",
  "status_code": 400
}
```

常见状态码：
- `400`：参数错误
- `401`：未认证（启用 JWT 时）
- `403`：权限不足
- `404`：资源不存在
- `500`：服务器内部错误

## 客户端 SDK

### Python

```python
import httpx

class GleanChwahClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8765"):
        self.base = base_url
        self.session = httpx.Client(base_url=base_url, timeout=60)

    def chat(self, query: str, agent_id: str = "default") -> str:
        r = self.session.post("/api/chat", json={
            "query": query,
            "agent_id": agent_id,
        })
        r.raise_for_status()
        return r.json()["reply"]

client = GleanChwahClient()
print(client.chat("你好"))
```

### JavaScript / TypeScript

```typescript
async function chat(query: string, agentId = 'default'): Promise<string> {
  const r = await fetch('http://127.0.0.1:8765/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, agent_id: agentId }),
  });
  const data = await r.json();
  return data.reply;
}
```

## 下一步

- 📚 [Python SDK](/api/python-sdk)
- 🤖 [UnifiedAgent](/api/unified-agent)
- 📊 [OLAP API](/api/olap)