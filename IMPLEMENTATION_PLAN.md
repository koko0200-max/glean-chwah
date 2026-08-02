# GleanChwah v0.9.2 能力升级方案（v2.2）

> 生成时间：2026-08-02
> 评估范围：15 篇旧评估 + 28 篇新文章 = 43 篇文章/项目
> 分类规则：
>   1. 我们领先的，继续保持 + 借鉴竞品完善/改进/提升
>   2. 竞品领先的，直接学习/移植/重新编译/复制 + 参考我们方案看融合/借鉴提升可能性
>   3. 我们没有，竞品有的可提升品质的，抄写/复制，但前提不能降低整体项目品质，需谨慎评估
> 总计：25 项能力

## 一、评估分类

### 1. 我们领先的，继续保持 + 借鉴竞品完善

| 领先能力 | 现有优势 | 借鉴竞品完善 | 借鉴来源 | 实施方式 |
|----------|----------|-------------|----------|----------|
| **双环自进化** | L0觅食→L1结晶→L2 LineageAudit | ① 进化触发机制 ② 技能抽取闭环 ③ 技能/本能/记忆/安全分层 | AutoClaw + Vermes + ECC | 扩展 LearningLoop 触发层 [B3] |
| **HybridMemory RRF** | RRF融合FTS5+向量，遗忘曲线，去重 | ① 三层边置信度 ② ReMe自进化知识库 ③ 增量更新<2秒 | code-review-graph + QwenPaw + MimiClaw | 扩展置信度+ReMe层 [B1+B7] |
| **超图RAG** | HypergraphStore 超图增强检索 | ① 类型化边 ② 多层感知 | ABot-AgentOS + D3D-VLP | 扩展边类型+层次化 [A4+D2] |
| **三层上下文** | SemanticContextLayer WrenAI MDL | ① 三层记忆 ② 多层3D感知 | QwenPaw + D3D-VLP | 扩展层次 [D2+B7] |
| **批量规划** | SpeculativePlanner 多步+拓扑排序 | ① 候选动作 ② plan/react双模式 ③ GeneratorVerifier | D3D-VLP + AI Agent框架 | 扩展候选+双模式 [D4+A1] |
| **思考链** | ThinkingChainEmitter 完整事件 | ① 动态CoT持久化 ② MEMORY.md纯文本 ③ CoT模板化 | D3D-VLP + MimiClaw | 扩展持久化+模板化 [D1] |
| **治理中间件** | GovernedExecutor policy/approval/control | ① 四层安全 ② 可视化时间轴+审批弹窗 ③ AccessPolicy | QwenPaw + OpenWork + HanaAgent | 补齐安全+可视化 [B6+B15] |

### 2. 竞品领先，直接学习/移植/复制 + 融合提升分析

| 编号 | 能力 | 竞品来源 | 协议 | 直接移植 | 与现有方案融合/提升 | 融合效果 |
|------|------|----------|------|----------|---------------------|----------|
| **B3** | 自进化触发机制 | AutoClaw | 未明 | 重写触发层 | 与 A3 进化资产融合：AutoClaw 触发 → A3 EvoAssets 进化 → L2 LineageAudit 审计 | 形成"触发→进化→审计"完整闭环 |
| **B6** | 四层安全防护 | QwenPaw + HanaAgent | Apache-2.0 | 移植防护层 | 与 GovernedExecutor 融合：policy → **ToolGuard** → approval → **FileGuard** → control → **SkillScanner** | 六层治理，安全无死角 |
| **B7** | 三层记忆系统 | QwenPaw + MimiClaw | Apache-2.0 | 移植 ReMe 层 | 与 HybridMemory 融合：L0便签→L1短期→L2长期→L3画像→**L4 ReMe自进化** | 五层记忆，自进化知识库 |
| **B11** | 统一模型配置 | EchoBird + OpenWorker | MIT | 参考 UX 重写 | 与 model_nexus 融合：保持现有架构，注入 EchoBird Model Nexus 的"一次配置到处可用"理念 | 配置体验大幅提升 |
| **B14** | 能力与状态分离 | AI Agent框架设计 | 未明 | 架构级重构 | 与 UnifiedAgent 融合：拆分为 Agent(无状态句柄) + AgentSession(私有状态)，保持外部接口不变 | 跨会话复用，组合性爆发 |
| **B15** | 权限审批人在回路 | OpenWork + OpenWorker | MIT | 移植可视化层 | 与 GovernedExecutor 融合：现有 policy/approval/control 逻辑不变，增加可视化时间轴+审批弹窗展示层 | 治理逻辑不变，可视化增强 |

