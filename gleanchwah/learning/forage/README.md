# L0 只读觅食（外环自进化）

本包实现双环自进化架构中**外环**的最低风险阶段：从**多源知识**检索可复用模式，
**只读**地生成候选笔记，**不修改**运行中的任何模块。

## 多源支持

| 食源 (`--provider`) | `spec` 含义 | 说明 |
|---|---|---|
| `gitee` | 查询词（如 `llm agent memory`） | Gitee 代码仓库/代码搜索（需令牌，受平台搜索限制） |
| `web` / `wechat` | URL，或空格/逗号分隔的 URL 列表，或 `.txt`/`.urls` 文件路径 | 公众号/知乎/博客/文档等公开文章抓取清洗 |

微信公开文章域名（`mp.weixin.qq.com`）会被自动标记为 `source: wechat`，
文章类统一为 `kind: article`，便于 L1 差异化蒸馏。

## 运行方式

```bash
# ① Gitee 代码检索（需可访问 gitee.com + 有效令牌）
python -m gleanchwah.learning.forage.runner "llm agent memory retrieval" \
    --provider gitee --limit 8

# ② 微信/网页文章抓取（URL 列表直接传；或 --urls 指向一个每行一个 URL 的文件）
python -m gleanchwah.learning.forage.runner \
    "https://mp.weixin.qq.com/s/xxxx https://mp.weixin.qq.com/s/yyyy" \
    --provider web --limit 4

# 或用一个 URL 列表文件
python -m gleanchwah.learning.forage.runner urls.txt --provider web --limit 4
```

> 备注：Gitee 公开搜索 API 在部分令牌/权限下会返回空结果（平台限制），
> 适配层已按 API 规范实现并优雅降级（0 候选仍出报告）。微信文章抓取在本仓库
> 沙箱实测可通（浏览器 UA）。

## 令牌（安全）

- 绝不硬编码令牌。
- Gitee 令牌解析顺序：
  1. 环境变量 `GLEANCHWAH_GITEE_TOKEN`
  2. 回退：解析本地 `git remote.origin.url` 中已存储的 PAT（与推送同源）
- 令牌值永不打印。网页文章抓取**无需令牌**。

## 产物

- 候选笔记：`gleanchwah/skills/crystallized/forage_<ts>/*.md`
  - frontmatter 对齐 `gleanchwah.learning.crystallizer.SKILL_MD_TEMPLATE`
    （额外 `category: forage` + `source` / `kind` / `title` 标记）
  - `candidate_patterns` 标注检测到的可复用模式（代码类：retry/cache/pool…；
    文章类：自我进化/反思/蒸馏/血缘/skill/rag…）
- 索引：`forage_<ts>/manifest.json`
- 报告：`docs/FORAGE_REPORT_<ts>.md`

## 设计约束

- 仅发出网络 `GET` 请求，仅**新增**文件，不改动任何既有模块/行为。
- 检索失败（网络/限流/空结果）被优雅捕获，降级为 0 候选并照常产出报告。

## 路线图

| 阶段 | 范围 | 状态 |
|------|------|------|
| **L0 只读觅食** | 多源（Gitee + 微信/网页）检索 + 候选笔记落盘 + 报告 | ✅ 本包 |
| **L1 沙箱自验** | 接 `safe_subprocess` 验证 + 客观通过率评估 + draft PR(不推送);结晶进**运行时 SkillSystem** 打通"复用"断链 | ✅ 本包(已验证,全量绿) |
| **Quality Gate** | hallmark 式 slop 门禁:结晶前拦截硬编码密钥/空壳/占位洪泛;L0 产物默认打 gate 标签 | ✅ 本包(已验证,全量绿) |
| **code-context-graph** | L1 可选钩子:候选含代码块时附加 blast-radius 影响面分析(正则降级+可选 Tree-sitter),补"只跑 pytest"短板 | ✅ 本包(可选,默认关) |
| **L2 自应用** | git 自动合并 + lineage 回溯 + 护栏/回滚 | ⏳ 待做 |

> 内环（结合笔记）已由 `gleanchwah.learning.loop` 的 LearningLoop 提供。
> 外环 L0 的产物将在 L1 被蒸馏、验证，并经 `gleanchwah.core.skills.SkillSystem` 结晶复用。
