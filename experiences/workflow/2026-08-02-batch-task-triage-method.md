---
id: 2026-08-02-batch-task-triage-method
title: 批量多任务的优先排序与分批执行方法
category: workflow
nature: methodology
created_at: 2026-08-02T01:34:00
updated_at: 2026-08-02T01:34:00
tags: [task-management, prioritization, batch-execution, quality-gate]
keywords: [task-triage, priority-tiers, exploration-first, test-driven, regression-check]
problem_patterns: [大量相似任务堆积导致质量下降或上下文失控]
source_sessions: [unknown]
project: gleanchwah
severity: high
quality_score: 82
hit_count: 0
last_hit_at: null
low_quality_hit_count: 0
tier: A
related_experiences: []
---

# 批量多任务的优先排序与分批执行方法

## Scenario

用户在一次会话中提出 10+ 个不同优先级的项目改造任务（标记为 A/B/C 类），其中混合了：

- 紧急但工作量小的（修 bug）
- 重要但工作量大的（架构改造）
- 不紧急但价值高的（新功能）
- 启发性的（文档/对比表）

如果按顺序逐个实现，会出现：(a) 上下文膨胀导致后续任务草率；(b) 紧急任务被淹没；(c) 没有明确收尾节点。

## Key Signals

- 用户一次性给出超过 5 个独立任务
- 任务之间没有强依赖关系
- 用户给出"先出方案再考虑执行"的指示（暗示希望分阶段确认）
- 任务跨越多个领域（前端/后端/文档/DevOps）

## Essence

**三层分批 + 四步固定流水线**：

**三层分类**（按价值/成本矩阵）：
- **Tier 1**：高价值 + 中低成本 → 立即实施
- **Tier 2**：高价值 + 高成本 → 中期规划
- **Tier 3**：启发/实验性 → 长期探索

**四步固定流水线**（每个任务都走）：
1. **探索（Explore）**：用 `Task tool` 派 sub-agent 探索现状，5 分钟内拿到结构化报告
2. **实现（Implement）**：基于报告直接落代码，不做二次探索
3. **测试（Test）**：每个新模块至少 1 个单元测试；公共 API 必有完整覆盖
4. **验证（Verify）**：每完成 3-4 个任务，跑一次 `ruff check + pytest` 回归

## Approach

**Step 1：先做全局分类再动手**

拿到任务列表后，先做分类（不实现）：

```
T1 立即做   : B5/B6/B7（基础设施）
T2 中等优先 : B15/B13/B4/C12（核心能力增强）
T3 最后做   : C20/A1/C1（文档/对比表）
```

将分类结果以表格形式呈现给用户确认（如有疑问），避免做错优先级。

**Step 2：探索与实现分离**

每个任务先用 Task 工具派 explore sub-agent 做结构化探索，明确返回"文件路径:行号 + 关键代码片段 + 候选修改点"。基于报告直接落代码，不再二次探索。

**Step 3：测试与 lint 串联**

每个新模块配套测试，并在完成一组任务后跑：

```bash
ruff check <changed_files>
ruff format <changed_files>
python -m pytest <changed_files>_tests --tb=short -q
```

测试失败立即修复，不积压。

**Step 4：每 3-4 任务跑一次全量回归**

```bash
python -m pytest gleanchwah/tests/test_<modified_modules> --tb=short -q
```

防止单个任务引入的回归未被发现。

## Faster Next Time

- **不要按用户给的顺序执行**：用户给的顺序通常是叙事顺序（如按计划文件中的编号），未必是执行最优顺序。按价值/成本重排。
- **探索任务用 Task 工具**：直接 Read/Grep 会耗尽主 agent 上下文，sub-agent 返回精炼报告更高效。
- **测试与代码同 PR**：不要写完所有代码再补测试 — 写完一个就测试一个，失败立即定位。
- **建立 TODO 锚点**：用 `todowrite` 维护任务列表，每完成一个标记 `completed`，避免遗忘。
- **收尾要明确**：完成所有任务后必须跑一次全量测试 + 输出"完成总结"表格，让用户知道具体交付了什么。

## Applicability Boundaries

**适用**：
- 单次会话内 ≥5 个独立任务
- 任务边界清晰、可独立交付
- 用户明示或暗示分阶段（如"先出方案再考虑执行"）

**不适用**：
- 任务之间强依赖（必须串行）
- 单一大型任务拆分为子任务（用任务分解而非本方法）
- 用户希望一次性快速产出（不要求严格质量门禁）

## Evidence or Examples

**本次会话 10 个任务执行结果**：

| 顺序 | 任务 | Tier | 工作量 | 验证 |
|------|------|------|--------|------|
| 1 | B5 技能包管理器 CLI | T1 | 450 行代码 + 15 测试 | ✅ 15 passed |
| 2 | B6 一键安装脚本 | T1 | 280 行 PowerShell + Bash | ✅ 语法 OK |
| 3 | B7 Docker 生产部署 | T1 | 175 行 YAML + 60 行 nginx | ✅ YAML OK |
| 4 | B15 Model Nexus | T1 | 350 行代码 + 14 测试 | ✅ 14 passed |
| 5 | B13 文件式记忆 | T1 | 280 行代码 + 12 测试 | ✅ 12 passed |
| 6 | B4 Skills 自动发现 | T2 | 180 行代码 + 8 测试 | ✅ 8 passed |
| 7 | C12 Onboarding 引导 | T2 | 320 行 HTML + API | ✅ |
| 8 | C20 国内免费大模型 | T3 | 130 行脚本 + .env 文档 | ✅ |
| 9 | A1 README 对比表 | T3 | 14 行 Markdown | ✅ |
| 10 | C1 VitePress 文档 | T3 | 5 个 MD 页面 | ✅ |

**最终验证**：76 个相关测试全部通过，ruff check 零错误。

**踩坑案例**：最初把 `skill_manager.py` 放在 `gleanchwah/cli/` 下，因命名冲突导致导入失败。立即识别问题并移动到 `gleanchwah/skills/manager.py`。