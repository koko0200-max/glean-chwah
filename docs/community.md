# GleanChwah Hub — 社区技能市场

> 把社区贡献的技能（skill）通过统一注册表分发，并接入 GleanChwah 的「L0 觅食 → L1 结晶 → L2
> 合并」自进化循环——本质上是把 GitHub / PyPI 风格的市场机制，做成 LLM-native 的策展引擎。

## 文档导航

| 入口 | 路径 | 说明 |
|---|---|---|
| [Hub 主页](../community/README.md) | `community/README.md` | 概览 + 设计哲学 |
| [贡献指南](../community/CONTRIBUTING.md) | `community/CONTRIBUTING.md` | PR 式提交流程、字段规范、安全红线 |
| [技能脚手架](../community/SKILL_TEMPLATE/SKILL.md) | `community/SKILL_TEMPLATE/SKILL.md` | 新技能的 SKILL.md frontmatter 模板 |
| [设计参考](../community/COMMUNITY_ECOSYSTEM_RESEARCH.md) | `community/COMMUNITY_ECOSYSTEM_RESEARCH.md` | 复刻自 Dify / ComfyUI / HuggingFace Hub / n8n / OpenClaw 等前列社区 |

## CLI 一览

Hub 提供 `python -m gleanchwah.community` CLI，无需额外安装：

```bash
python -m gleanchwah.community stats          # 按类别的技能总数
python -m gleanchwah.community list           # 列出所有技能（按类别分组）
python -m gleanchwah.community list agents    # 仅列出某类别
python -m gleanchwah.community info agents code-reviewer   # 单条详情（JSON）
python -m gleanchwah.community search supply  # 关键词模糊搜索
python -m gleanchwah.community validate       # 校验 registry.json + 引用文件
```

每个子命令均离线可跑（CI 默认动作），便于在沙箱 / 受限网络环境中复现。

## 注册表演化原则

Hub 注册表是一个**纯 stdlib JSON**，由社区 PR 推进。每次 PR 由 `community-check.yml` CI
自动校验：

1. `registry.json` 必填字段：`name` / `version`（SemVer）/ `description` / `source_url`；
2. 引用 `SKILL.md` 的 frontmatter 必填字段：`name` / `version` / `description` / `category`；
3. **安全门禁**复用仓库 `quality_gate.py`（禁硬编码密钥、混淆、超长行、占位洪泛、U+FFFD
   乱码）+ AGPL 隔离护栏（grep `mineru|magic_pdf`）。

合并后该技能即进入 L0 觅食候选池，并可由 GleanChwah 自进化循环自动结晶、合并、版本化。

## 当前状态

注册表演化早期，骨架已就位（注册表文件、CLI、校验、CITOOL 均全绿），欢迎社区提交第一个
技能作为"灯塔"，具体步骤见 [CONTRIBUTING.md](../community/CONTRIBUTING.md)。