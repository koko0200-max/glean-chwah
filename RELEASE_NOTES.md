# 拾遗 v0.5.0 发布说明

> 发布时间：2026-07-24
> 项目原名：GleanChwah

---

## 🎯 项目简介

**拾遗（GleanChwah）** 是一个通用 AI Agent 框架，融合三大设计灵感：

- **Hermes 学习循环**：交互轨迹自动沉淀为可复用技能
- **OpenClaw 工程架构**：插件系统、记忆管理、多 Agent 编排
- **WorkBuddy 桌面体验**：Electron 桌面壳 + React 前端

---

## 📦 下载

### 桌面应用（推荐普通用户）

**Windows 便携版**：`GleanChwah-0.1.0-Portable.zip`（110MB）

- 解压后双击 `GleanChwah.exe` 即可使用
- 无需安装，无需预装 Python/Node.js
- 系统要求：Windows 10/11（x64）

### Python 包（开发者）

```bash
pip install -e .
# 或
pip install gleanchwah-0.1.0-py3-none-any.whl
```

---

## 🚀 快速开始

### CLI 模式

```bash
gleanchwah run          # 启动交互式对话
gleanchwah skills       # 列出 26 个内置技能
gleanchwah agents list  # Agent 管理
gleanchwah config show  # 查看配置
```

### 桌面应用

1. 解压 `GleanChwah-0.1.0-Portable.zip`
2. 双击 `GleanChwah.exe`
3. 在浏览器打开 http://127.0.0.1:8765

### API 模式

```bash
gleanchwah desktop
# FastAPI 服务启动在 http://127.0.0.1:8765
# 41 个 API 端点可用
```

---

## ✨ 核心特性

### 1. 学习循环（自动沉淀技能）

每次对话自动经历 5 阶段：

```text
Tracker（记录轨迹）
  ↓
Evaluator（评估价值）
  ↓
Reflector（反思提炼）
  ↓
Crystallizer（生成技能）
  ↓
Nudge（用户确认）
```

### 2. 多 Agent 编排

- **OrchestratorAgent**：多 Agent 路由 + DAG 并行执行
- **AgentManager**：Agent CRUD + 角色查找
- **Expert Kits**：7 套专家套件（developer/analyst/writer...）

### 3. 分析引擎

- **OLAP**：drill/pivot/slice/rank 四种操作
- **Forecast**：ARIMA 时序预测
- **Anomaly**：z-score + IQR 异常检测
- **SQL Generator**：自然语言转 SQL

### 4. RAG 知识库

- Chroma 向量检索 + FTS5 全文搜索
- 支持 PDF/DOCX/PPTX/XLSX 文档解析

### 5. 26 个内置技能

| 类别 | 技能 |
|------|------|
| 通用 | calculator, weather, translate, web_search |
| 开发 | code_execution, db_query, regex_tool, browser_automation |
| 文档 | doc_processing, pdf_processing, markdown_render |
| 数据 | data_table, log_analyzer, chart_gen |
| 系统 | file_operations, compress_tool, network_diag |
| 通信 | email, calendar |

---

## 📊 测试结果

```bash
pytest gleanchwah/tests/
→ 157 passed, 0 failed, 8 warnings
```

测试覆盖：
- 核心 Agent/Memory/Skills/Orchestrator
- 学习循环 5 阶段
- 分析引擎 OLAP/Forecast/Anomaly
- 并发安全 + 压力测试

---

## 🔧 配置

### 环境变量

```bash
# ~/.gleanchwah/.env 或项目根目录 .env
GLEANCHWAH_LLM_PROVIDER=deepseek
GLEANCHWAH_LLM_API_KEY=sk-***
GLEANCHWAH_LLM_MODEL=deepseek-chat
```

### 配置文件

```json
// ~/.gleanchwah/config.json
{
  "llm": {
    "provider": "deepseek",
    "api_key": "sk-***",
    "model": "deepseek-chat"
  },
  "learning": {
    "enabled": true,
    "min_confidence": 0.6
  }
}
```

---

## 📁 项目结构

```text
gleanchwah/
├── gleanchwah/              # Python 核心（~17,000 行）
│   ├── core/              # Agent, Memory, Skills, Orchestrator
│   ├── learning/          # 学习循环 5 阶段
│   ├── engine/            # OLAP, Forecast, Anomaly
│   ├── rag/               # 知识库
│   └── skills/builtin/    # 26 个内置技能
├── desktop/
│   ├── electron/          # Electron 主进程
│   ├── ui/                # React + Vite + TailwindCSS
│   └── server/api.py      # FastAPI 后端（41 端点）
└── skills/kits/           # 7 个 Expert Kits
```

---

## 🆕 本次更新（v0.5.0）

### 重命名

- 项目名：`GleanChwah` → `拾遗（GleanChwah）`
- CLI 命令：`gleanchwah` → `gleanchwah`
- 包名：`gleanchwah` → `gleanchwah`

### Bug 修复

1. ✅ 修复 `/api/engine/olap` 硬编码数据问题（P0）
2. ✅ 修复 `config.json` 解析失败警告（P1）
3. ✅ 修复返回 JSON 语法错误（P0）

### 功能增强

1. ✅ 补充 8 个 OLAP API 测试用例
2. ✅ 更新 README OLAP 使用示例
3. ✅ 安装 statsmodels 解锁完整预测功能
4. ✅ 中文字体自动配置

### 打包

- ✅ Windows 便携版：110MB
- ✅ Python Wheel：~50KB

---

## 📝 已知限制

1. **NSIS 安装包**：Windows 符号链接权限问题，建议使用便携版
2. **桌面 UI**：需手动 `npm install` 后才能完整构建
3. **Prophet 模型**：可选依赖，未安装

---

## 🛠️ 开发

```bash
# 克隆
git clone https://gitee.com/koko0200/glean-chwah.git
cd gleanchwah

# 安装
pip install -e .

# 测试
pytest gleanchwah/tests/ -v

# 前端开发
cd desktop/ui && npm install && npm run dev

# 桌面打包
cd desktop && npm install && npm run build:electron
```

---

## 📜 License

MIT © 2026 拾遗团队

---

<p align="center">
  <b>🚢 拾遗 — 不只是能跑，是可扩展的通用 AI Agent 框架。</b>
</p>
