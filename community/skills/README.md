# 社区技能 / Community Skills

> 社区贡献的技能目录。技能是拾遗 Agent 的"手"——一个 SKILL.md + 可选脚本，让 Agent 获得新能力。

## 技能是什么

拾遗的技能 = **一份 SKILL.md 指令文档**（+ 可选 Python 脚本/资源）。Agent 读取 SKILL.md 后，按指令调用工具完成任 务。这是 Hermes 学习循环"Crystallizer"阶段的产物——从成功交互中结晶出可复用的技能模板。

参考：LangChain 的 Tools、Dify 的插件、Hugging Face 的 Spaces，但拾遗技能更轻（一个 Markdown 即可起步）。

## 目录结构

```
community/skills/
├── README.md              ← 本文件
├── <your-skill>/
│   ├── SKILL.md          ← 技能定义（必需）
│   ├── script.py         ← 可选脚本
│   └── references/       ← 可选参考资料
```

## SKILL.md 模板

```markdown
---
name: my-skill
version: 0.1.0
category: data            # 通用/开发/文档/数据/文件/通信/系统/安全/多媒体
triggers:
  - "统计销量"
  - "sales report"
author: your-name
license: MIT
---

# My Skill

## 何时触发
（描述触发场景与关键词）

## 执行步骤
1. ...
2. ...

## 输入
- param1: ...

## 输出
- result: ...

## 示例
用户："..."
Agent：（按步骤执行）
```

## 贡献流程

1. 在 `community/skills/` 下新建 `<skill-name>/SKILL.md`
2. 填写 frontmatter + 指令正文
3. （可选）附 `script.py` 与 `references/`
4. 提 PR，标题 `feat(skill): add <name>`
5. 维护者复核：触发词是否清晰、是否与内置 29 技能冲突、许可是否 MIT 兼容

## 内置技能参考

框架已有 29 个内置技能（见 `gleanchwah/skills/builtin/`）与 7 个 Expert Kits（`skills/kits/`，含 `supply_chain` 供应链套件）。社区技能应**补充而非重复**内置能力——优先贡献垂直领域技能（财务/法务/医疗/制造等）。

## good-first-issue

初学者可从这些起步：
- 翻译内置技能的 SKILL.md 为英文（i18n 贡献）
- 为某内置技能补充 `references/` 示例
- 贡献一个简单的垂直领域技能（如"财报数据提取"）
