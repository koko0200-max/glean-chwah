# Community Skills — 移植与适配记录

> 日期：2026-07-31 | 来源：开源 AI Agent Skills 高峰项目整理

## 本次移植概览

从 2026 年年中高星开源 Agent Skills 项目中精选 10 个能力，参考其设计模式与核心逻辑，
适配到 GleanChwah 技能体系中。所有新技能遵循 `SkillModule` 协议（`skill_meta` + `async execute()`）。

| # | 技能名称 | 来源项目 | 来源星标(约) | 适配说明 |
|---|---------|---------|-------------|---------|
| 1 | `deep_research` | SenseNova-Skills (商汤) | 开源 | 多源迭代调研、知识缺口检测、结构化报告生成 |
| 2 | `data_analysis` | liangdabiao/claude-data-analysis + csv-data-summarizer | — | 数据画像、统计摘要、IQR异常检测、Sharpe比率/最大回撤 |
| 3 | `code_review` | obra/superpowers | 200K | AST复杂度分析、安全模式扫描（15条规则）、代码异味检测 |
| 4 | `git_workflow` | obra/superpowers | 200K | 分支管理、conventional commit、PR描述生成、仓库健康检查 |
| 5 | `content_creation` | JimLiu/baoyu-skills | 13.8K | 选题→草稿→多平台适配(微博/微信/小红书/Twitter/LinkedIn)→排期 |
| 6 | `infographic_gen` | SenseNova-Skills + baoyu-skills | — | 指标卡/对比表/时间线/摘要卡/KPI看板，HTML输出，4套主题 |
| 7 | `text_humanizer` | op7418/Humanizer-zh | 1.7K | 中英文AI写作痕迹检测与消除，3级强度，AI概率评分 |
| 8 | `prompt_engineering` | LangChain Hub + CrewAI | — | 提示词创建/优化/分析/评估，5种模板类型，质量评分 |
| 9 | `web_inspector` | Browserbase/skills | 3.5K | 页面检查/链接验证/SSL证书/HTTP头安全分析/全量审计 |
| 10 | `workflow_builder` | CrewAI + Dify + LangChain | — | 声明式工作流、5个预置模板、拓扑排序、依赖环检测 |
| 11 | `data_cleanser` | csv-data-summarizer + 社区模式 | — | 空行清理/文本规范化/类型推断/去重/缺失值填充/异常值处理 |

## 设计原则

1. **纯标准库优先**：所有技能仅依赖 Python 标准库，不引入额外第三方包
2. **协议兼容**：遵循 `SkillModule` Protocol，可被 `SkillSystem` 自动发现注册
3. **中英双语**：内容创作、文本去痕等技能原生支持中文场景
4. **可组合**：`workflow_builder` 可将多个技能编排为流水线
5. **安全审计**：`code_review` 内置 15 条安全规则（eval/exec/shell注入/硬编码密钥等）

## 与现有技能的协同

```
workflow_builder
├── data_pipeline: data_cleanser → data_analysis → infographic_gen → file_format_convert
├── research_workflow: web_search → web_inspector → deep_research → text_humanizer
├── content_pipeline: content_creation(ideate→draft→adapt→schedule)
├── code_quality: code_review → code_execution → git_workflow
└── office_report: db_query → data_analysis → chart_gen → infographic_gen → file_format_convert
```

## 移植来源说明

| 来源项目 | 原始类型 | 适配方式 |
|---------|---------|---------|
| SenseNova-Skills | SKILL.md + Python脚本 | 参考能力设计，用纯stdlib重新实现 |
| obra/superpowers | SKILL.md 指令包 | 提取核心逻辑为Python可执行技能 |
| liangdabiao/claude-data-analysis | Claude Code技能 | 移植统计分析逻辑，适配GleanChwah协议 |
| JimLiu/baoyu-skills | Cursor技能 | 参考多平台适配规则，重写为通用技能 |
| op7418/Humanizer-zh | Claude SKILL | 参考中英文模式库，扩展为双语检测+修复 |
| Browserbase/skills | SKILL.md | 参考巡检流程，用urllib实现无依赖检查 |
| LangChain Hub | Prompt模板 | 参考模板结构，实现提示词工程工具链 |
| CrewAI | Agent编排框架 | 参考crew模式，实现声明式工作流引擎 |
