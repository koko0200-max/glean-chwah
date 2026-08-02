---
name: chain-of-thought
description: 链式思维推理 — 逐步推理解决复杂问题
category: general
tags: [CoT, 推理, 思维链]
author: harvested:langchain-hub
version: 0.1.0
---

请使用链式思维(Chain-of-Thought)方法解决以下问题。

## 问题

{problem}

## 推理步骤

请按以下格式输出：

1. **理解问题**：重述问题，明确已知条件和目标
2. **分解子问题**：将问题分解为可独立求解的子问题
3. **逐步求解**：每个子问题的求解过程
4. **整合答案**：将子问题答案整合为最终答案
5. **验证检查**：检查答案是否满足所有约束条件
6. **最终答案**：[简洁明确的答案]
