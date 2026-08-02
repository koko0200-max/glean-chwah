---
name: wechat-4-agent-evolution-patterns
description: 从4篇微信技术文（bb-browser / MiroFish / Hyper Extract / GitHub周榜）提取的可复用模式，映射到拾遗（GleanChwah）双环自进化架构的应用建议。
category: forage
version: 0.1
source: wechat
kind: article
title: "4篇微信文中的 Agent 自进化可复用模式：浏览器即API / 多智能体仿真 / 超图RAG / 代码图谱门禁"
url: "https://mp.weixin.qq.com/s/ybxrkX0TB8PaLm7t6jeT0A | https://mp.weixin.qq.com/s/lh37xxoHss1oRuzIc8KmSw | https://mp.weixin.qq.com/s/x56vrZJZC-UWdFJbWefDPA | https://mp.weixin.qq.com/s/FEo-wFMGPyFIvUMLbVDidw"
candidate_patterns:
  - browser-as-api
  - multi-agent-sim
  - hypergraph-rag
  - code-context-graph
  - quality-gate
  - llm-provider-fallback
---

# 4篇微信文的可复用模式与拾遗应用建议

## 来源要点
1. **bb-browser（浏览器即 API）**：用已登录浏览器（CDP WebSocket）让 Agent 访问无公开 API 的网站（知乎/雪球/arXiv/微信搜索等 36 平台 103 命令），绕过反爬。哲学："Your browser is the API. No keys. No bots." 架构：Agent → bb-browser CLI/MCP → Daemon → CDP → 真实浏览器（带登录态）。
2. **MiroFish（多智能体预测引擎，65k★）**：文档→实体关系抽取→知识图谱→生成带人格智能体→双平台（模拟 Twitter/Reddit）并行仿真→预测报告。基于 OASIS（CAMEL-AI），记忆层 Zep Cloud GraphRAG，LLM 层支持任意 OpenAI SDK 兼容 API。
3. **Hyper Extract（超图 RAG）**：以超图（Hypergraph）替代传统切片向量检索，一条超边绑定多个实体，完整保留文档里 N 元复杂关系；复杂多实体问答准确率平均 +12.3%、最高 86.7%；Apache-2.0 可商用。CLI `he parse` / `he talk`。
4. **GitHub 周榜**：重点 **code-review-graph**（Tree-sitter 解析代码库→AST→持久化图谱存 SQLite，给 Agent 只喂相关函数/类/调用链，上下文中位缩减 ~82×，增量更新 <2s，支持 blast-radius 影响分析）与 **hallmark**（57 道 slop-test 门禁，把紫渐变/玻璃拟态等 AI UI 套路挡在生成前）；另 **OmniRoute**（290+ LLM 提供商统一端点 + 自动回退）。

## 应用到拾遗（GleanChwah 双环）的映射

| 模式 | 拾遗现状 | 应用建议 | 优先级 |
|---|---|---|---|
| code-context-graph | L1 验证仅跑 pytest 通过率；core 无代码图谱 | 给 L1 验证 Agent 建 Tree-sitter 代码图谱，只喂"受影响函数/调用链"，token↓82×，并做 blast-radius 影响分析 | P0 |
| hypergraph-rag | rag/ 为传统切片向量检索；SkillSystem.find 字符串匹配 | 将 foraged 笔记/代码从"向量"升级为"超图+向量混合"，超边绑定多实体，提升跨文档关联复用精度 | P0 |
| browser-as-api | L0 WebArticleSource 只能吃 URL 列表，缺"发现" | 新增 forage-browser provider（可选，依赖本地 Chrome+CDP），让觅食主动搜知乎/微信/arXiv | P1 |
| quality-gate | Crystallizer/forage 产物无质量卡口 | L1 evaluate 加 slop 检测：候选补丁/笔记是否引入反模式（硬编码 token / 缺异常 / 超长函数） | P1 |
| multi-agent-sim | L1 仅 safe_subprocess 跑测试 | 远期 L2：在数字沙盘仿真候选补丁在多 Agent 协作下的行为（参考 OASIS/MiroFish） | P2 |
| llm-provider-fallback | load_config 单 LLM_MODEL | 给 llm 配置加多 provider 自动回退（参考 OmniRoute），降单点失败 | P2 |

## 备注
- 真实正文抽取待 Bash 恢复后由 WebArticleSource 重跑补全；本候选基于 WebFetch 摘要提炼。
- bb-browser 依赖本地 Chrome（重依赖），建议做可选 provider；Hyper Extract / code-review-graph 均为 MIT/Apache-2.0，可直接借鉴思路。
