# Prompt Gallery

社区共享提示词模板库，灵感来自 LangChain Hub。

## 目录结构

```
prompts/
├── supply-chain/        # 产销供应链
│   ├── shortage-analysis.md
│   ├── demand-forecast.md
│   └── inventory-optimize.md
├── data-analysis/       # 数据分析
│   ├── sql-generate.md
│   ├── chart-suggest.md
│   └── anomaly-explain.md
├── document/            # 文档处理
│   ├── report-generate.md
│   ├── meeting-summary.md
│   └── contract-review.md
├── developer/           # 开发辅助
│   ├── code-review.md
│   ├── test-generate.md
│   └── api-design.md
└── general/             # 通用
    ├── brainstorm.md
    ├── translate-zh.md
    └── summarize.md
```

## 模板格式

每个 `.md` 文件包含 YAML frontmatter + 模板正文：

```markdown
---
name: shortage-analysis
description: 分析缺货原因并给出补货建议
category: supply-chain
tags: [缺货, 供应链, 补货]
author: gleanchwah-team
version: 0.1.0
---

你是一位资深供应链分析师。请根据以下数据分析缺货原因...

输入变量: {product}, {warehouse}, {days}
```

## 使用方式

```python
from gleanchwah.community import PromptGallery

gallery = PromptGallery()
prompt = gallery.load("shortage-analysis", product="电池组A", warehouse="广东仓", days=30)
```