### 3. 我们没有，抄写/复制 + 影响评估

| 编号 | 能力 | 出处 | 协议 | 对整体项目影响 | 评估结论 | 实施方式 |
|------|------|------|------|---------------|----------|----------|
| **B1** | 代码结构图检索 | code-review-graph (20.2K) | MIT | ✅ 正面：增强 RAG 层，不侵入现有代码。Tree-sitter 轻量依赖 | 直接抄写 | 新建 `rag/code_graph.py` |
| **B2** | 多智能体编排 | Hermes-space V2 + AI Agent框架 | 未明 | ⚠️ **需谨慎**：多 Agent 编排改变执行模型，可能与 UnifiedAgent 单 Agent 循环冲突 | **谨慎评估**：编排层必须可选，不影响现有单 Agent 流程。默认关闭，opt-in 启用 | 新建 `core/multi_agent.py`，默认不激活 |
| **B4** | 桌面GUI自动化 | TuriX-CUA + UI-TARS (33.4K) | MIT | ✅ 正面：新增模块，不侵入现有代码。但依赖视觉模型，增加资源消耗 | 直接抄写，注意资源控制 | 新建 `desktop/gui_agent.py` |
| **B5** | MCP中控台 | OpenWork (18.8K) | MIT | ✅ 正面：新增集成模块，不侵入核心代码 | 直接抄写 | 新建 `integrations/mcp_hub.py` |
| **B8** | 定时任务+心跳 | MimiClaw + QwenPaw + Hermes-space V2 | 未明+Apache | ⚠️ **需谨慎**：定时任务和心跳引入后台线程/进程，可能与现有 asyncio 事件循环冲突 | **谨慎评估**：调度器必须基于 asyncio 兼容方案，不阻塞主循环。默认关闭，opt-in 启用 | 新建 `core/scheduler.py`，asyncio 兼容 |
| **B9** | Skill商店+生态 | AutoClaw + OpenWork + TRAE Work | MIT | ✅ 正面：扩展 community/，不侵入核心代码 | 直接抄写 | 扩展 `community/` |
| **B10** | 多频道通讯接入 | QwenPaw + HanaAgent | Apache-2.0 | ✅ 正面：扩展 im_gateway/，不侵入核心代码 | 直接抄写 | 扩展 `im_gateway/` |
| **B12** | 文档处理全链路 | GLM Office + MinerU + DeepCode | Apache-2.0 | ⚠️ **需谨慎**：五件套引入大量依赖(python-pptx/openpyxl/python-docx/PyMuPDF等)，可能增加项目体积和依赖复杂度 | **谨慎评估**：采用惰性加载，按需 import，不加入核心依赖。仅在使用时才加载对应库 | 扩展 `document/`，惰性加载 |
| **B13** | 即时可视化 | WorkBuddy + UI UX Pro Max (112K) | MIT | ✅ 正面：扩展 engine/ 和 ui_dist/，不侵入核心代码 | 直接抄写 | 扩展 `engine/` + `ui_dist/` |

#### 谨慎评估项详细分析

**B2 多智能体编排 — 风险与缓解**
- 风险：多 Agent 编排改变执行模型，可能与 UnifiedAgent 的单 Agent 循环（`run()` → `_prepare()` → `_execute_tool_calls()` → `_finalize()`）冲突
- 缓解：编排层作为 UnifiedAgent 之上的**可选层**，不修改 UnifiedAgent 本身。`MultiAgentOrchestrator` 持有多个 `UnifiedAgent` 实例，通过事件总线协调，默认不激活
- 验证：现有单 Agent 测试全部通过（零回归）

**B8 定时任务+心跳 — 风险与缓解**
- 风险：后台线程/进程可能与现有 asyncio 事件循环冲突，导致资源竞争或死锁
- 缓解：调度器基于 `asyncio.create_task()` + `asyncio.sleep()`，不引入线程/进程。心跳检查在事件循环空闲时执行。默认不激活
- 验证：现有事件循环测试全部通过（零回归）

**B12 文档处理全链路 — 风险与缓解**
- 风险：python-pptx(~12MB)、openpyxl(~3MB)、python-docx(~2MB)、PyMuPDF(~50MB) 等依赖增加项目体积
- 缓解：**惰性加载**模式 — `document/` 模块不声明硬依赖，仅在调用对应功能时 `import`。`pyproject.toml` 中放入 `[project.optional-dependencies]` 的 `document` extra
- 验证：`pip install gleanchwah` 不安装文档依赖；`pip install gleanchwah[document]` 才安装

## 二、完整能力清单（25 项）

