# Agent Templates

预构建 Agent 角色模板，灵感来自 CrewAI 的角色驱动模式。

每个模板定义 Agent 的角色、目标、背景故事和可用技能，支持 `gleanchwah agent load <name>` 一键加载。

## 可用模板

| 模板 | 角色 | 适用场景 |
|------|------|---------|
| supply-chain-analyst | 供应链分析师 | 缺货分析、库存优化、需求预测 |
| data-scientist | 数据科学家 | 数据挖掘、统计分析、建模 |
| report-writer | 报告撰写员 | 自动生成周报/月报/专题报告 |
| code-reviewer | 代码审查员 | 代码质量检查、安全审计 |
| operations-manager | 运营经理 | 流程优化、效率提升、资源调度 |

## 使用方式

```python
from gleanchwah.community import AgentTemplate

agent_tpl = AgentTemplate.load("supply-chain-analyst")
agent = UnifiedAgent(config=agent_tpl.to_agent_config())
```
