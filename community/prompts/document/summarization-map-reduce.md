---
name: summarization-map-reduce
description: Map-Reduce 摘要 — 长文本分块摘要再合并
category: document
tags: [摘要, Map-Reduce, 长文本]
author: harvested:langchain-hub
version: 0.1.0
---

请使用 Map-Reduce 方法对长文本进行摘要。

## Map 阶段

将文本分为以下 {chunk_count} 个块，每块生成独立摘要：

{chunks}

每块摘要要求：
- 50-100 字
- 保留关键数据和结论
- 标注块编号

## Reduce 阶段

将所有块摘要合并为最终摘要：
- 总长度: {max_words} 字
- 结构化输出（要点列表）
- 去重和整合
- 保留跨块的关键关联