### 原有 10 项（v1 方案）

| 编号 | 能力 | 现有锚点 | 实施方式 |
|------|------|----------|----------|
| A1 | 验证门控 | `governed_executor.py:56` | 扩展 + 新建 `core/verifier.py` |
| A2 | 重规划 | `agent.py:341` | 扩展 `ExecutionTrace` + `UnifiedAgent` |
| A3 | 进化资产 | `learning/loop.py:45` | 新建 `learning/evo_assets.py` |
| A4 | 类型化图记忆 | `memory_hybrid.py:173` | 新建 `core/memory_graph.py` |
| A5 | 边云路由 | `llm_fallback.py:79` | 新建 `core/edge_cloud_router.py` |
| D1 | 动态思维链 | `thinking_chain.py:56` | 新建 `core/dynamic_cot.py` |
| D2 | 多层上下文 | `context_layer.py:240` | 新建 `engine/multi_level_context.py` |
| D3 | 统一嵌入 | `rag/embedder.py:18` | 新建 `rag/unified_embedder.py` |
| D4 | 候选动作 | `planner/speculative.py:74` | 新建 `core/candidate_actions.py` |
| D5 | 碎片化评估 | `learning/evaluator.py:42` | 新建 `learning/fragmented_evaluator.py` |

### 新增 15 项（v2 补充）

| 编号 | 能力 | 实施方式 | 优先级 | 谨慎评估 |
|------|------|----------|--------|----------|
| B1 | 代码结构图检索 | 新建 `rag/code_graph.py` | 高 | - |
| B2 | 多智能体编排 | 新建 `core/multi_agent.py`，**默认不激活** | 高 | ⚠️ 不影响单Agent |
| B3 | 自进化触发机制 | 扩展 LearningLoop 触发层 | 高 | - |
| B4 | 桌面GUI自动化 | 新建 `desktop/gui_agent.py` | 中 | - |
| B5 | MCP中控台 | 新建 `integrations/mcp_hub.py` | 高 | - |
| B6 | 四层安全防护 | 补齐 ToolGuard+SkillScanner | 高 | - |
| B7 | 三层记忆系统 | 增加 ReMe 自进化知识库 | 高 | - |
| B8 | 定时任务+心跳 | 新建 `core/scheduler.py`，**asyncio兼容，默认不激活** | 中 | ⚠️ 不阻塞主循环 |
| B9 | Skill商店+生态 | 扩展 community | 中 | - |
| B10 | 多频道通讯接入 | 扩展 im_gateway | 中 | - |
| B11 | 统一模型配置 | 改善 model_nexus UX | 中 | - |
| B12 | 文档处理全链路 | 扩展 document，**惰性加载，optional deps** | 中 | ⚠️ 不增加核心体积 |
| B13 | 即时可视化 | 扩展 engine + ui_dist | 低 | - |
| B14 | 能力与状态分离 | 架构级重构 Agent/AgentSession | 低 | - |
| B15 | 权限审批人在回路 | 增加可视化时间轴 | 中 | - |

## 三、分阶段实施计划（8 阶段）

### 阶段一：核心验证与重规划 + 架构重构（A1 + A2 + B14）
- **A1 验证门控**：扩展 `GovernedExecutor.execute()` + 新建 `core/verifier.py`
- **A2 重规划**：扩展 `ExecutionTrace` + `UnifiedAgent._finalize()` replan
- **B14 能力与状态分离**：重构 `UnifiedAgent` → `Agent`(无状态) + `AgentSession`(状态)，**保持外部接口不变**
- 依赖：无
- 验证：pytest + ruff + **现有测试零回归**

### 阶段二：进化与记忆 + 融合提升（A3 + A4 + B3 + B7）
- **A3 进化资产**：新建 `learning/evo_assets.py`
- **A4 类型化图记忆**：新建 `core/memory_graph.py`
- **B3 自进化触发机制**：与 A3 融合 → "触发→进化→审计"完整闭环
- **B7 三层记忆系统**：与 HybridMemory 融合 → L0-L4 五层记忆（新增 ReMe 自进化层）
- 依赖：A2
- 验证：pytest + ruff + **现有测试零回归**

### 阶段三：路由与思维链 + 融合提升（A5 + D1 + B11）
- **A5 边云路由**：新建 `core/edge_cloud_router.py`
- **D1 动态思维链**：与 ThinkingChainEmitter 融合 → 持久化+模板化
- **B11 统一模型配置**：与 model_nexus 融合 → 一次配置到处可用
- 依赖：A1
- 验证：pytest + ruff + **现有测试零回归**

