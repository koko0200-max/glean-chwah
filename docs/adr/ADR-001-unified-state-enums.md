# ADR-001: 统一状态枚举 (A-02)

> **日期**: 2026-07-28  
> **状态**: 已实施  
> **决策者**: 刘华奇 (glean-chwah 仓库)  

## 背景

GleanChwah 项目中存在两套完全重复的 `TaskStatus` 和 `HandoffReason` 枚举：

| 位置 | 定义 | 值 |
|------|------|---|
| `gleanchwah/types.py` | TaskStatus | pending/running/completed/failed/handed_off |
| `gleanchwah/core/orchestrator_types.py` | TaskStatus | **完全相同** |
| `gleanchwah/types.py` | HandoffReason | capability/specialization/escalation/parallel/recovery |
| `gleanchwah/core/orchestrator_types.py` | HandoffReason | **完全相同** |

此外 `core/planner/speculative.py` 的 `StepStatus` 与 `TaskStatus` 重叠 80%（多一个 `skipped`）。

## 方案

1. **`types.py` 为唯一权威源**：所有枚举定义集中在 `gleanchwah/types.py`
2. **`orchestrator_types.py`** 移除独立枚举，改为 `from gleanchwah.types import TaskStatus, HandoffReason, Task, AgentCapability` 重导出
3. **`TaskStatus` 增加 `skipped`**：合并原 `StepStatus.skipped`，planner 使用 `StepStatus = TaskStatus` 别名保持向后兼容
4. **`orchestrator_types.py` 保留独有数据结构**：`TaskGraph`, `HandoffResult`, `OrchestrationResult`, `DEFAULT_CAPABILITIES`

## 后果

### 正面
- **消除 100% 重复**：`TaskStatus` 和 `HandoffReason` 各只有 1 份定义
- **单一事实来源**：修改枚举只需改 `types.py`
- **向后兼容**：`StepStatus` 别名 + `orchestrator_types` 重导出，零破坏性变更
- **测试全绿**：989 passed, 0 failed (2026-07-28)

### 负面
- `orchestrator_types.py` 增加对外部模块的依赖（`from gleanchwah.types import ...`）
- `types.py` 增加 `skipped` 值，对不关心 planner 的消费者是冗余

### 风险
- 低。所有消费者均通过导入验证和 pytest 回归。
