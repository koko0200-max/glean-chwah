---
name: forage-wechat-openai-symphony-24-000-star-ai
description: Foraged from wechat — candidate pattern for GleanChwah
category: forage
version: 0.1.0
source: wechat
kind: article
title: OpenAI 开源 Symphony：24,000+ Star，让 AI 自己接活、自己干、自己交差
source_url: https://mp.weixin.qq.com/s/mCvQAOoWwtMNVhfxlHxsAQ
language: zh
foraged_at: 20260727T005120Z
candidate_patterns: retry,lock,skill,rag,复用
---

# forage-wechat-openai-symphony-24-000-star-ai

> Source: [OpenAI 开源 Symphony：24,000+ Star，让 AI 自己接活、自己干、自己交差](https://mp.weixin.qq.com/s/mCvQAOoWwtMNVhfxlHxsAQ) · `wechat` / `article`

## Snippet (truncated)
```
OpenAI 开源 Symphony：24,000+ Star，让 AI 自己接活、自己干、自己交差
原创新世界圆圆圆新世界圆圆圆赛博虾酱

在小说阅读器读本章

去阅读

在小说阅读器中沉浸阅读

GitHub: https://github.com/openai/symphony
Stars: 24,531 ⭐ | Forks: 2,420
开发者：OpenAI 官方
演示视频：https://player.vimeo.com/video/1186371009
一句话介绍
OpenAI 开源的 Agent 编排引擎——Symphony 监控你的 Linear board，看到新任务就自动拉起 Codex Agent 去干，干完出 PR、跑 CI、录 Walkthrough 视频证明工作完成，然后等你点 merge。工程师不再 supervise Agent——工程师 manage work。

先看一个真实的工作流
假设你的工程团队用 Linear 管任务。周一早上的 board 长这样：Todo:
LIB-103  实现退款接口
LIB-104  修复用户列表分页 bug
LIB-105  重构验证码服务

In Progress:
（空）
你启动 Symphony。
它开始扫 board。看到 Todo 里有三个任务。按优先级排序。按并发上限选择。LIB-103 先被分配。
接下来是这样的：

1. Symphony 给 LIB-103 创建独立的 workspace 目录

2. 在这个目录里拉起一个 Codex Agent（用 Codex App Server 模式）

3. 把仓库的WORKFLOW.mdprompt 喂给 Agent

4. Agent 开始干活——读代码、写代码、跑测试

5. Agent 做好后，commit → push → open PR

6. Agent 把 CI 状态、PR review 反馈、代码复杂度分析打包成 proof of work

7. 如果一切通过，Agent 安全 land PR

8. Symphony 去接下一个任务——LIB-104
工程师在这个过程中做了什么？看了结果，点了 merge。
没有 "先开 terminal、找对目录、读 issue、给 Agent 描述需求、盯着 Agent 别跑偏、检查结果、手动 push"。
这就是 Symphony 的核心思想：不是你管理 Agent，是 Agent 管理任务。
Harness Engineering——OpenAI 提出的新概念
Symphony 不是孤立出现的。它基于 OpenAI 在 2026 年初提出的一个概念：Harness Engineering（编排工程）。
概念链路是这样的：

1.Vibe Coding（2024-2025）：一个人 + AI，用自然语言写代码

2.Agent Engineering（2025-2026）：定义 Agent、Skills、Commands、MCP，让 Agent 有纪律地干活

3.Harness Engineering（2026+）：Agent 已经够强了。下一步不是造更好的 Agent，是让一群 Agent 自动分配、自动执行、自动交付
Vibe Coding 解决的是"能不能写"。Agent Engineering 解决的是"会不会写好"。Harness Engineering 解决的是"能不能别老盯着它写"。
Symphony 是 Harness Engineering 的第一个官方开源实现。
Symphony 不是一个工具——是一个规范
和其他 Agent 编排项目（Ruflo、Agent View）不同，Symphony 的核心不是代码，是一个语言无关的规范文档：SPEC.md。
里面的结构像 RFC 一样——用 MUST、SHOULD、RECOMMENDED 定义每个组件的行为边界。全篇划分了 6 个抽象层：

层
功能
例子
Policy Layer
定义 Agent 行为WORKFLOW.md
prompt
Configuration Layer
运行时配置
poll interval、并发上限
Coordination Layer
编排调度
扫描 issue → 分配 → 重试
Execution Layer
隔离执行
workspace + Agent 子进程
Integration Layer
外部接入
Linear API 适配器
Observability Layer
监控可见
日志 + dashboard + API
这意味着两件事：

1.你可以用任何语言实现一个 Symphony。Python、Go、Rust、TypeS
```

## 📌 Candidate reusable patterns
- retry
- lock
- skill
- rag
- 复用

## 💡 Potential application to GleanChwah
<!-- To be synthesized by L1 (distillation). Leave notes here. -->
-
