# 学习循环

## 概览

学习循环是拾遗的核心创新 — Agent 通过自进化不断改进。

```
┌─────────────────────────────────────────────────────────┐
│                    学习循环 (Learning Loop)              │
│                                                         │
│  Tracker ──→ Evaluator ──→ Reflector ──→ Crystallizer  │
│  (追踪)      (评估)        (反思)       (结晶)          │
│       │                                       │         │
│       └──────────── Nudge ←──────────────────┘         │
│                    (提议)                               │
└─────────────────────────────────────────────────────────┘
```

## 四层记忆

| 层级 | 名称 | 说明 | 生命周期 |
|------|------|------|----------|
| L0 | Scratchpad | 日常笔记/临时记录 | 会话内 |
| L1 | Session | 会话上下文 | 单次会话 |
| L2 | MEMORY.md | 持久摘要 | 跨会话保留 |
| L3 | USER.md | 永久画像 | 永久保留 |

## 自动晋升

记忆在层级间自动晋升：

1. **Tracker** — 追踪每次 Agent 执行（成功/失败/tokens/延迟）
2. **Evaluator** — 评估执行质量（启发式 + LLM 评分）
3. **Reflector** — 反思失败原因，生成改进建议
4. **Crystallizer** — 将高频/高价值模式结晶为技能
5. **Nudge** — 向用户提议新技能或参数调整

## CLI 命令

```bash
# 查看学习轨迹
gleanchwah learning traces

# 查看待审批的技能提议
gleanchwah learning pending

# 接受/拒绝提议
gleanchwah learning accept <skill-name>
gleanchwah learning reject <skill-name>

# 自我调教（GEP 进化）
gleanchwah evolve <skill-name> --generations 5
```

## GEP 自我调教

基因表达式编程 (GEP) 用于优化技能参数：

```bash
gleanchwah evolve code-review --generations 10 --llm
```

- `--generations` — 进化代数
- `--llm` — 用2用本地小模型评分（默认启发式）
- `--seed` — 随机种子（可复现）

## 文件式记忆

学习循环的 L2/L3 层对应文件：

```
~/.gleanchwah/
├── SOUL.md          # Agent 核心身份（L3+，用户编辑）
├── USER.md          # 用户画像（L3，渐进追加）
├── MEMORY.md        # 长期记忆（L2，自动追加）
└── HEARTBEAT.md     # 状态快照（定期写入）
```