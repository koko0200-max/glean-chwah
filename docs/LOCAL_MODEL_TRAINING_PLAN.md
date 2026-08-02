# GleanChwah 本地小模型自托管训练 — 执行方案

> 目标：以零/低 token 成本，建立「本地小模型（学生）+ 云端强模型（教师）+ GleanChwah 框架」的混合自托管训练飞轮，支撑多行业全场景真实数据测试。
> 配套架构图见 `panorama_report.html` 与对话中的「混合自托管训练飞轮」图示。
> 状态：Phase 0.1 已完成，Phase 0.2 起需本机安装 Ollama。

---

## 0. 目标与边界

| 项 | 说明 |
|---|---|
| **目标** | 本地小模型承接廉价高频推理（路由/分类/场景模拟/自评），云端强模型只做高价值推理，形成数据飞轮，大幅节省 API token，并为「多行业全场景真实测试」提供冷启动数据 |
| **不做什么** | 不从零训练大模型；开源模型仅用于「合成数据 + 蒸馏学生」 |
| **硬前提** | 合成数据 ≠ 真实数据；全行业真实验收最终必须靠真实样本校准（每行业数十条即可） |
| **已验证地基** | `ModelFactory` 原生支持 `ollama` provider；`learning/` 已有 `self_tuner / synthesizer / reflector / loop / ledger_*` 自训练骨架；内置 `local` provider（llama.cpp @ `127.0.0.1:8399/v1`）已预留本地评分子模型位 |

---

## 1. 当前已完成（Phase 0.1）

- `scripts/bootstrap_local_model.py`（新增）：检测 Ollama → 后台拉起 `ollama serve` → 确保模型 → 经 `ModelFactory` 或直接 HTTP 向 OpenAI 兼容端点冒烟 → 报告零 token 成本。stdlib-only，框架重依赖缺失也能跑。
- `gleanchwah/core/models.py` 修复：`DEFAULT_BASE_URLS["ollama"]` 由 `http://localhost:11434` 改为 `http://localhost:11434/v1`（原值缺 `/v1` 导致内置 ollama provider 实际打到 404，跑不通）。
- 探针 `--check` 已验证：正确识别「本机未装 Ollama」并给出安装指引，零改动零联网。

> ⚠️ 两处改动（脚本 + models.py）目前**均未提交**，待用户确认后入库。

---

## 2. 阶段总览

| 阶段 | 目标 | 主要交付 | 依赖 | 预估 | 验收标准 |
|---|---|---|---|---|---|
| **0.2 本地模型接入** | 端到端验证零 token 本地推理 | Ollama 安装+模型+冒烟通过 | 本机网络/磁盘 | 0.5 天 | `ModelFactory.ollama` 返回有效回复，无需 API key |
| **1 场景生成器** | 多行业场景冷启动数据 | `gen_scenarios.py` + 结构化场景集 | Phase 0.2 | 1–2 天 | ≥8 行业 × ≥10 场景，schema 校验通过 |
| **2 自模拟循环** | 数据飞轮跑通 | `self_sim_loop.py` + ledger 累积 | Phase 1 + ledger/learning | 2–3 天 | 循环可跑 N 轮，ledger 有分布，BLOCKED/误伤稳定 |
| **3 模型微调** | 学生模型变强（可选/后期） | `finetune_qlora.py` + 微调权重 | Phase 2 + GPU | 按需 | 评测集上学生模型优于基线 |

---

## 3. 各阶段详细执行

### Phase 0.2 — 本地模型接入（端到端冒烟）

**步骤**
1. 安装 Ollama（任选其一）：
   - Windows：`winget install Ollama.Ollama`（或访问 https://ollama.com/download）
   - macOS：`brew install ollama` ｜ Linux：`curl -fsSL https://ollama.com/install.sh | sh`
2. 拉取默认模型（首次数 GB，需耐心）：
   `ollama pull qwen2.5:7b`（轻量备选 `qwen2.5:3b` / `phi3:mini`）
3. 运行探针端到端冒烟：
   ```bash
   python scripts/bootstrap_local_model.py --pull
   # 或指定小模型： --model qwen2.5:3b
   ```
   脚本会自动：检测→拉起 serve→确认模型→经 `ModelFactory.switch_provider("ollama", base_url="http://localhost:11434/v1")` 发请求→打印回复并标注「零 token 成本」。

