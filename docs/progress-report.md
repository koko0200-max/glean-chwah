# GleanChwah 项目进度报告
> 生成日期: 2026-07-23

---

## 一、项目总览

```text
后端代码:        ✅ 92 Python 文件 / ~16K 行 / 28 commits
前端代码:        ✅ 14 TypeScript 文件 / 2,121 行
Electron 壳:     ✅ 2 文件 / 230 行 (系统托盘/通知/单例)
───────────────   ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─
项目总量:        ✅ 107+ 代码文件 / ~19K 行
API 端点:        ✅ 39 个 REST 端点
测试用例:        ✅ 61 passed
内建技能:        ✅ 28 个技能模块 (3,412 行代码)
专家套件:        ✅ 7 套 Kits
───────────────   ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─
生产成熟度:      ⭐⭐⭐☆☆   MVP 5/10
```

---

## 二、各模块完成度

### 核心引擎 (95%)

| 模块 | 状态 | 说明 |
|:-----|:-----|:------|
| UnifiedAgent | ✅ | 多 Provider 对话引擎 |
| UnifiedMemory | ✅ | FTS5 + 向量的混合搜索 |
| SkillSystem | ✅ | DB 持久化的技能注册/发现 |
| AgentManager | ✅ | 多 Agent CRUD + 切换 |
| Orchestrator | ✅ | 738 行 / 多 Agent 编排路由 |
| ExpertKits | ✅ | 7 套文件驱动的专家套件 |
| EventBus | ✅ | 事件发布/订阅总线 |
| PluginManager | ✅ | 插件生命周期 + 远程安装 |

### 学习循环 (90%)

| 模块 | 状态 | 说明 |
|:-----|:-----|:------|
| Tracker | ✅ | 轨迹记录 (SQLite) |
| Evaluator | ✅ | 启发式 + LLM 价值评估 |
| Reflector | ✅ | 轨迹→技能指令提炼 |
| Crystallizer | ✅ | 指令→SKILL.md 结晶 |
| Nudge | ✅ | 用户确认闭环 (SQLite) |
| LearningLoop | ✅ | 5 阶段编排器 |
| 端到端测试 | ✅ | Mock 全流程验证 |

### 分析引擎 (100%)

| 模块 | 状态 | 说明 |
|:-----|:-----|:------|
| OLAP 多维分析 | ✅ | Drill/Slice/Dice/Pivot |
| 时序预测 | ✅ | ARIMA + 趋势分解 |
| 异常检测 | ✅ | 统计 + 规则引擎 |
| 数据质量 | ✅ | 完整性/一致性/异常检测 |
| SQL 生成 | ✅ | NL→SQL + 查询验证 |
| 图表生成 | ✅ | Bar/Line/Pie/Heatmap |
| 报告生成 | ✅ | 周报/分析/预测/异常 |

### 桌面后端 (100%)

- 39 个 REST 端点, 全部 200 验证通过
- 涵盖: 核心 / Agent / 技能 / 套件 / 插件 / 学习 / 分析 / 文档 / RAG / 编排

### 桌面前端 (80%)

- 10 个组件已开发: App, Sidebar, Dashboard, Chat, SkillsStore, KnowledgeBase, AgentConfig, Settings, Learning, SidePanel
- Dashboard 已接入实时 API 数据
- 需在用户电脑上 `cd desktop/ui && npm run build` 验证生产构建

### Electron 壳 (60%)

- 系统托盘 / 后台隐藏 / 通知 / 单例锁 ✅
- 生产打包 (AppImage/NSIS/dmg) ❌

### 插件系统 (90%)

| 功能 | 状态 |
|:-----|:-----|
| 本地插件发现 | ✅ |
| 加载/激活/停用/卸载 | ✅ |
| 远程 PyPI 安装 | ✅ |
| 插件市场 (mock) | ✅ |
| UI 安装标签页 | ✅ |
| 真实 PyPI 搜索 | ⚠️ 需外网 (国内 fallback mock) |

### 技能系统 (100%)

28 个内置技能, 7 个 Expert Kits, 全部 200 验证通过。

### RAG 与文档 (100%)

- 多知识库 CRUD + 向量检索 + 混合搜索 ✅
- 文档解析 (含 MinerU 回退) ✅

---

## 三、API 端点清单 (39 个)

### 核心 (3)
| 端点 | 方法 | 说明 |
|:-----|:-----|:-----|
| /api/health | GET | 健康检查 |
| /api/chat | POST | 对话 |
| /api/config | GET | 配置 |

### Agent 管理 (4)
| 端点 | 说明 |
|:-----|:------|
| GET /api/agents | 列表 |
| POST /api/agents | 创建 |
| DELETE /api/agents/{id} | 删除 |
| POST /api/agents/{id}/switch | 切换 |

### 技能 & 套件 (3)
| 端点 | 说明 |
|:-----|:------|
| GET /api/skills | 列表(支持 category 过滤) |
| GET /api/kits | 套件列表 |
| POST /api/kits/{name}/apply | 应用套件 |

### 插件 (7)
| 端点 | 说明 |
|:-----|:------|
| GET /api/plugins | 已安装插件列表 |
| POST /api/plugins/{name}/load | 加载 |
| POST /api/plugins/{name}/activate | 激活 |
| POST /api/plugins/{name}/deactivate | 停用 |
| DELETE /api/plugins/{name} | 卸载 |
| GET /api/plugins/available | 🆕 插件市场 |
| POST /api/plugins/install | 🆕 远程安装 |

