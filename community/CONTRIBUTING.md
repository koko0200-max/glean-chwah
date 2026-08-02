# GleanChwah Hub — 社区贡献指南（CONTRIBUTING）

欢迎为 **拾遗 GleanChwah** 贡献技能（skill）！本指南说明如何把一个可复用的技能提交到
[GleanChwah Hub](./registry.json) 注册表。设计参考了 ClawHub / Claude Code marketplaces /
ECS Editor / Grafana k6 等前列社区的 PR 式贡献 + 自动校验机制。

## 你提交的是什么？

一个**技能** = 一个目录，核心是 `SKILL.md`（frontmatter + 正文）。它可以是：

- 从外部觅食来的可复用模式（L0 已生成的 `forage_*` 笔记可直接改造成技能）；
- 你自己编写的工具 / 代理策略 / RAG 提示 / 工作流。

GleanChwah 的运行时 `SkillSystem` 能直接加载带 `name` frontmatter 的 `.md`，所以
**技能格式与 foraged 笔记完全兼容**。

## 贡献流程（PR 式）

1. **Fork** 本仓库，新建分支 `skill/<your-skill-name>`。
2. **复制脚手架**：把 [`SKILL_TEMPLATE/SKILL.md`](./SKILL_TEMPLATE/SKILL.md) 复制到
   `community/skills/<your-skill-name>/SKILL.md`，填好 frontmatter 与正文。
3. **登记到注册表**：在 [`registry.json`](./registry.json) 的 `skills` 数组追加一条：
   ```json
   {
     "name": "your-skill-name",
     "version": "0.1.0",
     "description": "一句话说明这个技能做什么、何时用",
     "source_url": "https://github.com/<you>/<repo>",
     "category": "forage",
     "tags": ["example"],
     "compatibility": ">=0.5.0",
     "author": "<your-name>",
     "license": "MIT"
   }
   ```
4. **开 Pull Request**，使用技能 PR 模板，说明技能来源与可复用点。
5. **CI 自动校验**：`community-check.yml` 会校验 `registry.json` 的必填字段、SemVer 版本号、
   以及引用 `SKILL.md` 的 frontmatter；同时复用 `quality_gate.py` 做安全 / 质量扫描
   （禁硬编码密钥、混淆、超长行、占位洪泛、U+FFFD 乱码）。校验失败 PR 会变红。
6. **复审**：维护者复审（或直接由 GleanChwah 的 L0→L2 自进化循环自动策展——
   被觅食候选经 L1 结晶 + L2 合并即"入库"）。通过后合并。

## 字段规范

| 字段 | 必填 | 说明 |
|---|---|---|
| `name` | ✅ | kebab-case 全局唯一 |
| `version` | ✅ | SemVer（如 `0.1.0`） |
| `description` | ✅ | 一句话说明 |
| `source_url` | ✅ | 技能来源 / 仓库地址 |
| `category` | ✅(SKILL.md) | `forage` / `rag` / `agent` / `tool` / `integration` / `workflow` |
| `tags` | ⬜ | 标签数组 |
| `compatibility` | ⬜ | 所需 GleanChwah 最低版本，如 `>=0.5.0` |
| `author` / `license` | ⬜ | 作者与许可证 |

## 安全红线（务必遵守）

- 禁止提交硬编码密钥 / 凭证；`quality_gate.py` 会 REJECT 阻断。
- 禁止 `eval()` / `Function()` / `__subclasses__` 之类的动态执行逃逸（calculator 已拦）。
- 若技能依赖 MinerU 等 AGPL 组件，**必须走隔离客户端**，不得 `import mineru` / `import magic_pdf`
  （本仓 CI 护栏会 grep `mineru|magic_pdf`）。
- 社区技能等同可执行代码：默认仅本地策展，推远程由运营者决策（L2 `push=True` 门禁）。

## 本地自检

```bash
python -m gleanchwah.community.validate --registry community/registry.json
```

## 责任

技能合并后，提交者承担基本维护责任（安全漏洞、版本兼容性、用户 issue）。失修技能可在
`registry.json` 中标记移除（对应 k6 的 decommission 机制）。
