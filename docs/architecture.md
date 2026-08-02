# GleanChwah 架构

> 版本：v0.5.0 · 拾遗（GleanChwah）通用 AI Agent 框架

本文档用 Mermaid 图描述 GleanChwah 的整体分层、桌面交付通道，以及外环自进化闭环（L0→L1→L2）。

## 1. 整体分层架构

```mermaid
flowchart TB
    subgraph Desktop["桌面交付层 (Electron + React + Vite)"]
        UI["React UI (Tailwind + 设计系统原语)"]
        ELECTRON["Electron 主进程"]
        FROZEN["冻结运行时\n(PyInstaller onefile)"]
    end

    subgraph Bridge["桥接层"]
        API["FastAPI 服务 (:8765)"]
        AUTH["鉴权 / RBAC / JWT"]
    end

    subgraph Kernel["GleanChwah 内核"]
        CORE["core\nagent_manager · memory · orchestrator · skills"]
        ENGINE["engine\nolap · forecasting · anomaly · quality · sql_gen · visualization"]
        RAG["rag\nhybrid retriever · hypergraph"]
        LEARN["learning\nforage(L0) · crystallize(L1) · apply(L2)"]
        SEC["security\nsecrets · rbac · jwt · prompt_guard · sandbox"]
        PLUGIN["plugin\nsdk · installer · event_bus"]
    end

    UI --> ELECTRON
    ELECTRON -->|dev: python -m| API
    ELECTRON -->|prod: 冻结 exe| FROZEN --> API
    API --> AUTH
    API --> CORE
    CORE --> ENGINE
    CORE --> RAG
    CORE --> LEARN
    CORE --> SEC
    CORE --> PLUGIN
```

## 2. 外环自进化闭环（L0 → L1 → L2）

```mermaid
flowchart LR
    subgraph L0["L0 · 觅食 (只读, 无副作用)"]
        F1["ForageSource\n(Gitee / Web / Browser / Links)"]
        F2["笔记落盘 + manifest\n+ FORAGE_REPORT"]
    end
    subgraph L1["L1 · 沙箱自验 + 结晶"]
        T1["sandbox 跑测试\nbaseline vs after"]
        T2["质量门禁\n(quality_gate)"]
        T3["结晶进运行时 SkillSystem\n+ draft 分支"]
    end
    subgraph L2["L2 · 自应用 + 溯源"]
        M1["安全合并\n(ff-only → rebase → --no-ff)"]
        M2["合并后护栏\n回归自动回滚"]
        M3["LineageAudit 溯源\n(rolled_back / applied)"]
    end

    F1 --> F2 --> T1 --> T2 --> T3 --> M1 --> M2 --> M3
    M2 -.回归则回滚.-> L0
    M3 -.推送门禁(默认不推).-> EXT[("远程 master\n需人工审查")]
```

## 3. 引擎层（Engine）

```mermaid
flowchart TB
    OLAP["olap · DataCube\ndrill / slice / dice / pivot / rank / trend"]
    FC["forecasting · TrendForecaster\npredict / detect_trend_change"]
    ANOM["anomaly · zscore / rule"]
    QLT["quality · data_quality / report"]
    SQL["sql_gen · EXPLAIN 预检"]
    VIZ["visualization · chart_generator"]

    OLAP --> API["/api/engine/olap"]
    FC --> API2["/api/engine/forecast"]
    ANOM --> API3["/api/engine/anomaly"]
    QLT --> API4["/api/engine/quality"]
    SQL --> API5["/api/engine/sql"]
```

## 4. 设计要点

- **桌面自包含**：通过 PyInstaller 把 Python 解释器 + `gleanchwah` + 依赖冻结进 `gleanchwah-server(.exe)`，用户装机无需独立 Python。
- **安全边界**：计算器 `eval` 已禁用属性访问与 dunder；密钥存于 `SecretVault`（文件 0600）；插件隔离安装；`prompt_guard` 拦截越权提示；沙箱执行走 `safe_subprocess`。
- **可演进**：学习循环把“觅食→结晶→应用”形成闭环，并经由 `LineageAudit` 做不可变溯源，回归自动回滚，绝不强制推送。
- **主题无关 UI**：桌面前端统一消费 CSS 变量令牌（light/dark/system），组件基于 `ui/primitives.tsx` 原语层，深色模式不破版。
