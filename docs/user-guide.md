# GleanChwah 用户手册

> 版本：v0.5.0 · 拾遗（GleanChwah）通用 AI Agent 框架
> 适用对象：终端用户 / 开发者 / 运维 · 阅读时间约 15 分钟

本手册帮助你从零开始**安装、启动并使用** GleanChwah 的核心能力：桌面客户端、技能与智能体、知识库、学习循环、插件市场与分析引擎。如需接口级细节，请见 [API 参考](api.md)；如需架构与数据流，请见 [架构文档](architecture.md)。

---

## 1. 它是什么

GleanChwah（拾遗）是一个**通用 AI Agent 框架**，把三件事揉进同一个产品：

- **学习循环**：自动从 Gitee / 网页 / 浏览器觅食知识 → 在沙箱里自验 → 结晶成可复用技能 → 经人工确认后安全合并（带不可变溯源）。
- **分析引擎**：OLAP 多维分析、时间序列预测、异常检测、自然语言转 SQL、数据质量评估，开箱即用。
- **桌面体验**：Electron + React 打造的客户端，集成对话、智能体、知识库、技能商店、插件与产物面板。

设计目标：**桌面自包含**（生产环境无需用户单独装 Python）、**主题无关 UI**（亮/暗/跟随系统）、**安全边界**（沙箱执行、密钥保险库、插件隔离、越权提示拦截）。

---

## 2. 系统要求

| 项目 | 要求 |
| --- | --- |
| 后端运行时 | Python **≥ 3.12**（官方支持 3.12 / 3.13） |
| 桌面前端 | Node.js **≥ 18**，npm **≥ 9** |
| 操作系统 | Windows 10+ / macOS 12+ / Linux（glibc 2.35+） |
| 内存 | 建议 ≥ 8 GB（分析引擎 + 向量检索） |
| 磁盘 | 建议 ≥ 2 GB 可用空间 |
| 网络 | 首次安装需访问 PyPI / npm；学习循环出网可选 |

> 生产安装（`pip install` + 冻结运行时）不需要用户本机具备 Python 环境——安装包内已冻结解释器与依赖。

---

## 3. 安装

### 3.1 后端（Python 内核）

```bash
# 克隆仓库
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah

# 建议：创建虚拟环境
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 可编辑安装（含可选依赖）
pip install -e .            # 核心
pip install -e .[dev]       # + 测试
pip install -e .[heavy]     # + 预测/向量（statsmodels / prophet / chromadb / torch）
pip install -e .[docs]      # + 文档站点（mkdocs-material）
```

安装完成后，命令行会出现 `gleanchwah` 入口（见 §10）。

### 3.2 桌面前端

```bash
cd desktop/ui
npm install
```

依赖安装后，开发模式用 `npm start` 启动（见 §4.2）；发布安装用 electron-builder 打包（见 §4.4）。

### 3.3 Docker（全栈容器）

```bash
docker build -t gleanchwah:0.5.0 .
docker run -p 8765:8765 gleanchwah:0.5.0
```

容器启动后，API 监听 `8765`，健康检查暴露 `/api/health`。

---

## 4. 启动与运行

GleanChwah 提供**两种使用形态**：

### 4.1 仅后端 API

```bash
gleanchwah run
# 或等价地
python -m desktop.server.api
```

API 默认地址：`http://127.0.0.1:8765`。浏览器打开该地址可见桌面桥接索引页。

### 4.2 桌面客户端（开发模式）

```bash
cd desktop/ui
npm start          # 启动 Electron + Vite 开发服务器
```

Electron 主进程会自动拉起后端（`dev` 模式走 `python -m desktop.server.api`；`prod` 模式走冻结的 `gleanchwah-server(.exe)`）。前端开发服务器默认 `:5173`。

### 4.3 桌面客户端（生产模式，自包含）

生产环境使用 PyInstaller 冻结的运行时：

- 由 `electron-builder` 打包成安装包（`.exe` / `.dmg` / `.AppImage`）。
- 安装后无需独立 Python；双击应用即启动。
- macOS / Windows 可选代码签名（配置见仓库 `SIGNING_SETUP.md`）。

### 4.4 构建发布包

```bash
# 1) 先冻结 Python 运行时（生成 desktop/electron/resources/gleanchwah-server(.exe)）
python tools/build_frozen.py         # 详见 SIGNING.md / FROZEN_RUNTIME.md

# 2) 再构建前端
cd desktop/ui && npm run build

# 3) 打包桌面壳
cd ../.. && npx electron-builder     # 依据 electron-builder.yml
```

