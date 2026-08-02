# 桌面端 UI 架构说明

> 版本：v0.8.0 ｜ 最后更新：2026-07-29

拾遗（GleanChwah）桌面端采用 **Electron + React + Vite + TailwindCSS + Zustand** 技术栈。本文档说明桌面端 UI 的目录结构、组件清单与启动方式。

## 1. 目录结构

```
desktop/
├── electron/                 # Electron 主进程
│   ├── main.ts               # 主进程入口
│   └── preload.ts            # 预加载脚本（IPC 桥接）
├── ui/                       # 前端 React 工程
│   ├── src/
│   │   ├── main.tsx          # React 入口
│   │   ├── App.tsx           # 根组件（路由）
│   │   ├── i18n.ts           # 国际化配置
│   │   ├── stores/
│   │   │   ├── useStore.ts   # Zustand 全局状态
│   │   │   └── useStore.test.ts
│   │   └── components/       # 业务组件
│   ├── vite.config.ts        # Vite 构建配置
│   └── package.json
├── server/                   # 桌面端内置 FastAPI 后端（9 个 router）
│   ├── skill_market_api.py
│   ├── billing_routes.py
│   ├── sso_routes.py
│   ├── rbac.py
│   ├── multi_channel.py
│   ├── health.py
│   ├── isolation.py
│   ├── metrics.py
│   └── auto_updater.py
└── e2e/                      # Playwright E2E 测试
    └── smoke.spec.ts
```

## 2. 组件清单（共 18 个业务组件）

| 组件 | 行数 | 功能 |
|------|------|------|
| `ChatPanel.tsx` | 302 | 对话主面板 |
| `SkillMarket.tsx` | 349 | 技能市场 |
| `SkillsStore.tsx` | 412 | 技能商店管理 |
| `Sidebar.tsx` | 280 | 侧边栏导航 |
| `Dashboard.tsx` | 258 | 总览看板 |
| `KnowledgeBase.tsx` | 248 | 知识库视图 |
| `ThinkingChainPanel.tsx` | 251 | 思维链可视化 |
| `SupplyChainDashboard.tsx` | 217 | 供应链看板（v0.8 新增） |
| `DocumentViewer.tsx` | 209 | 文档查看器 |
| `Settings.tsx` | 205 | 设置页面 |
| `ArtifactsPanel.tsx` | 185 | 制品面板 |
| `AgentPanel.tsx` | 149 | Agent 控制面板 |
| `OrchestratorDAG.tsx` | 148 | 编排 DAG 可视化（v0.8 新增） |
| `AgentActivity.tsx` | 137 | Agent 活动时间线（v0.8 新增） |
| `Toast.tsx` | 99 | 全局消息提示 |
| `ErrorBoundary.tsx` | 40 | 错误边界 |
| `ThemeToggle.tsx` | 33 | 主题切换 |
| `ui/primitives.tsx` | 210 | UI 原子组件库 |

## 3. 启动方式

### 3.1 开发模式

```bash
# 安装依赖
cd desktop/ui
npm install

# 启动 Vite 开发服务器（监听 5173 端口）
npm run dev

# 另起终端，启动 Electron 主进程
cd desktop
npm run electron:dev
```

### 3.2 生产构建

```bash
cd desktop/ui
npm run build      # Vite 构建到 dist/
cd ..
npm run electron:build  # electron-builder 打包
```

### 3.3 仅启动后端 API

```bash
# 在主仓库根目录
pip install -e .
gleanchwah-api     # 启动 FastAPI（默认监听 8000 端口）
```

## 4. 状态管理

- **全局状态**：`stores/useStore.ts`（Zustand）
- **主题切换**：`components/ThemeToggle.tsx`
- **国际化**：`i18n.ts`（中/英双语，词条来自 `gleanchwah/i18n/`）

## 5. 核心组件 Props 速查

| 组件 | 主要 Props | 说明 |
|------|-----------|------|
| `ChatPanel` | `conversationId?: string`, `agentId?: string` | 对话主面板，流式 SSE 渲染 |
| `Sidebar` | `activeRoute: string`, `onNavigate: fn` | 侧边栏导航，全局路由入口 |
| `Dashboard` | `period?: "day"\|"week"\|"month"` | 总览看板，聚合 Agent / 技能 / 系统指标 |
| `SkillMarket` | `filter?: string` | 技能市场，支持分类筛选与安装 |
| `SkillsStore` | `editable?: boolean` | 技能商店管理，维护本地技能包 |
| `KnowledgeBase` | `kbId?: string` | 知识库视图，文档切片与检索 |
| `ThinkingChainPanel` | `traceId: string` | 思维链可视化，展示 Agent 推理步骤 |
| `AgentPanel` | `agentId: string` | Agent 控制面板，启停与参数调整 |
| `AgentActivity` | `agentId?: string`, `limit?: number` | 活动时间线（v0.8 新增） |
| `OrchestratorDAG` | `workflowId: string` | 编排 DAG 图（v0.8 新增） |
| `SupplyChainDashboard` | `dateRange?: DateRange` | 供应链看板（v0.8 新增） |
| `Settings` | — | 设置页面，主题/语言/API 配置 |
| `DocumentViewer` | `docId: string` | 文档查看器，支持 Markdown / PDF |
| `ArtifactsPanel` | `runId?: string` | 制品面板，展示代码/图表/报告输出 |
| `ErrorBoundary` | `fallback?: ReactNode` | 错误边界 |
| `Toast` | `toasts: ToastItem[]`, `onDismiss: fn` | 全局消息提示 |
| `ThemeToggle` | `size?: "sm"\|"md"\|"lg"` | 主题切换 |

## 6. 与后端的通信

桌面端通过 **WebSocket**（实时消息）+ **HTTP REST**（CRUD 操作）与 FastAPI 后端通信：

| 通道 | 用途 |
|------|------|
| `/api/chat` | Agent 对话（SSE 流式） |
| `/api/skills` | 技能 CRUD |
| `/api/knowledge` | 知识库管理 |
| `/api/orchestrate` | 多 Agent 编排 |
| `/api/billing` | 计费 |
| `/api/sso` | 单点登录 |
| `/api/rbac` | 角色权限 |
| `/api/health` | 健康检查 |
| `/api/metrics` | 监控指标 |

## 7. v0.8.0 新增组件

| 组件 | 用途 | 触发场景 |
|------|------|----------|
| `AgentActivity.tsx` | Agent 活动时间线 | 用户与 Agent 交互全过程可视化 |
| `OrchestratorDAG.tsx` | 多 Agent 编排 DAG 图 | 复杂任务分解与执行流程展示 |
| `SupplyChainDashboard.tsx` | 供应链看板 | 行业 Agent 数据汇总 |

## 8. 常见问题（FAQ）

**Q: `npm run electron:dev` 提示找不到 Python 后端？**  
A: 在仓库根目录先运行 `pip install -e .` 安装依赖，然后单独启动 API：`gleanchwah-api`。桌面端默认连接 `http://127.0.0.1:8000`。

**Q: 如何新增一个左侧菜单项？**  
A: 编辑 `components/Sidebar.tsx` 的导航数组，并在 `App.tsx` 路由表中增加对应组件。

**Q: 组件崩溃如何定位？**  
A: 打开 DevTools（`Ctrl+Shift+I`），查看 Console；`ErrorBoundary` 会捕获未处理异常并展示 fallback。

---

*本文档随桌面端模块演进同步更新。如发现遗漏组件，请提交 PR 至 `docs-site/guide/desktop-ui.md`。*
