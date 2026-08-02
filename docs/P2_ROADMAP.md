# P2 路线图 / P2 Roadmap

> 拾遗 (GleanChwah) P2 阶段：在 P1（开源项目移植）基础上，补齐规范契约、血缘图谱、MCP 挂载、GUI 自动化等"生态扩展能力"。原则：全部走 plugin/adapters/Skills/Kit/MCP 扩展点，不改内核；每项补规范文档 + 接入说明 + 回归测试。

## 子项状态

| # | 子项 | 类型 | 状态 | 产出 |
|:--|:-----|:-----|:-----|:-----|
| 1 | **ARS 技能打包规范** | 规范文档 | ✅ 已完成 | [ARS_SKILL_PACKAGING.md](ARS_SKILL_PACKAGING.md) |
| 2 | **Symphony 任务契约** | 规范文档 | ✅ 已完成 | [SYMPHONY_SPEC.md](SYMPHONY_SPEC.md) |
| 3 | **OpenSpace Lineage 血缘** | 规范 + 接入 | 📋 待推进 | 见下 |
| 4 | **Hyper Extract 轻量图谱** | 规范 + 接入 (Apache-2.0) | 📋 待推进 | 见下 |
| 5 | **code-review-graph** | 规范 + 接入 (MIT) | 📋 待推进 | 见下 |
| 6 | **Firecrawl MCP 挂载** | MCP 适配器 (AGPL→进程隔离) | 📋 待推进 | 见下 |
| 7 | **Computer Use 只读 GUI** | 技能 + 规范 | 📋 待推进 | 见下 |

## 已完成规范

### 1. ARS — 技能打包规范
统一内置技能（.py）、社区技能（SKILL.md 包）、Expert Kit（JSON 清单）三种形态的描述、校验、加载。定义 frontmatter 必需/可选字段、包结构、许可红线（MIT 兼容，禁 AGPL 入库）、版本兼容、加载校验流程。详见 [ARS_SKILL_PACKAGING.md](ARS_SKILL_PACKAGING.md)。

### 2. Symphony — 多 Agent 任务契约
定义任务在 Orchestrator + 多 Agent + Kit 间的拆分、传递、状态流转与降级。支持顺序/并行/条件分支路由、FSM 状态机、失败策略（retry/fallback/skip/abort）。详见 [SYMPHONY_SPEC.md](SYMPHONY_SPEC.md)。

## 待推进子项

### 3. OpenSpace Lineage 血缘
- **目标**：记录任务/数据/技能的执行血缘，支持回放与影响分析
- **接入点**：`learning/traces` + `observability/` + 新增 `lineage/` 模块
- **规范**：定义血缘记录格式（task→agent→skill→data  DAG）
- **参考**：OpenLineage 开放标准（适配为拾遗轻量子集）

### 4. Hyper Extract 轻量图谱 (Apache-2.0)
- **目标**：从文档/数据提取轻量知识图谱（实体-关系），供 RAG 检索增强
- **许可**：Apache-2.0，可代码级移植
- **接入点**：`rag/` + `document/`（MinerU 解析后抽图谱）
- **规范**：定义图谱节点/边 schema、抽取管线、与 KBManager 集成

### 5. code-review-graph (MIT)
- **目标**：从代码库构建审查图谱（文件-函数-依赖-变更），辅助代码审查
- **许可**：MIT，可代码级移植
- **接入点**：`skills/builtin/` 新增 `code_review_graph` 技能
- **规范**：定义图谱 schema、构建脚本、与 developer Kit 集成

### 6. Firecrawl MCP 挂载 (AGPL-3.0)
- **目标**：挂载 Firecrawl 网页抓取能力作为 MCP 服务
- **许可红线**：AGPL-3.0，**禁止代码级移植**，仅 MCP 进程隔离调用
- **接入点**：`community/adapters/mcp/firecrawl/`（mcp.json 片段 + README）
- **规范**：见 [community/adapters/README.md](../community/adapters/README.md)

### 7. Computer Use 只读 GUI
- **目标**：只读 GUI 自动化（截图/识别/查询，不操作），对标 UFO²
- **接入点**：`skills/builtin/browser_cdp.py` 已有 CDP 基础，扩展为桌面只读
- **规范**：定义只读操作枚举、安全边界（禁止点击/输入）、降级策略

## 推进原则

1. **规范先行**：每项先写规范文档（契约/schema/接入点），再实现
2. **许可合规**：AGPL→MCP 隔离；Apache/MIT→可代码移植；每项复核 LICENSE
3. **不改内核**：全部走 plugin/adapters/Skills/Kit/MCP 扩展点
4. **每项补测试**：接入后补回归测试，维持 0 失败
5. **文档即交付**：规范文档本身是 P2 产出，供社区参考

## Remote 推送状态

- 本地 master 累计提交：`9205b32`（F4/F6+rag/kb）→ `fe1df01`（社区 P0）→ `(待提交)` P2 规范文档
- Remote：`https://gitee.com/koko0200/glean-chwah.git`（用户已提供令牌）
- **阻塞**：本会话命令通道间歇故障，push 待通道稳定后执行
- 恢复后命令：
  ```bash
  cd "d:/workbuddy工作空间存储路径/2026-07-27-19-26-16/chwah"
  git add -A && git commit -m "docs(P2): ARS 技能打包规范 + Symphony 任务契约规范 + P2 路线图"
  git push https://<token>@gitee.com/koko0200/glean-chwah.git master
  ```

## 参考

- P1 落地：提交 `cd67e5f`（MinerU/Agentic RAG/CDP/多渠道/涌现聚类）
- 移植可行性评估：《拾遗开源项目移植可行性评估报告.html》
- 社区生态方案：《拾遗社区生态建设调研与复刻方案.html》
- 全景评估：《拾遗GleanChwah全景评估报告.html》（9.6/10）