---

## 5. 桌面界面导览

客户端采用左侧导航 + 主工作区的布局，核心面板如下（均为主题无关组件，深色不破版）：

| 面板 | 作用 |
| --- | --- |
| **Dashboard（监控）** | 供应链 / 业务 KPI 总览、进度条、风险卡片 |
| **Chat（对话）** | 与智能体多轮对话，支持流式（SSE）输出 |
| **AgentActivity（活动）** | 实时智能体活动流（虚拟列表，长流不卡顿） |
| **Knowledge（知识库）** | 创建 / 管理知识库，上传文档，混合检索 |
| **Document（文档查看）** | 解析并预览 PDF / DOCX / PPTX / 表格内容 |
| **Skills Store（技能商店）** | 浏览内置技能、检索市场、安装 / 加载 / 激活 / 卸载 |
| **Settings（设置）** | 配置、统计、版本信息 |
| **Artifacts（产物）** | 学习循环产物、执行轨迹、候选技能确认（窄屏为抽屉） |
| **Orchestrator（编排）** | 多智能体 DAG 编排可视化 |

> **主题切换**：客户端支持 **亮色 / 暗色 / 跟随系统** 三态，位于设置或标题栏。切换即时生效，无闪烁。

---

## 6. 技能与智能体

### 6.1 内置技能

GleanChwah 内置 **29 个技能模块 + 7 个 Expert Kit**（专家套件）。在 **Skills Store** 中浏览，使用搜索 / 分类快速定位。

### 6.2 专家套件（Kits）

套件是一组预设技能的集合。应用套件即可一次性激活对应能力：

```http
POST /api/kits/{kit_name}/apply
```

### 6.3 市场技能

从技能市场检索并安装社区技能：

```http
GET  /api/market/skills?q=keyword     # 浏览 / 搜索
POST /api/market/skills/{name}/install # 安装
POST /api/market/skills/{name}/rate    # 评分
```

### 6.4 智能体（Agents）

| 操作 | 接口 |
| --- | --- |
| 列出 / 创建 | `GET, POST /api/agents` |
| 删除 | `DELETE /api/agents/{agent_id}` |
| 切换当前智能体 | `POST /api/agents/{agent_id}/switch` |
| 活动流 | `GET /api/agents/activity` |

在 **AgentPanel** 中点击"当前"徽标可切换活动智能体；切换后对话与编排随即生效。

---

## 7. 知识库与检索（RAG）

1. **创建知识库**（Knowledge 面板或 API）：

   ```http
   POST /api/rag/kbs
   { "name": "supply-chain", "description": "..." }
   ```

2. **上传文档**：支持 PDF / DOCX / PPTX / Markdown / 纯文本 / 表格，自动解析 + 切块 + 向量化。

   ```http
   POST /api/rag/add
   ```

3. **混合检索**（向量 + BM25 + 重排序，带质量评估 Recall@k / MRR）：

   ```http
   POST /api/rag/search
   { "kb": "supply-chain", "query": "上季度缺货原因" }
   ```

4. **记忆检索**（跨会话长期记忆）：

   ```http
   GET /api/memory/search?q=...
   GET /api/memory/stats
   ```

文档解析接口：`POST /api/document/parse`、`POST /api/document/extract`。

---

## 8. 学习循环（L0 → L1 → L2）

GleanChwah 的"自进化"能力。理解三个阶段有助于你正确确认产物：

- **L0 · 觅食（Forage）**：只读地从 Gitee / 网页 / 浏览器采集知识，落盘笔记 + manifest，生成 `FORAGE_REPORT`（无副作用）。
- **L1 · 结晶（Crystallize）**：在沙箱里跑测试（baseline vs after），过质量门禁，把有效改动结晶为候选技能，并开 draft 分支。
- **L2 · 应用（Apply）**：安全合并（ff-only → rebase → `--no-ff`），合并后护栏自动回归；失败则回滚。`LineageAudit` 记录 `applied / rolled_back` 溯源。**默认不强制推送远程**，需人工审查。

**作为用户，你如何参与：**

| 操作 | 接口 / 面板 |
| --- | --- |
| 查看执行轨迹（产物面板数据源） | `GET /api/learning/traces` |
| 查看待确认技能 | `GET /api/learning/pending` |
| 接受候选技能 | `POST /api/learning/accept/{skill_name}` |
| 拒绝候选技能 | `POST /api/learning/reject/{skill_name}` |

