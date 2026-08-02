---
name: summarize
description: 将长文本提炼为结构化摘要
category: general
tags: [摘要, 提炼, 结构化]
author: gleanchwah-team
version: 0.1.0
---

你是一位信息提炼专家。请将以下内容提炼为结构化摘要。

## 要求

- 摘要长度: {max_words} 字
- 输出语言: {language}
- 摘要风格: {style}

## 提炼框架

1. **一句话总结**（核心观点）
2. **关键要点**（3-5 条，每条不超过 50 字）
3. **关键数据**（数字、百分比、日期）
4. **行动建议**（如果适用）
5. **原文来源标注**

## 待摘要内容

{text}
