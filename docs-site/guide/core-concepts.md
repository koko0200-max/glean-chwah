# 核心概念

## Agent

Agent 是拾遗的基本执行单元。每个 Agent 拥有：
- **模型配置** — LLM Provider + 模型名
- **技能集** — 可调用的技能列表
- **记忆** — 短期对话记忆 + 长期事实记忆
- **学习循环** — L0→L3 自进化能力

## 技能 (Skill)

技能是 Agent 可调用的原子能力。拾遗支持三种技能来源：

| 来源 | 说明 | 管理命令 |
|------|------|----------|
| builtin | 内置技能（48+） | `gleanchwah skills` |
| crystallized | 学习循环结晶 | 自动生成 |
| community | 社区安装 | `gleanchwah skill install` |

### opkg-style 安装

```bash
gleanchwah skill install openpackage://essentials  # 从 registry
gleanchwah skill install /path/to/skill            # 本地目录
gleanchwah skill install skill.zip                 # 本地 zip
gleanchwah skill pack install data-analysis-pack   # 技能包
```

## 学习循环 (Learning Loop)

拾遗的核心创新 — 四层自进化记忆：

```
L0 (scratchpad) → L1 (session) → L2 (MEMORY.md) → L3 (USER.md)
   日常笔记          会话上下文      持久摘要         永久画像
```

每层通过 **Tracker → Evaluator → Reflector → Crystallizer → Nudge** 链路自动晋升。

## Model Nexus

统一模型配置中心，支持 12+ Provider：

| Provider | 免费额度 | 特点 |
|----------|---------|------|
| DeepSeek | - | 速度快，性价比高 |
| 智谱AI (GLM) | 2000万 Token | 国内免费首选 |
| OpenAI | - | GPT-4o，多模态 |
| Ollama | 本地免费 | 隐私，离线 |
| 通义千问 | 100万 Token | 阿里云 |
| Kimi | 15元额度 | 长上下文 |

## 文件式记忆

```
~/.gleanchwah/
├── SOUL.md          # Agent 核心身份（用户编辑）
├── USER.md          # 用户画像（渐进追加）
├── MEMORY.md        # 长期记忆（自动追加）
└── HEARTBEAT.md     # 状态快照（环形覆盖）
```

与 SQLite 记忆互补 — 文件式记忆人类可读可编辑，Git 友好。