### 学习循环 (6)
| 端点 | 说明 |
|:-----|:------|
| GET /api/learning/traces | 轨迹列表 |
| GET /api/learning/pending | 待确认技能 |
| POST /api/learning/accept/{name} | 接受 |
| POST /api/learning/reject/{name} | 拒绝 |
| GET /api/memory/search | 记忆搜索 |
| GET /api/memory/stats | 🆕 记忆统计 |

### 分析引擎 (5)
| 端点 | 说明 |
|:-----|:------|
| POST /api/engine/olap | 多维分析 |
| POST /api/engine/sql | NL→SQL |
| POST /api/engine/forecast | 时序预测 |
| POST /api/engine/anomaly | 异常检测 |
| GET /api/engine/quality | 数据质量 |

### 文档 & RAG (7)
| 端点 | 说明 |
|:-----|:------|
| POST /api/document/parse | 文档解析 |
| POST /api/document/extract | 结构化提取 |
| GET /api/rag/kbs | 知识库列表 |
| POST /api/rag/kbs | 创建知识库 |
| DELETE /api/rag/kbs/{name} | 删除知识库 |
| POST /api/rag/add | 添加文档 |
| POST /api/rag/search | 知识库搜索 |

### 编排 (2)
| 端点 | 说明 |
|:-----|:------|
| POST /api/orchestrate | 多 Agent 编排 |
| GET /api/orchestrate/route | 路由规则 |

### 系统 (2)
| 端点 | 说明 |
|:-----|:------|
| GET /api/install-deps/status | 🆕 依赖状态 |
| POST /api/install-deps | 🆕 按需安装 |

---

## 四、开发路线图

```text
Phase               Status    ETA       说明
────────────────────────────────────────────────────
核心引擎           ✅ 95%   已完成      Agent/Memory/Skills/Orch/Kits/EventBus
桌面后端 39 端点   ✅ 100%  已完成      FastAPI 全部端点验证通过
桌面前端 10 组件   ✅ 80%   待验证      需在你电脑上 npm run build
Electron 壳        ✅ 60%   待打包      AppImage/NSIS/dmg 配置
插件系统           ✅ 90%   已扩展      新增远程安装 + 市场 API
Expert Kits        ✅ 100%  已完成      7 套件全就绪
内建 28 技能       ✅ 100%  已完成      全部验证通过
学习循环           ✅ 90%   已测试      +8 个自动化测试
────────────────────────────────────────────────────
README 更新        ✅ 本次  已完成
Dashboard 真实数据 ✅ 本次  已完成      接入实时 API
重型依赖按需安装   ✅ 本次  已完成      CLI + API (torch/chromadb/mineru)
插件远程安装       ✅ 本次  已完成      市场 + pip 安装 + UI
────────────────────────────────────────────────────
前端生产构建       📋 待办  P1          在你电脑上 npm run build
Electron 打包      📋 待办  P2          AppImage/NSIS/dmg
.gleanchwah 目录管理 📋 待办  P2          配置/数据/日志统一管理
中财适配           📋 延后  —           插件系统 + supply_chain kit 已预留
```

---

## 五、已知问题

| 编号 | 级别 | 描述 | 状态 |
|:-----|:-----|:-----|:-----|
| B1 | 阻断 | learning KeyError (bootstrap 缺参数) | ✅ 已修 |
| B2 | 阻断 | 前端 tsc 构建失败 (CSS 模块声明) | ✅ 已修 |
| B3 | 阻断 | FTS5 注入崩溃 | ✅ 已修 |
| B4 | 阻断 | api.py load_all 参数错误 | ✅ 已修 |
| D1 | 主要 | API 的 SKILLS_DIR 路径少一层 gleanchwah/ | ✅ 已修 |
| D2 | 次要 | README 过时 | ✅ 已修 |
| D3 | 延迟 | 中财适配 | ⬜ 延后 |
| D4 | 次要 | 插件市场需要外网才能搜索真实 PyPI | ⚠️ 国内 fallback mock |

---

## 六、项目文件结构

```text
gleanchwah/
├── README.md                    ← 主文档 (19KB)
├── docs/
│   ├── hermes-analysis.md       ← Hermes 分析报告
│   └── merge-map.md             ← 融合映射规划
├── gleanchwah/                    ← Python 包
│   ├── core/                    ← 核心引擎
│   ├── learning/                ← 学习循环
│   ├── engine/                  ← 分析引擎
│   ├── rag/                     ← 知识库
│   ├── document/                ← 文档流水线
│   ├── sandbox/                 ← 安全沙箱
│   ├── skills/builtin/          ← 28 内置技能
│   ├── plugin/                  ← 旧插件系统
│   ├── scripts/                 ← 工具脚本
│   ├── cli.py                   ← CLI 入口
│   ├── config.py                ← 配置
│   ├── types.py                 ← 数据模型
│   └── tests/                   ← 测试
├── desktop/
│   ├── server/api.py            ← FastAPI 后端
│   ├── ui/src/components/       ← 10 个 React 组件
│   └── electron/                ← Electron 壳
└── skills/kits/                 ← 7 个 Expert Kits
```

---

*本项目为通用 AI Agent 框架，融合 Hermes Agent 学习循环、OpenClaw 工程架构和 WorkBuddy 桌面体验。*
