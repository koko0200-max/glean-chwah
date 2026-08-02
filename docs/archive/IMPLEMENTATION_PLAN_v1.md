# GleanChwah v0.9.2 能力升级方案（v1）

> 生成时间：2026-08-02
> 状态：暂时保存，待补充 20 篇文章评估后更新为 v2

## 一、能力清单与缺口分析

| 编号 | 能力 | 出处 | 现有锚点 | 缺口 | 实施方式 |
|------|------|------|----------|------|----------|
| **A1** | 验证门控 | ABot §3.2 | `governed_executor.py:56` | `execute()` 无 expectation 参数 | 扩展 + 新建 `core/verifier.py` |
| **A2** | 重规划 | ABot §3.3 | `agent.py:341` `_finalize` | 无 replan 逻辑 | 扩展 `ExecutionTrace` + `UnifiedAgent` |
| **A3** | 进化资产 | ABot §4.1 | `learning/loop.py:45` | 仅 crystallize，无 evo-assets | 新建 `learning/evo_assets.py` |
| **A4** | 类型化图记忆 | ABot §4.2 | `memory_hybrid.py:173` + `hypergraph.py:74` | 扁平记忆，KG 偏可视化 | 新建 `core/memory_graph.py` |
| **A5** | 边云路由 | ABot §5.1 | `llm_fallback.py:79` `LLMRouter` | 有 fallback 无 role routing | 新建 `core/edge_cloud_router.py` |
| **D1** | 动态思维链 | D3D-VLP §3.1 | `thinking_chain.py:56` | 事件不持久化，不参与决策 | 新建 `core/dynamic_cot.py` |
| **D2** | 多层上下文 | D3D-VLP §3.2 | `context_layer.py:240` | 偏 SQL，缺通用三层 | 新建 `engine/multi_level_context.py` |
| **D3** | 统一嵌入 | D3D-VLP §3.3 | `rag/embedder.py:18` | 仅文本，无多模态 | 新建 `rag/unified_embedder.py` |
| **D4** | 候选动作 | D3D-VLP §3.4 | `planner/speculative.py:74` | 单计划，无候选 | 新建 `core/candidate_actions.py` |
| **D5** | 碎片化评估 | D3D-VLP §3.5 | `learning/evaluator.py:42` | 单 trace 评估 | 新建 `learning/fragmented_evaluator.py` |

## 二、依赖关系图

```
阶段一: A1(验证门控) ──→ A2(重规划)
                          │
阶段二: A3(进化资产) ←──┘  A4(图记忆) ←── D3(统一嵌入)
                                        ↑
阶段三: A5(边云路由)    D1(动态CoT) ←── A1
                                        ↑
阶段四: D2(多层上下文) ←── A4          D3(统一嵌入) ←── D2
                                        ↑
阶段五: D4(候选动作) ←── A2           D5(碎片化评估) ←── A3
```

## 三、分阶段实施计划

### 阶段一：核心验证与重规划（A1 + A2）

**A1 验证门控**
- 扩展 `governed_executor.py:56` `execute()` 增加 `expectation: Callable | None` 参数
- 新建 `core/verifier.py`：`Verifier` 类，支持多种验证策略（LLM 判定、正则匹配、自定义 callable）
- 验证失败返回 `ToolCall.error = "verification_failed:..."`，触发 A2 replan
- 测试：`tests/test_verifier.py`（≥10 用例）

**A2 重规划**
- 扩展 `types.py:97` `ExecutionTrace` 新增字段：`replan_count: int = 0`、`replan_reasons: list[str]`、`expectations: dict[str, Any]`
- 扩展 `agent.py:341` `_finalize()`：检测 `verification_failed` → 调用 `SpeculativePlanner.plan()` 局部 replan → 重试（上限 `max_replans=2`）
- 验证标准：`ExecutionTrace.replan_count` 正确递增，replan 后 trace 包含原始 + 重规划步骤
- 测试：`tests/test_replan.py`（≥8 用例）

**依赖**：无（基础阶段）
**验证**：`pytest tests/test_verifier.py tests/test_replan.py` + ruff check

### 阶段二：进化与记忆（A3 + A4）

**A3 进化资产**
- 新建 `learning/evo_assets.py`：`EvoAssetManager` 管理可进化资产（技能/提示词/配置）
- 资产版本化：每次进化生成新版本，保留历史可回滚
- 进化触发：`LearningLoop.evaluate()` 产出 `skill_refine` 信号时调用 `EvoAssetManager.evolve()`
- 扩展 `learning/loop.py:45`：在 crystallize 后调用 evo-assets
- 测试：`tests/test_evo_assets.py`（≥10 用例）

**A4 类型化图记忆**
- 新建 `core/memory_graph.py`：`MemoryGraph` 基于 `HypergraphStore` 扩展
- 节点类型：`entity`、`event`、`fact`、`skill`、`pattern`
- 边类型：`causes`、`correlates`、`preceded_by`、`refines`
- 多跳查询：`graph.query(start, hops=2, edge_types=[...])`
- 与 `HybridMemory` 集成：`ingest()` 时自动提取实体并建图
- 测试：`tests/test_memory_graph.py`（≥12 用例）

**依赖**：A2（replan 信号触发进化）
**验证**：`pytest tests/test_evo_assets.py tests/test_memory_graph.py` + ruff check

### 阶段三：路由与思维链（A5 + D1）

