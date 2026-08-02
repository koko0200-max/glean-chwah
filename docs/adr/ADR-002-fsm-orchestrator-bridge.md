# ADR-002: FSM ↔ Orchestrator 桥接接线 (A-03)

> **日期**: 2026-07-28  
> **状态**: 已实施  
> **决策者**: 刘华奇 (glean-chwah 仓库)  

## 背景

GleanChwah 有两套任务生命周期系统：

1. **OrchestratorAgent** (`core/orchestrator.py`)：负责多 Agent 路由、分发、并行执行
2. **FSM 三件套** (`core/fsm/`)：TaskFSM 状态机 + Blackboard 黑板 + Puppeteer 执行器

两者之前独立运行，Orchestrator 的任务执行**不产生 FSM 轨迹**，导致：
- 无法追溯任务状态流转历史
- 无法利用 Blackboard 进行跨任务数据共享
- FSM 能力闲置

## 方案

在 `OrchestratorAgent.execute()` 中注入 `TaskLifecycleBridge`（已存在于 `core/fsm/__init__.py`）：

```
execute(query)
  → bridge = TaskLifecycleBridge(task_id, blackboard=_shared_blackboard)
  → bridge.start_parsing()           # PARSING
  → route → bridge.start_dispatching() # DISPATCHING
  → execute → bridge.start_executing() # EXECUTING
  → complete/fail → bridge.complete()/fail() # COMPLETED/FAILED
  → 每个状态变化写入 Blackboard (namespace="task:{id}")
```

## 后果

### 正面
- **每次任务产生完整 FSM 轨迹**：状态快照存入 Blackboard，可回溯审计
- **共享 Blackboard**：一个进程内所有任务共享一个 Blackboard 实例
- **零破坏性**：纯增量注入，不修改已有执行逻辑
- **测试全绿**：989 passed, 0 failed

### 负面
- Orchestrator 初始化时需创建共享 Blackboard（一次性开销）
- 增加 import 依赖：`orchestrator.py` → `core.fsm`

### 风险
- FSM 轨迹写入 I/O 开销（<1ms/次，6 次/任务，可忽略）
- 长时间运行需关注 Blackboard 内存增长（未来可加 TTL 清理策略）
