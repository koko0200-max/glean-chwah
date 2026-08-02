# ARS — Agent Resource Specification（拾遗技能打包规范）

> **ARS** 是拾遗 (GleanChwah) 的技能/套件打包标准，统一内置技能（.py 模块）、社区技能（SKILL.md 包）、Expert Kit（JSON 清单）三种形态的描述、校验与加载。借鉴 Dify 插件清单、Hugging Face 模型卡、LangChain Tool 接口，但面向拾遗的"学习循环结晶"模型。

## 1. 设计目标

- **可发现**：统一 frontmatter，支持按 category/triggers/author 检索
- **可校验**：加载前静态校验元数据与许可，阻止不兼容/违规包
- **可演进**：版本化 + 兼容性声明，支持技能生命周期（发现→活跃→陈旧→归档）
- **可贡献**：社区用一份 SKILL.md 即可起步，无需懂 Python

## 2. 三种技能形态

| 形态 | 位置 | 载体 | 适用 |
|:-----|:-----|:-----|:-----|
| **内置技能** | `gleanchwah/skills/builtin/<name>.py` | Python 模块 | 框架自带 29 个，随版本发布 |
| **社区技能** | `community/skills/<name>/` | SKILL.md 包（+ 可选脚本/资源） | 社区贡献，垂直领域 |
| **Expert Kit** | `skills/kits/<name>.json` | JSON 清单（引用技能名集合） | 角色化套件（developer/pm/supply_chain 等 7 个） |

## 3. 社区技能包结构

```
community/skills/<skill-name>/
├── SKILL.md            ← 必需，技能定义（frontmatter + 指令正文）
├── script.py           ← 可选，可执行脚本（沙箱内运行）
├── references/         ← 可选，参考资料（示例/模板/规则）
├── assets/             ← 可选，静态资源（图标/配置）
├── tests/              ← 可选，技能测试
└── LICENSE             ← 必需，许可声明（MIT 兼容）
```

## 4. SKILL.md 规范

### 4.1 Frontmatter（YAML，必需字段）

```yaml
---
name: my-skill              # 必需，唯一，小写连字符，≤ 40 字符
version: 0.1.0              # 必需，semver
category: data              # 必需，枚举：通用/开发/文档/数据/文件/通信/系统/安全/多媒体
triggers:                   # 必需，触发词/短语列表（中英文皆可）
  - "统计销量"
  - "sales report"
author: your-name           # 必需
license: MIT                # 必需，须 MIT 兼容
---
```

### 4.2 可选字段

```yaml
description: 一句话描述       # 可选，≤ 120 字符
min_framework_version: 0.5.0 # 可选，最低兼容框架版本
deprecated: false            # 可选，标记弃用
replaces: [old-skill-name]   # 可选，替代的旧技能
tags: [finance, report]      # 可选，自由标签
icon: 📦                     # 可选，emoji
inputs:                      # 可选，输入参数声明
  - name: date_range
    type: string
    required: true
outputs:                     # 可选，输出声明
  - name: report_path
    type: file
```

### 4.3 正文（Markdown，必需）

```markdown
# My Skill

## 何时触发
（描述触发场景与关键词匹配规则）

## 执行步骤
1. ...
2. ...

## 输入
- param1: 说明

## 输出
- result: 说明

## 示例
用户："..."
Agent：（按步骤执行）→ 结果

## 边界与降级
（何时不触发 / 失败时如何降级）
```

## 5. Expert Kit 清单规范（JSON）

```json
{
  "name": "supply_chain",
  "version": "1.0.0",
  "description": "Supply chain & procurement: ...",
  "skills": ["inventory_tracker", "supplier_analyzer", "..."],
  "icon": "📦",
  "author": "gleanchwah",
  "license": "MIT",
  "min_framework_version": "0.5.0"
}
```

Kit 是技能名的**引用集合**，不重复定义技能逻辑。被引用的技能须存在于内置或已安装社区技能中。

## 6. 许可红线

- 框架本体与所有内置技能：**MIT**
- 社区技能：须 **MIT 兼容**（MIT/Apache-2.0/BSD 等）
- **禁止 AGPL/GPL 代码入库**；此类项目只能以 MCP 进程隔离方式接入（见 [community/adapters/README.md](../community/adapters/README.md)）
- 每个 SKILL.md 包须含 `LICENSE` 文件

## 7. 版本与兼容

- 遵循 [semver](https://semver.org/)：`MAJOR.MINOR.PATCH`
- `min_framework_version` 声明最低兼容框架版本；加载时校验，不兼容则拒绝并提示
- 弃用技能：`deprecated: true` + `replaces` 指向替代技能；维护者保留 1 个版本周期后归档

## 8. 加载与校验流程

```
社区技能包提交
    │
    ▼
┌─────────────────────────┐
│ 1. 静态校验              │  frontmatter 完整性 / name 唯一性 / license 合规
└────────────┬────────────┘
             ▼
┌─────────────────────────┐
│ 2. 触发词冲突检测        │  与内置 29 技能 + 已装社区技能的 triggers 比对
└────────────┬────────────┘
             ▼
┌─────────────────────────┐
│ 3. 加载到技能系统        │  SKILL.md → SkillRegistry（DB 持久化）
└────────────┬────────────┘
             ▼
┌─────────────────────────┐
│ 4. 生命周期管理          │  discovered → active → stale → archived
└─────────────────────────┘
```

## 9. 校验清单（贡献者自查）

- [ ] `SKILL.md` frontmatter 含所有必需字段
- [ ] `name` 全局唯一，不与内置技能冲突
- [ ] `triggers` 清晰，避免过宽（如单字"的"）
- [ ] `license` 为 MIT 兼容，且包内含 `LICENSE` 文件
- [ ] 正文含"何时触发/执行步骤/示例"三段
- [ ] 若含 `script.py`，在沙箱内可运行且不访问敏感路径
- [ ] 若声明 `min_framework_version`，已对照当前版本验证

## 10. 与学习循环的关系

ARS 技能是拾遗学习循环（Tracker→Evaluator→Reflector→**Crystallizer**→Nudge）的**结晶产物**：Agent 从成功交互中归纳出 SKILL.md，经用户确认（Nudge）后入库。社区贡献的 SKILL.md 等价于"人工结晶"，跳过 Evaluator 直接进入 Registry。

## 参考

- 内置 29 技能：`gleanchwah/skills/builtin/`
- 7 Expert Kits：`skills/kits/`
- 社区贡献入口：[community/skills/README.md](../community/skills/README.md)
- 贡献流程：[CONTRIBUTING.md](../CONTRIBUTING.md)