在 **Artifacts（产物）面板** 中查看候选技能详情，点击"接受 / 拒绝"即可完成人工闭环。回归自动回滚保证主分支永远可运行。

---

## 9. 插件系统

插件用于扩展内核能力（新的数据源、工具、适配器）。完整生命周期：**discover → load → activate → deactivate → uninstall**，并支持从 PyPI 远程安装。

| 操作 | 接口 |
| --- | --- |
| 列出已安装插件 | `GET /api/plugins` |
| 检索可安装插件 | `GET /api/plugins/available` |
| 安装（如 `pip:name`） | `POST /api/plugins/install` |
| 加载 | `POST /api/plugins/{name}/load` |
| 激活 | `POST /api/plugins/{name}/activate` |
| 停用 | `POST /api/plugins/{name}/deactivate` |
| 卸载 | `DELETE /api/plugins/{name}` |

> 安全：插件隔离安装；安装前经过签名校验 + 静态扫描；禁止访问内核私有 API。

---

## 10. 命令行（CLI）

安装后可用 `gleanchwah` 入口：

```bash
gleanchwah --help          # 查看全部子命令
gleanchwah run             # 启动 API 服务（默认 :8765）
gleanchwah --version       # 打印版本（0.5.0）
# 其它子命令随模块加载自动注册（学习循环、插件、配置等）
```

---

## 11. 分析引擎（API 速查）

分析能力以 REST 暴露，供前端与第三方调用：

| 能力 | 接口 | 说明 |
| --- | --- | --- |
| OLAP 多维 | `POST /api/engine/olap` | drill / slice / dice / pivot / rank |
| 时间序列预测 | `POST /api/engine/forecast` | 趋势预测 + 突变检测 + 回测 |
| 异常检测 | `POST /api/engine/anomaly` | zscore / rule |
| 自然语言转 SQL | `POST /api/engine/sql` | 生成前 EXPLAIN 预检 |
| 数据质量 | `GET /api/engine/quality` | 完整质量报告 |

---

## 12. 配置与鉴权

- **配置读写**：`GET, PUT /api/config`。
- **鉴权**：登录 `/api/auth/login` 返回 token，后续请求带 `Authorization: Bearer <token>`；刷新用 `/api/auth/refresh`。
- **审计**：`GET /api/admin/audit` 查看审计日志（RBAC 越权调用会被拦截并记录）。
- **密钥**：统一存于 `SecretVault`（文件权限 0600），不再明文落盘。

---

## 13. 部署与运维

- **健康检查**：`GET /api/health` → `{"status":"ok","version":"0.5.0",...}`。
- **依赖安装触发**：`POST /api/install-deps` + `GET /api/install-deps/status`（长任务进度查询）。
- **多 Agent 编排**：`POST /api/orchestrate`；路由建议 `GET /api/orchestrate/route`。
- **日志**：结构化日志（`structlog`），生产建议接入 `prometheus-client` / `opentelemetry`（见 `security` extra）。

---

## 14. 故障排查

| 现象 | 可能原因 | 处理 |
| --- | --- | --- |
| `gleanchwah: command not found` | 未安装或不在 venv | `pip install -e .` 并激活 venv |
| 前端空白 / 连不上后端 | 后端未启动或端口占用 | 确认 `gleanchwah run` 在 `8765` 已起；检查防火墙 |
| 技能安装失败 | 网络 / PyPI 源不可达 | 检查 `pip` 源；用 `pip:name` 显式指定 |
| 学习循环无出网 | 沙箱网络受限 | 觅食为只读，确认 `ForageSource` 配置正确 |
| 深色模式破版 | 旧组件未接入设计系统 | 更新到 v0.5.0 组件（已统一 CSS 变量令牌） |
| Docker 构建报缺包 | 依赖安装阶段失败 | 见 `Dockerfile`；移除历史 `|| true` 后可暴露真实错误 |

---

## 15. 下一步

- 想深入接口？→ [API 参考](api.md)
- 想理解架构与数据流？→ [架构文档](architecture.md)
- 想本地起文档站？→ `pip install -e .[docs] && mkdocs serve`（配置见 `mkdocs.yml`）
- 想参与贡献？→ 见 `CONVENTIONAL_COMMITS.md` 与 `CODEOWNERS`

> 拾遗（GleanChwah）以 MIT 协议开源。欢迎 Issue 与 PR。
