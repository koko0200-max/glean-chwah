# 架构概览

> 拾遗的核心架构：5 层金字塔

## 架构图

```mermaid
graph TB
    subgraph "🖥️ 用户界面层"
        UI1[Electron 桌面 UI]
        UI2[REST API]
        UI3[CLI / REPL]
    end

    subgraph "🤖 协调层"
        ORC[Orchestrator<br/>多 Agent 编排]
        AGT[AgentManager<br/>Agent 注册/调度]
    end

    subgraph "🧬 智能层"
        UA[UnifiedAgent<br/>统一 Agent]
        SK[SkillSystem<br/>技能管理]
        MEM[Memory<br/>短期/长期记忆]
        LR[LearningLoop<br/>5 阶段学习]
    end

    subgraph "🔧 能力层"
        E1[OLAP 分析]
        E2[SQL 生成]
        E3[时序预测]
        E4[异常检测]
        E5[RAG 检索]
        E6[沙箱执行]
        E7[插件系统]
    end

    subgraph "💾 基础设施层"
        DB[(SQLite)]
        VDB[(ChromaDB)]
        FS[文件存储]
        LLM[LLM 适配器]
        EVT[EventBus]
    end

    UI1 --> ORC
    UI2 --> ORC
    UI3 --> ORC
    ORC --> AGT
    ORC --> UA
    AGT --> UA
    UA --> SK
    UA --> MEM
    UA --> LR
    UA --> E1
    UA --> E2
    UA --> E3
    UA --> E4
    UA --> E5
    UA --> E6
    UA --> E7
    LR --> SK
    E1 --> DB
    E5 --> VDB
    E6 --> FS
    UA --> LLM
    SK --> EVT
    ORC --> EVT
```

## 5 层架构

### 1. 用户界面层 (Presentation)

- **Electron 桌面 UI**：React + Vite + TailwindCSS
- **REST API**：FastAPI 提供 41 个端点
- **CLI / REPL**：交互式命令行

所有界面都调用下层的协调层，不直接接触智能层。

### 2. 协调层 (Orchestration)

- **Orchestrator**：多 Agent 协作（DAG 编排）
- **AgentManager**：Agent 注册、切换、生命周期

Orchestrator 决定「这个查询该交给哪个 Agent」，可能触发多个 Agent 并行/串行执行。

### 3. 智能层 (Intelligence)

- **UnifiedAgent**：统一 Agent 接口，所有 Agent 的基类
- **SkillSystem**：技能注册、激活、生命周期
- **Memory**：对话历史、用户偏好、长期事实
- **LearningLoop**：5 阶段学习管道（核心创新）

智能层是框架的「大脑」。所有能力层（分析、生成）都通过技能暴露给 Agent。

### 4. 能力层 (Capabilities)

| 模块 | 功能 |
|------|------|
| OLAP 分析 | 多维透视（drill/pivot/rank/compare）|
| SQL 生成 | 自然语言 → 安全 SQL |
| 时序预测 | 线性/ARIMA/Prophet |
| 异常检测 | Z-score / 规则 / 隔离森林 |
| RAG 检索 | 向量 + FTS 混合 |
| 沙箱执行 | 安全代码运行 |
| 插件系统 | 第三方扩展点 |

### 5. 基础设施层 (Infrastructure)

- **SQLite**：配置、记忆、技能元数据
- **ChromaDB**：向量存储
- **文件存储**：上传文件、生成产物
- **LLM 适配器**：DeepSeek / OpenAI / 兼容接口
- **EventBus**：解耦的事件总线

## 核心数据流

### 单轮对话流程

```
1. UI 接收用户查询
   ↓
2. Orchestrator 路由到合适的 Agent
   ↓
3. Agent.run() 执行：
   a. Memory 加载对话上下文
   b. SkillSystem 决定调用哪些技能
   c. 调用能力层（OLAP / SQL / RAG ...）
   d. LLM 整合信息生成回复
   ↓
4. 返回响应给 UI
   ↓
5. LearningLoop 异步处理：
   a. Tracker 记录轨迹
   b. Evaluator 评估价值
   c. Reflector 提炼模式
   d. Crystallizer 结晶为技能
   e. Nudge 推送用户确认
```

### 多 Agent 编排流程

```
用户查询："分析销售数据并写报告"
   ↓
Orchestrator 分解为：
   ├── Task 1: data-analyst (加载数据 + OLAP 分析)
   ├── Task 2: writer (基于分析结果写报告)
   └── Task 3: chart-gen (生成可视化图表)
   ↓
并行/串行执行，handoff 传递上下文
   ↓
合并输出
```

## 关键设计决策

### 1. 异步优先

所有 Agent 操作都是 async/await，确保 I/O 密集型场景（LLM 调用、数据库查询）不阻塞。

### 2. 线程安全

- EventBus：RLock
- Memory：RLock
- Tracker：Lock

每个共享资源都有显式锁，可安全用于多线程环境。

### 3. 模块化

每个子系统（Skill / Memory / RAG）都是独立模块，可单独使用或替换。

### 4. 可观测性

- Prometheus 指标（QPS/延迟/错误率）
- JSON 结构化日志
- 链路追踪 ID

## 与 Hermes 的关系

拾遗融合了三大项目的精华：

- 🧬 **Hermes Agent**：学习循环（5 阶段闭环）
- 🏗️ **OpenClaw**：工程架构（异步优先、线程安全、模块化）
- 🖥️ **WorkBuddy**：桌面体验（Electron + React UI）

## 下一步

- 📚 [核心概念](/guide/core-concepts) — 关键术语
- 🤖 [Agent 系统](/guide/agents) — Agent 详解
- 🧬 [学习循环](/guide/learning-loop) — 自进化机制