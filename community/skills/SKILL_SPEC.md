# GleanChwah 技能规范（SKILL_SPEC）

> 本规范定义 GleanChwah 技能包的**双层结构**与**三层内容规范**。
> 设计依据：文章 7（claude-skills 三层解剖）、文章 12（skill-manager 治理）、
> 文章 14（artifact namespace）、文章 15（WorkBuddy 的 Skills/Expert 双层）。
> 当前处于「定架构的最佳窗口期」——技能数上两位数后再改目录结构成本陡增。

---

## 一、两层（Layer）：能力 vs 知识

| 层 | 含义 | 典型内容 | 由谁装载 |
|---|---|---|---|
| `SKILL`  | 可执行能力 | 带 `scripts/` 能直接干活（生成 PPTX、跑查询、画图） | 编排器直接调用 |
| `EXPERT` | 领域知识 | 行业口径、指标定义、SQL 方言规则、合规约束 | `context_layer` 按任务领域自动装载 |

**为什么拆两层**：SQL 生成的「金融行业口径」「电商指标定义」是典型的 Expert 内容，
塞进 SKILL 的 `SKILL.md` 会让技能包臃肿且难以复用。Skill = 能做什么，Expert = 怎么做对。

**层判定**（优先级自上而下）：
1. `SKILL.md` 头部 frontmatter 的 `layer: skill|expert` 字段；
2. 所在目录：`experts/` 下 → EXPERT，其余 → SKILL。

---

## 二、三层（每个技能包内）：知识 / 脚本 / 人设

```
<skill-name>/
    SKILL.md          # 必含：知识灌顶（能力说明 + 路由 + 约束）
    references/       # 可选但推荐：参考文档（API 规范、最佳实践、攻防方法论）
    scripts/          # SKILL 层必备：可执行脚本（让技能能直接干活，而非只描述）
    PERSONA.md        # 可选：行为人设（思考风格 + 质量红线 + 复审视角）
```

- **SKILL 层**必须有 `scripts/`（至少 1 个可运行脚本），否则校验会报警。
- **EXPERT 层**不必含 `scripts/`，但应有 `references/` 承载知识。
- `PERSONA.md` 用于「多人设交叉复审」（文章 7）：同一产物依次由不同人设打分，
  `validate_plan` 可接入「架构师 → 安全 → QA」三角色复审。

---

## 三、目录布局（推荐）

```
community/skills/
    skills/                 # SKILL 层
        ppt-master/SKILL.md + references/ + scripts/ + PERSONA.md
        sql-architect/SKILL.md + ...
    experts/                # EXPERT 层
        finance/SKILL.md + references/
        ecommerce/SKILL.md + references/
    SKILL_SPEC.md           # 本文件
```

> 兼容性：现有扁平布局（`community/skills/ppt-master/`）仍被识别为 SKILL 层，
> 无需立即迁移；新技能建议按上述分层放置。

---

## 四、SKILL.md frontmatter 约定

```yaml
---
name: ppt-master
layer: skill            # skill | expert（缺省按目录推断）
description: >          # 一句话能力描述，供注册表检索
  生成可编辑 PPTX、创建模板、填充原生模板、增强成品 PPTX。
capabilities:           # 能力标签，供 recommend() 关键词匹配
  - generate_pptx
  - fill_template
  - enhance_pptx
metadata:
  version: "4.2.0"
---
```

---

## 五、治理（由 `gleanchwah/core/skill_registry.py` 承载）

- **扫描**：`SkillRegistry.scan([Path("community/skills")])` 递归找所有 `SKILL.md`。
- **去重**：同名同层保留先扫到的；内容哈希一致视为副本。
- **推荐**：`registry.recommend("生成销售看板")` 关键词重叠打分。
- **校验**：`registry.validate_all()` 检查缺 description / 缺 capabilities / SKILL 层缺 scripts。
- **导出**：`registry.capabilities()` 产出能力描述，供 `CapabilityRegistry`（orchestration）检索。

---

## 六、红线（来自文章 12 skill-manager）

- 默认只读：扫描/索引不修改任何技能文件。
- 写操作可逆：清理/禁用技能用软禁用（移除引用）而非硬删除。
- 不读取密钥：技能包不得含 API Key / 凭证；引用外部能力走环境变量。