**A5 边云路由**
- 新建 `core/edge_cloud_router.py`：`EdgeCloudRouter` 继承 `LLMRouter`
- 角色判定：简单任务（单轮、短 prompt）→ 边缘模型；复杂任务（多步、长 prompt）→ 云端模型
- 置信度路由：可选 LLM 判定任务复杂度
- 与 `UnifiedAgent` 集成：替换 `model_factory` 为 `EdgeCloudRouter`
- 测试：`tests/test_edge_cloud_router.py`（≥8 用例）

**D1 动态思维链**
- 新建 `core/dynamic_cot.py`：`DynamicCoT` 持久化思考链
- 复用 `ThinkingChainEmitter` 事件，增加持久化层（SQLite/JSON）
- CoT 检索：新任务时检索相似历史 CoT，作为 few-shot 注入 prompt
- CoT 模板化：高频 CoT 模式自动提取为可复用模板
- 测试：`tests/test_dynamic_cot.py`（≥10 用例）

**依赖**：A1（验证门控触发 CoT 记录）
**验证**：`pytest tests/test_edge_cloud_router.py tests/test_dynamic_cot.py` + ruff check

### 阶段四：上下文与嵌入（D2 + D3）

**D2 多层上下文**
- 新建 `engine/multi_level_context.py`：`MultiLevelContext` 三层上下文
  - 任务级：当前任务的即时上下文
  - 会话级：跨轮次的累积上下文
  - 领域级：从 `MemoryGraph` + `SemanticContextLayer` 提取的领域知识
- 自动组装：`context.assemble(query)` → 按相关性排序合并三层
- 与 `UnifiedAgent._prepare()` 集成
- 测试：`tests/test_multi_level_context.py`（≥10 用例）

**D3 统一嵌入**
- 新建 `rag/unified_embedder.py`：`UnifiedEmbedder` 多模态嵌入
  - 文本：复用 `Embedder`
  - 图像：可选 CLIP / API 嵌入
  - 表格：结构化序列化 → 文本嵌入
  - 代码：AST + 文本联合嵌入
- 统一接口：`embed(item: Any, modality: str) -> list[float]`
- 跨模态相似度：共享嵌入空间
- 测试：`tests/test_unified_embedder.py`（≥8 用例）

**依赖**：A4（图记忆提供实体）→ D2；D2 → D3
**验证**：`pytest tests/test_multi_level_context.py tests/test_unified_embedder.py` + ruff check

### 阶段五：候选动作与碎片化评估（D4 + D5）

**D4 候选动作**
- 新建 `core/candidate_actions.py`：`CandidateActionGenerator`
- 扩展 `SpeculativePlanner`：`plan()` 生成 N 个候选计划（而非 1 个）
- 候选评估：用 `Evaluator` + `DynamicCoT` 历史成功率排序候选
- 选择策略：top-1 / 投票 / LLM 判定
- 与 A2 replan 集成：replan 时生成候选，选优后执行
- 测试：`tests/test_candidate_actions.py`（≥10 用例）

**D5 碎片化评估**
- 新建 `learning/fragmented_evaluator.py`：`FragmentedEvaluator`
- 跨 trace 模式识别：滑动窗口内多个 trace 的共同模式
- 碎片提取：从多个 trace 中提取可复用的"碎片"（部分工具链）
- 与 `LearningLoop` 集成：定期批量评估，产出 `new_skill` / `skill_refine` 信号
- 与 `EvoAssetManager` 集成：碎片化评估结果驱动资产进化
- 测试：`tests/test_fragmented_evaluator.py`（≥10 用例）

**依赖**：A2（replan）→ D4；A3（evo-assets）→ D5
**验证**：`pytest tests/test_candidate_actions.py tests/test_fragmented_evaluator.py` + ruff check

## 四、借鉴说明

| 能力 | 借鉴来源 | 借鉴内容 | 目的 | 达成效果 |
|------|----------|----------|------|----------|
| A1 | ABot-AgentOS §3.2 | expectation-verified execution | 每步执行前验证预期 | 减少无效执行，及早发现错误 |
| A2 | ABot-AgentOS §3.3 | local replan on failure | 失败时局部重规划 | 避免整体重跑，降低成本 |
| A3 | ABot-AgentOS §4.1 | evolutionary assets | 技能/提示词自动进化 | 资产随使用优化，版本可回滚 |
| A4 | ABot-AgentOS §4.2 | typed graph memory | 类型化图存储记忆 | 支持多跳推理，保留关联 |
| A5 | ABot-AgentOS §5.1 | edge-cloud routing | 按任务复杂度路由模型 | 简单任务省成本，复杂任务保质量 |
| D1 | D3D-VLP §3.1 | dynamic chain-of-thought | CoT 持久化与复用 | 相似任务加速推理 |
| D2 | D3D-VLP §3.2 | multi-level context | 三层上下文自动组装 | 上下文更完整，减少幻觉 |
| D3 | D3D-VLP §3.3 | unified embedding | 多模态统一嵌入 | 跨模态检索成为可能 |
| D4 | D3D-VLP §3.4 | candidate action generation | 多候选计划选优 | 计划质量更高 |
| D5 | D3D-VLP §3.5 | fragmented evaluation | 跨 trace 模式识别 | 发现隐藏模式，驱动进化 |

## 五、验证标准

每个阶段完成后需通过：
1. **ruff check** 0 errors
2. **ruff format --check** 通过
3. **pytest** 全部新测试通过
4. **集成测试**：新模块与现有 `UnifiedAgent` 端到端测试通过
5. **向后兼容**：现有测试全部通过（零回归）

## 六、待补充

- [ ] 基于 20 篇文章的全面评估，检查是否有遗漏的能力
- [ ] 更新为 v2 方案