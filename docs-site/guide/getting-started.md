# 快速开始

> 5 分钟跑通你的第一个拾遗 Agent。

## 安装

### 方式 1：pip 安装（推荐）

```bash
pip install glean-chwah
```

验证安装：

```bash
gleanchwah --version
```

### 方式 2：从源码安装（开发者）

```bash
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah
pip install -e .
```

### 方式 3：Docker

```bash
docker pull koko0200/glean-chwah:latest
docker run -p 8765:8765 koko0200/glean-chwah:latest
```

## 配置

复制环境变量模板：

```bash
cp .env.example .env  # 模板中已使用 GLEANCHWAH_* 前缀
```

填写你的 LLM API Key（以 DeepSeek 为例）：

```bash
# .env
GLEANCHWAH_LLM_PROVIDER=deepseek
GLEANCHWAH_LLM_API_KEY=sk-xxxxxx
GLEANCHWAH_LLM_MODEL=deepseek-v4-flash
GLEANCHWAH_LLM_BASE_URL=https://api.deepseek.com
```

## 第一个 Agent

### 交互式命令行

```bash
gleanchwah run
```

进入交互式 REPL。输入问题，Agent 自动调用工具返回答案。

### 编程方式

```python
from gleanchwah import bootstrap, UnifiedAgent

# 初始化所有子系统
ctx = bootstrap()

# 获取 Agent
agent = ctx.agent_manager.get("default")

# 单轮对话
response = await agent.run("用 Python 写一个快速排序")
print(response.text)
```

### HTTP API

启动 API 服务器：

```bash
python -m desktop.server.api
```

调用 `/api/chat` 端点：

```bash
curl -X POST http://127.0.0.1:8765/api/chat \
  -H "Content-Type: application/json" \
  -d '{"query": "解释这段代码", "agent_id": "default"}'
```

## 启动桌面应用

```bash
cd desktop
npm install
npm run dev
```

会自动打开 Electron 窗口，连接到本地 API。

## 下一步

- 📖 阅读[核心概念](/guide/core-concepts)理解架构
- 🎯 浏览 [Examples Cookbook](https://gitee.com/koko0200/glean-chwah/tree/master/examples) 看 20 个可运行示例
- 🤝 加入[社区](/community/community)与贡献者交流
- 🛠️ 开发[自定义插件](/guide/plugin-development)

## 遇到问题？

- 🔍 搜索 [已有 Issue](https://gitee.com/koko0200/glean-chwah/issues)
- 📖 查看[提问指南](/community/asking)
- 💬 加入微信群或 QQ 群
- 🐛 [提交新 Issue](https://gitee.com/koko0200/glean-chwah/issues/new)