---
id: 2026-08-02-unified-cli-facade-pattern
title: 统一 CLI 子系统的封装层模式
category: architecture
nature: methodology
created_at: 2026-08-02T01:34:00
updated_at: 2026-08-02T01:34:00
tags: [cli-design, facade-pattern, subsystem-unification, glc]
keywords: [cli-subcommand, facade, gleanchwah, skill-management, install-update-search]
problem_patterns: [多套并行子系统造成用户认知负担]
source_sessions: [unknown]
project: gleanchwah
severity: high
quality_score: 80
hit_count: 0
last_hit_at: null
low_quality_hit_count: 0
tier: A
related_experiences: []
---

# 统一 CLI 子系统的封装层模式

## Scenario

项目因历史演进产生了多套并行的"技能管理"机制，每套都暴露独立的 CLI：

- `gleanchwah skills`（主 CLI）：list/search（无 install）
- `gleanchwah-skill`（独立二进制）：完整 init/search/install/update/list/publish
- `SkillPackImporter`（库 API）：本地目录/zip 导入
- `SkillMarket`（多租户子系统）：组织级技能市场

用户困惑："我应该用哪个？"开发者也困惑："新功能加到哪个上面？"

## Key Signals

- README 中提到的 `gleanchwah hub install-pack <name>` 命令在主 CLI 中**未实现**
- `community/packs/` 有 8 个技能包 JSON，但用户不知道怎么安装
- `community/registry.json` 主要登记 agent/workflow/prompt，**无 category=skill 条目**
- 三套机制数据格式不同：`plugin.json`（社区）vs `skill_meta` dict（内置）vs SQLite 行（市场）

## Essence

**Facade 模式 + 路由分发**：在多套并行子系统之上建立统一入口（Facade），根据输入特征（路径/名字/前缀）分发到不同子实现。用户面对单一接口，系统保留底层灵活性。

三层结构：

```
┌────────────────────────────────────────────────────┐
│  统一 CLI 子命令（gleanchwah skill ...）            │
└────────────────────┬───────────────────────────────┘
                     ↓
┌────────────────────────────────────────────────────┐
│  SkillManager Facade（统一调度）                   │
│  install(target) → 根据 target 特征分发            │
└─────┬──────────┬──────────┬─────────┬─────────────┘
      ↓          ↓          ↓         ↓
   Registry    Pack       Local     Zip
   (openpkg://) (skill     (path/)   (.zip)
```

## Approach

1. **保留底层实现**，不在 Facade 内重复业务逻辑
2. **路由规则基于输入特征**：
   - `openpackage://` 前缀 → Registry 下载
   - 本地路径存在 + 是目录 → SkillPackImporter
   - 本地路径存在 + 是 .zip → SkillPackImporter
   - 纯名字 → 退化到 Registry（兼容旧 CLI）
3. **统一返回结构** `InstallResult(success, name, version, source, message, warnings)`
4. **CLI 子命令按动作分类**：`install/uninstall/update/info/search/list/init/pack`
5. **可观察性**：每次操作打印 source 标签，便于追溯

## Faster Next Time

- **早期发现多套机制的征兆**：搜索 `_x 已存在`、`不再支持`、`新版本使用`、`为兼容性保留`
- **避免增量添加新 CLI**：任何新功能先考虑能否在现有 Facade 下表达，再考虑是否需要新 CLI
- **重构前先列出接口差异**：用表格对比 N 套机制的输入/输出/行为，作为 Facade 的需求文档
- **Facade 不是替代**：底层子系统保留作为内部 API，Facade 仅暴露用户常用入口

## Applicability Boundaries

**适用**：
- 同一业务域有多套并行子系统（历史演进/团队分治/不同命名空间）
- 用户层 CLI 需要"一个入口"但底层实现确实有差异
- 改造范围有限，重写全部子系统代价过高

**不适用**：
- 只有一套机制时（直接暴露即可）
- 底层子系统差异巨大且无法用统一路由处理（应重写其中一套而非加 Facade）
- Facade 会让 80% 的调用都走单一路径（说明重写更划算）

## Evidence or Examples

**项目数据**：拾遗项目在 B5 任务中通过 `gleanchwah/skills/manager.py`（约 450 行）作为 Facade，统一了 4 个上层接口：

| 上层接口 | 路由目标 |
|---------|---------|
| `gleanchwah skill install openpackage://xxx` | Registry 下载 |
| `gleanchwah skill install /path/to/dir` | SkillPackImporter |
| `gleanchwah skill install ./skill.zip` | SkillPackImporter |
| `gleanchwah skill pack install data-pack` | 批量安装（遍历 pack.skills） |

**测试结果**：15 个测试用例全部通过，覆盖：
- opkg-style 前缀解析
- 本地目录/zip 安装
- 技能包批量安装
- 已存在时强制覆盖
- 卸载/info/list/search 等元操作

**对外暴露**：
- `gleanchwah skill` 子命令（主 CLI 中）
- `gleanchwah-skill`（独立脚本，向后兼容）
- `gleanchwah.skills.manager.SkillManager`（库 API）

**收益**：主 CLI 文档示例从 5 个分散命令收敛为 1 个统一入口，新用户学习成本降低。