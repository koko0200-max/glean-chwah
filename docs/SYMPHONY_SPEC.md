# Symphony — 拾遗多 Agent 任务契约规范

> **Symphony** 是拾遗 (GleanChwah) 多 Agent 编排的任务契约标准：定义任务如何在 Orchestrator、多个 Agent、技能之间拆分、传递、状态流转与降级。借鉴 LangGraph 状态机、CrewAI 角色分配、AutoGen 对话协议，但面向拾遗的"统一 Agent + 编排路由"模型。

## 1. 设计目标

- **可声明**：任务以契约（YAML/JSON）描述输入、输出、参与 Agent、状态流转
- **可编排**：Orchestrator 按契约路由，支持顺序/并行/条件分支
- **可观测**：每个状态转移落审计，支持回放与血缘
- **可降级**：任一 Agent 失败时按契约降级（重试/兜底/跳过）

## 2. 任务契约结构

```yaml
# contract: 供应链周报生成
name: supply_chain_weekly_report
version: 0.1.0
description: 汇总 12 基地产销数据生成本周缺货与呆滞报告

inputs:                       # 任务输入声明
  - name: week_range
    type: string
    required: true
  - name: db_path
    type: file
    default: ~/.gleanchwah/data/zhongcai_sales.db

outputs:                      # 任务输出声明
  - name: report_html
    type: file
  - name: report_excel
    type: file

agents:                       # 参与 Agent 及角色
  - id: data_analyst
    kit: data_analyst         # 引用 Expert Kit
    role: extractor           # extractor | transformer | reporter | reviewer
  - id: supply_chain_expert
    kit: supply_chain
    role: transformer
  - id: doc_engineer
    kit: doc_engineer
    role: reporter

states:                       # 状态机定义
  - name: init
    next: [extract]
  - name: extract
    agent: data_analyst
    next: [transform]
  - name: transform
    agent: supply_chain_expert
    next: [report, audit]     # 并行分支
  - name: report
    agent: doc_engineer
    next: [done]
  - name: audit
    agent: data_analyst
    role: reviewer
    next: [done]
  - name: done
    terminal: true

on_failure:                   # 失败策略
  extract: retry(2)           # 重试 2 次
  transform: fallback(template)  # 降级到模板
  report: skip                # 跳过
```

## 3. 状态机（FSM）

```
init → extract → transform ─┬→ report → done
                            └→ audit ──→ done
```

- 每个状态绑定一个 Agent + 角色
- `next` 可多值（并行分支）或单值（顺序）
- 终态 `terminal: true`
- 状态转移落 `learning/traces`（Tracker 记录），支持回放

## 4. Agent 角色枚举

| 角色 | 职责 | 典型 Kit |
|:-----|:-----|:---------|
| `extractor` | 从数据源抽取/查询 | data_analyst |
| `transformer` | 清洗/聚合/计算 | supply_chain, data_analyst |
| `reporter` | 生成报告/图表 | doc_engineer |
| `reviewer` | 审计/校验/质检 | data_analyst, operator |
| `orchestrator` | 路由/编排（隐式，由 Orchestrator 承担） | — |

## 5. 路由规则

Orchestrator 按契约 `states[].next` 路由：

- **顺序**：`next: [single]`
- **并行**：`next: [a, b]`（两路同时执行，都完成才进下一态）
- **条件**：`next` 带 `when` 守卫
  ```yaml
  next:
    - name: report
      when: "transform.ok == true"
    - name: alert
      when: "transform.anomaly_count > 0"
  ```

## 6. 失败与降级

```yaml
on_failure:
  <state>: <strategy>
```

策略枚举：
| 策略 | 行为 |
|:-----|:-----|
| `retry(n)` | 重试 n 次（指数退避） |
| `fallback(target)` | 降级到兜底（模板/简化流程） |
| `skip` | 跳过该态，记录 warning |
| `abort` | 终止整个任务，标记 failed |

失败转移落 `observability/` 审计 + `learning/traces`。

## 7. 与现有模块的关系

| 模块 | Symphony 角色 |
|:-----|:--------------|
| `core/orchestrator` | 契约执行引擎（路由 + 状态机） |
| `core/fsm/` | FSM 实现（Blackboard / Puppeteer） |
| `core/planner/` | 推测式多步规划（可生成契约草案） |
| `agents/` | Agent 预设配置（绑定 Kit） |
| `skills/kits/` | Agent 引用的 Expert Kit |
| `learning/traces` | 状态转移审计与回放 |
| `observability/` | 任务级 metrics/tracing |

## 8. 示例：缺货分析任务

```yaml
name: stockout_analysis_q2
inputs:
  - name: quarter
    value: Q2
agents:
  - id: analyst
    kit: data_analyst
    role: extractor
  - id: scm
    kit: supply_chain
    role: transformer
states:
  - name: query
    agent: analyst
    next: [compute]
  - name: compute
    agent: scm
    next: [report]
  - name: report
    agent: analyst
    role: reporter
    next: [done]
  - name: done
    terminal: true
on_failure:
  query: retry(3)
  compute: fallback(v5_template)
  report: skip
outputs:
  - name: stockout_report
    type: file
```

## 9. 契约校验清单

- [ ] `inputs`/`outputs` 类型声明完整
- [ ] `agents[].kit` 引用的 Kit 存在
- [ ] `states` 形成有向无环图（DAG），有唯一起态与终态
- [ ] 每个 `next` 引用的状态存在
- [ ] `on_failure` 覆盖所有非终态
- [ ] 并行分支的 Agent 无资源竞争（如同一 DB 写）

## 10. 演进路线

- **v0.1（本规范）**：声明式契约 + 顺序/并行/条件路由
- **v0.2**：契约可视化（Mermaid 状态图自动生成）
- **v0.3**：Planner 自动生成契约草案（从自然语言任务描述）
- **v0.4**：跨设备编排（设备配对 + 远程 Agent）

## 参考

- Orchestrator 实现：`gleanchwah/core/orchestrator/`
- FSM：`gleanchwah/core/fsm/`
- 推测式规划：`gleanchwah/core/planner/`
- Agent 预设：`gleanchwah/agents/`
- ARS 技能规范：[ARS_SKILL_PACKAGING.md](ARS_SKILL_PACKAGING.md)