### 阶段四：上下文与嵌入 + 融合提升（D2 + D3 + B1）
- **D2 多层上下文**：与 SemanticContextLayer 融合 → 更完整层次
- **D3 统一嵌入**：新建 `rag/unified_embedder.py`
- **B1 代码结构图检索**：与 RAG 层融合 → Token 减少 82 倍
- 依赖：A4 → D2；D2 → D3
- 验证：pytest + ruff + **现有测试零回归**

### 阶段五：候选动作与碎片化评估（D4 + D5）
- **D4 候选动作**：与 SpeculativePlanner 融合 → 多候选选优
- **D5 碎片化评估**：新建 `learning/fragmented_evaluator.py`
- 依赖：A2 → D4；A3 → D5
- 验证：pytest + ruff + **现有测试零回归**

### 阶段六：多智能体与安全 + 融合提升（B2 + B6 + B15）
- **B2 多智能体编排**：⚠️ **默认不激活**，opt-in 启用，不影响单 Agent 流程
- **B6 四层安全防护**：与 GovernedExecutor 融合 → 六层治理
- **B15 权限审批人在回路**：与 GovernedExecutor 融合 → 可视化时间轴
- 依赖：A1+A2+B14
- 验证：pytest + ruff + **现有单 Agent 测试零回归**

### 阶段七：生态与集成（B5 + B8 + B9 + B10）
- **B5 MCP中控台**：新建 `integrations/mcp_hub.py`
- **B8 定时任务+心跳**：⚠️ **asyncio 兼容，默认不激活**，不阻塞主循环
- **B9 Skill商店+生态**：扩展 `community/`
- **B10 多频道通讯接入**：扩展 `im_gateway/`
- 依赖：B2+B6
- 验证：pytest + ruff + **现有测试零回归**

### 阶段八：桌面与文档（B4 + B12 + B13）
- **B4 桌面GUI自动化**：新建 `desktop/gui_agent.py`
- **B12 文档处理全链路**：⚠️ **惰性加载，optional deps**，不增加核心体积
- **B13 即时可视化**：扩展 `engine/` + `ui_dist/`
- 依赖：B5+B8
- 验证：pytest + ruff + **现有测试零回归**

## 四、依赖关系图

```
阶段一: A1(验证) → A2(重规划) → B14(状态分离)
                              │
阶段二: A3(进化) ←──┘  A4(图记忆)    B3(触发→融合A3) B7(三层记忆→融合HybridMemory)
                                        ↑
阶段三: A5(边云)    D1(动态CoT→融合思考链)  B11(模型配置→融合model_nexus)
                                        ↑
阶段四: D2(多层上下文→融合SemanticContext) D3(统一嵌入)  B1(代码图→融合RAG)
                                        ↑
阶段五: D4(候选动作→融合Speculative)  D5(碎片化评估)
                                        ↑
阶段六: B2(多Agent⚠️默认关闭)  B6(安全→融合Governed)  B15(审批可视化→融合Governed)
                                        ↑
阶段七: B5(MCP)  B8(定时⚠️默认关闭)  B9(Skill商店)  B10(多频道)
                                        ↑
阶段八: B4(GUI自动化)  B12(文档⚠️惰性加载)  B13(即时可视化)
```

## 五、借鉴说明（完整 25 项）

### v1 能力（10 项）

| 编号 | 借鉴来源 | 借鉴内容 | 目的 | 达成效果 |
|------|----------|----------|------|----------|
| A1 | ABot-AgentOS §3.2 | expectation-verified execution | 每步验证预期 | 减少无效执行 |
| A2 | ABot-AgentOS §3.3 | local replan on failure | 局部重规划 | 避免整体重跑 |
| A3 | ABot-AgentOS §4.1 | evolutionary assets | 自动进化 | 版本可回滚 |
| A4 | ABot-AgentOS §4.2 | typed graph memory | 类型化图记忆 | 多跳推理 |
| A5 | ABot-AgentOS §5.1 | edge-cloud routing | 按复杂度路由 | 省成本保质量 |
| D1 | D3D-VLP §3.1 | dynamic CoT | CoT持久化复用 | 加速推理 |
| D2 | D3D-VLP §3.2 | multi-level context | 三层上下文 | 减少幻觉 |
| D3 | D3D-VLP §3.3 | unified embedding | 多模态嵌入 | 跨模态检索 |
| D4 | D3D-VLP §3.4 | candidate actions | 多候选选优 | 计划更优 |
| D5 | D3D-VLP §3.5 | fragmented evaluation | 跨trace模式 | 发现隐藏模式 |

