# Agentic-UX 对齐与地基补强（2026-08-01）

本文件记录：用 4 篇 Agentic-UX 文章（3 篇产品/交互侧 + 1 篇工程侧）反向校验 GleanChwah
架构后，识别出的缺口，以及本轮为补齐缺口新增的模块。

## 一、来源文章

| # | 侧面 | 主题 |
|---|---|---|
| 1-3 | 产品 / 交互 | Agentic UX：智能体交互范式（Nudelman 框架、四层模型、"雇佣 AI"） |
| 4 | 工程 | Agentic AI Engineering：六大工程模式实战 |

**核心洞察**：Agentic UX 的本质是设计一条"行为闭环"，而不是设计页面。产品侧描述闭环
长什么样、会踩什么坑；工程侧给出用哪些模式把它焊死。

## 二、六大工程模式 ↔ GleanChwah 落点

| 模式 | 落点 | 状态 |
|---|---|---|
| Prompt Chaining | `planner/` | ✅ 已有 |
| Routing | `orchestration._select` | ✅ 已有（本轮修了 CJK 分词） |
| Orchestrator-Workers | `Orchestrator` + `CapabilityRegistry` | ✅ 已有 |
| Human-in-the-Loop | 四级风险引擎 ASK/REVIEW | ✅ 已有判定，本轮补**表达层** |
| Parallelization | `CapabilityRegistry.execute_many` | ✅ **本轮新增** |
| Evaluator-Optimizer | `engine/evaluator.py` | ✅ **本轮新增** |

## 三、缺口诊断 → 本轮补齐

| 优先级 | 缺口（文章命题） | 补齐模块 | 一句话 |
|---|---|---|---|
| 🔴 最高 | **stop/pause 中断信号**（唯一被称"底线"的能力）| `engine/control_signals.py` | 协作式中断：编排器每步查检查点，STOPPED 优雅退出、PAUSED 阻塞至恢复；内存+文件双通道，外部进程可叫停 |
| 🟡 中 | **Evaluator-Optimizer 自检重试** | `engine/evaluator.py` | 执行→评分→不达标带反馈重跑；`HeuristicEvaluator`（零依赖）/`LLMEvaluator` 可插拔；永远返回最好一次 |
| 🟢 低 | **ASK 的"交还控制权"表达层** | `engine/handoff.py` | 把 `RiskDecision` 翻译成人类可读、可回应的 `HandoffRequest`；`as_approval_fn()` 与既有 GuardedSandbox 无缝对接；超时保守拒绝 |
| ⚙️ 效率 | Parallelization 未做 | `CapabilityRegistry.execute_many` + `Orchestrator.run_many` | 并发批量执行 + 信号量限流 + 子任务级失败隔离 |

## 四、行为闭环：新模块如何咬合

```
        ┌─────────────── control_signals（刹车）───────────────┐
        │  每个检查点：STOPPED→StopRequested / PAUSED→阻塞      │
        ▼                                                      │
  感知/意图 ──▶ Routing(_select) ──▶ 风险审批 ──▶ 执行 ──▶ 自检(evaluator)
                                        │                        │
                                   ASK/REVIEW                不达标带反馈重试
                                        ▼                        ▼
                                  handoff（转向灯）          converged / 用尽预算
                                  交还给人 → 等答复 ──▶ 批准/拒绝
```

**设计一致性**：四个新模块全部遵循 GleanChwah 既有哲学——
- **零侵入**：不改 `session.py` / `risk_policy.py` 语义，纯新增；编排器把它们当**可选依赖**挂载，不挂载则行为与旧版完全一致（10 项冒烟测试含旧路径回归）。
- **保守降级**：无审批回调 = 拒绝（软禁用 > 硬放行）；超时 = 拒绝；评估失败 = 低分而非崩溃。
- **失败隔离**：并发子任务、评估调用、文件通道写入，任一异常都不反噬主流程。

## 五、验证

`_smoke2.py` 已扩展至 **10 项**，全绿（importlib 桩绕过 `__init__.py` 的 dotenv 依赖）：
risk_policy / run_ledger / skill_registry / orchestration(CJK 路由) / guarded_sandbox /
**control_signals / evaluator / handoff / parallelization / orchestration 集成**。

## 六、仍待办（下一阶段）

- `learning/gep` 的执行反馈与 `run_ledger` 接成闭环（持续学习）。
- Skill/Expert 的**角色访问控制（RBAC）+ 版本管理**（"雇佣 AI"命题）。
- 中断信号与 `run_ledger` 的 CANCELLED 终态打通（stop 后自动收敛账本）。