**验收**：本地模型经 `ModelFactory` 返回有效文本，确认无需任何 API key。

**备选（无 GPU/不想装 Ollama）**：用 llama.cpp 起 OpenAI 兼容 server 到 `127.0.0.1:8399/v1`，直接复用内置 `local` provider，冒烟命令改为 `--base-url http://127.0.0.1:8399/v1`。

---

### Phase 1 — 多行业场景生成器

**设计**：用云端强模型（DeepSeek）当「教师」批量生成多行业任务场景，落为结构化数据集，作为飞轮冷启动输入。

**新增 `scripts/gen_scenarios.py`**
- 输入：行业清单（见下）+ 每行业场景数 + 强模型 provider（`deepseek`，走环境变量 `DEEPSEEK_API_KEY`）。
- 生成每条场景：`{id, industry, task_type, prompt, expected_skill, difficulty, synthetic_data_hint, evals}`。
- 输出：`data/scenarios/<industry>.jsonl` + 汇总 `data/scenarios/_index.json`。
- 复用既有链路：`ModelFactory.switch_provider("deepseek", api_key=...)` → `chat()`；schema 校验用 `pydantic` 或轻量 dict 校验。

**建议行业清单（首批，可调整）**

| 行业 | 典型场景 |
|---|---|
| 制造业 | BOM 核算、产能排程、质检判定 |
| 金融 | 财报摘要、风险预警、对账 |
| 医疗 | 病历结构化、用药提醒（仅模拟，禁真实诊断） |
| 教育 | 试题生成、作业批改、知识点抽取 |
| 零售 | 销量预测、库存补货、促销文案 |
| 物流 | 路线优化、时效估算、异常分单 |
| 法律 | 合同条款抽取、风险标注（模拟） |
| 农业 | 种植面积测算、病虫害预警 |

**验收**：覆盖 ≥8 行业 × ≥10 场景；每条通过 schema 校验；`_index.json` 给出覆盖矩阵。

---

### Phase 2 — 自模拟训练循环

**设计**：把场景喂给框架，本地小模型做路由/选技能/执行，结果落 ledger，强模型做评分与补标，形成飞轮（对应架构图 ①→②→③→④）。

**新增 `scripts/self_sim_loop.py`**
- 循环：读 `data/scenarios/*.jsonl` → `UnifiedAgent.run()`（本地 `ollama` provider 做廉价推理）→ 落账（`ledger_dashboard` / `ledger_feedback`）→ `evaluator` 评分 → 强模型对低分样本补标/校准。
- 复用：`learning/loop.py`、`learning/evaluator.py`、`learning/ledger_feedback.py`、`learning/self_tuner.py`（已有 `run_once` 自转入口）。
- 产出：`~/.gleanchwah/data/run_ledger.jsonl` 累积 + 周期性 `ledger_dashboard` 看板。
- 路由策略：廉价高频调用走本地 `ollama`，高价值/低置信度决策回退 `deepseek`（复用 `fallback_providers=["deepseek"]`）。

**验收**：循环可跑 N 轮无崩溃；ledger 出现多终态分布（COMPLETED/FAILED/BLOCKED）；连续两次摘要口径一致；BLOCKED/误伤率稳定（误伤=0）。

---

### Phase 3 — 模型自蒸馏 / 微调（可选，后期）

**设计**：从 ledger 抽取高质量 (场景, 轨迹, 评分) 三元组，用 QLoRA 微调本地小模型，让「学生」变强。

**新增 `scripts/finetune_qlora.py`**
- 数据：从 ledger 筛选 `success AND fitness≥floor` 的轨迹，格式化为 SFT 样本。
- 训练：QLoRA（4-bit 量化基座 + LoRA），基座 `qwen2.5:7b` 对应权重量化版。
- 依赖：`transformers / peft / trl / bitsandbytes`（需独立 venv，与框架运行 venv 隔离）。

**资源与许可**
- 显存：7B QLoRA 约需 12–24GB；不足则用 3B 基座或云端 GPU。
- 许可：Qwen 系列商用需遵守其许可条款；Llama 同理。

**验收**：在 Phase 1 留存的人工校准集上，微调后学生模型评分优于基线。

---

