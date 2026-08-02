# Skill Packs

按行业/场景打包的技能集合，灵感来自 ComfyUI Custom Nodes 的打包模式。

一个 Skill Pack 是一组协同工作的技能 + 预配置 Agent + 工作流模板，一键安装即可获得完整能力。

## 可用技能包

| 技能包 | 描述 | 包含技能 | 包含 Agent | 包含工作流 |
|--------|------|---------|-----------|-----------|
| supply-chain-pack | 供应链管理全套装 | db_query, data_table, chart_gen, calculator | supply-chain-analyst, report-writer | daily-shortage-report, weekly-inventory-review |
| data-analysis-pack | 数据分析全套装 | db_query, data_table, chart_gen, code_execution | data-scientist, report-writer | data-quality-pipeline, report-generation-pipeline |
| developer-pack | 开发辅助全套装 | code_execution, file_operations, log_analyzer, regex_tool | code-reviewer | — |

## 安装方式

```bash
gleanchwah hub install-pack supply-chain-pack
```