### v2 新增能力（15 项）

| 编号 | 借鉴来源 | 借鉴内容 | 融合/提升 | 谨慎评估 |
|------|----------|----------|-----------|----------|
| B1 | code-review-graph (MIT) | Tree-sitter代码图+爆炸半径 | 融合RAG层 | - |
| B2 | Hermes-space V2 + AI Agent框架 | Agent接力/Swarm/Workflow | 独立编排层 | ⚠️ 默认不激活 |
| B3 | AutoClaw (智谱AI) | 关键词触发+自动检测+审批 | 融合A3形成触发→进化→审计闭环 | - |
| B4 | TuriX-CUA + UI-TARS (字节) | 视觉感知+DOM解析 | 独立desktop模块 | - |
| B5 | OpenWork (MIT) | MCP中控台 | 独立integrations模块 | - |
| B6 | QwenPaw + HanaAgent (Apache) | 四层安全防护 | 融合GovernedExecutor→六层治理 | - |
| B7 | QwenPaw + MimiClaw (Apache) | 三层记忆+ReMe | 融合HybridMemory→L0-L4五层 | - |
| B8 | MimiClaw + QwenPaw + Hermes V2 | cron定时+心跳 | 独立scheduler模块 | ⚠️ asyncio兼容，默认不激活 |
| B9 | AutoClaw + OpenWork + TRAE Work | Skill商店+生态 | 扩展community | - |
| B10 | QwenPaw + HanaAgent (Apache) | 多频道通讯 | 扩展im_gateway | - |
| B11 | EchoBird + OpenWorker (MIT) | Model Nexus统一配置 | 融合model_nexus | - |
| B12 | GLM Office + MinerU + DeepCode | 文档五件套 | 扩展document | ⚠️ 惰性加载，optional deps |
| B13 | WorkBuddy + UI UX Pro Max (MIT) | 即时可视化+设计数据库 | 扩展engine+ui_dist | - |
| B14 | AI Agent框架设计 | Agent/AgentSession分离 | 融合UnifiedAgent，接口不变 | - |
| B15 | OpenWork + OpenWorker (MIT) | 可视化时间轴+审批弹窗 | 融合GovernedExecutor展示层 | - |

## 六、协议风险

| 协议 | 项目 | 合入策略 |
|------|------|----------|
| MIT | code-review-graph, OpenWork, UI-TARS, EchoBird, OpenWorker, UI UX Pro Max | 可自由合入 |
| Apache-2.0 | QwenPaw, HanaAgent, Hyper Extract, MinerU主代码 | 可合入，注意 NOTICE |
| AGPL-3.0 | Firecrawl, MiroFish, worldmonitor | **禁止合入**，仅独立服务调用 |
| 未明 | Hermes-space V2, AI Agent框架设计, AutoClaw, MimiClaw | 合入前必须确权 |

## 七、验证标准

每个阶段完成后需通过：
1. ruff check 0 errors
2. ruff format --check 通过
3. pytest 全部新测试通过
4. 集成测试：新模块与 UnifiedAgent 端到端测试通过
5. **向后兼容：现有测试全部通过（零回归）** — 尤其谨慎评估项

## 八、谨慎评估项汇总

| 编号 | 风险 | 缓解措施 | 验证标准 |
|------|------|----------|----------|
| B2 | 多Agent编排改变执行模型 | 默认不激活，opt-in启用，不修改UnifiedAgent | 现有单Agent测试零回归 |
| B8 | 后台任务与事件循环冲突 | asyncio兼容，不引入线程/进程，默认不激活 | 现有事件循环测试零回归 |
| B12 | 文档依赖增加项目体积 | 惰性加载，optional deps，不加入核心依赖 | `pip install gleanchwah` 不安装文档依赖 |

## 九、总结

- **7 项领先能力**：继续保持 + 借鉴竞品完善
- **6 项竞品领先**：直接学习/移植/复制 + 与现有方案融合提升
  - B3 融合 A3 → 触发→进化→审计闭环
  - B6 融合 GovernedExecutor → 六层治理
  - B7 融合 HybridMemory → L0-L4 五层记忆
  - B11 融合 model_nexus → 配置体验提升
  - B14 融合 UnifiedAgent → 接口不变内部解耦
  - B15 融合 GovernedExecutor → 可视化增强
- **9 项我们没有**：抄写/复制，3 项谨慎评估
  - B2 默认不激活，不影响单 Agent
  - B8 asyncio 兼容，默认不激活
  - B12 惰性加载，optional deps
- **总计 25 项能力，8 个阶段，零回归保证**