## 4. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| 合成数据 ≠ 真实 | 飞轮用幻觉训练幻觉 | 每行业收集数十条真实样本做校准集；强模型补标时优先真实样本 |
| 本地小模型推理弱 | 路由/选技能失误 | 低置信度回退强模型；小模型只做廉价高频任务 |
| QLoRA 缺 GPU | Phase 3 无法本地跑 | 降级 3B 基座，或暂缓 Phase 3 仅保留数据飞轮 |
| 许可合规 | 商用风险 | 选型前核对 Qwen/Llama 许可；非商用可忽略 |
| 本机未装 Ollama | Phase 0.2 阻塞 | 见 Phase 0.2 步骤 1；或改用 llama.cpp `local` provider |

---

## 5. 验收总标准

1. **零成本路径通**：`ModelFactory.ollama` 端到端返回有效回复，无 API key。
2. **覆盖达标**：≥8 行业 × ≥10 场景的结构化数据集。
3. **飞轮转起来**：自模拟循环可持续运行，ledger 有稳定多终态分布，BLOCKED/误伤稳定。
4. **可校准**：存在真实样本校准集，强模型补标逻辑生效。
5. **（可选）学生变强**：Phase 3 微调后在校准集优于基线。

---

## 6. 立即待办（需用户确认）

- [ ] **A. 授权安装 Ollama + 拉 `qwen2.5:7b`**，并运行 `python scripts/bootstrap_local_model.py --pull` 完成端到端冒烟
- [ ] **B. 提交 Phase 0 改动**（`scripts/bootstrap_local_model.py` + `gleanchwah/core/models.py` ollama /v1 修复）
- [ ] **C. 确认 Phase 1 行业清单**（采用上文 8 行业或调整）

> 三项可独立进行；A 完成后即可无缝推进 B→C→Phase 1。

---

## 7. 提交约定（沿用既有流程）

- 提交信息写 `_commit_msg.txt`，用 `git commit -F _commit_msg.txt`。
- 提交前 `git fetch` 确认 `ahead/behind = 0/0` 再 `git push`。
- 模型权重/checkpoint 体积大，gitee 须配 Git LFS，勿直接入普通 git。

---

## 8. 与远程已落地能力的整合（2026-08-01 补充）

> 背景：合并远程 10 个提交前核查发现，远程已新增 `gleanchwah/skills/builtin/continuous_learner.py` 与 `knowledge_distiller.py` 两个"自学习"技能。本节明确其与本计划的关系与整合方式，避免重复造轮子。

### 8.1 关系判定

| 远程技能 | 实质 | 是否训练模型 | 与本计划关系 |
|---|---|---|---|
| `continuous_learner` | 经验记录 + 成败模式分析（存 JSON，来源 everything-claude-code / OpenSkill） | ❌ 否 | 互补 / 部分重叠于 `ledger`；不自训练 |
| `knowledge_distiller` | 文本风格 / 知识画像提取（来源人格蒸馏项目） | ❌ 否 | 不冲突；蒸馏的是"风格"而非"权重" |

**结论**：远程 10 个提交未实现任何模型自托管 / 自训练（最高只到"经验记录"层）。本计划的「本地小模型 + 自训练飞轮」在该项目中**仍唯一、未被覆盖**。

### 8.2 整合点（建议）

1. **Phase 2 落账以 `ledger` 为主账本**（带治理层，已验证），`continuous_learner` 作为"复盘视图"从 ledger 派生，不重复存储——即 ledger 为 source of truth，其 `record / patterns / recommendations` 消费 ledger 数据，避免双写漂移。
2. **`knowledge_distiller` 用于 Phase 3 前的"任务领域知识画像"**：微调前用它从高质量轨迹抽取领域决策框架，作为 SFT 样本的元数据 / 提示增强，而非替代权重蒸馏。
3. **⚠️ 两套 skills 目录并存**：根目录 `skills/builtin/`（analytics_* 等）与 `gleanchwah/skills/builtin/`（含这 10 个新技能）并存。合并后需在技能注册表确认二者 namespace 不冲突、加载顺序明确。

### 8.3 对 Phase 0 改动的影响

- 本计划 Phase 0 的 `models.py` ollama `/v1` 修复与 `bootstrap_local_model.py` **与远程 10 提交零文件冲突**（远程未碰 `models.py` / `scripts/` / 本方案文档），合并安全。
