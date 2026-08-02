---
id: 2026-08-02-python-module-package-name-collision
title: Python 模块与同名目录的命名冲突解决方案
category: coding-pattern
nature: pitfall
created_at: 2026-08-02T01:34:00
updated_at: 2026-08-02T01:34:00
tags: [python-import, module-layout, naming-conflict, packaging]
keywords: [python-module, package-collision, gleanchwah, import-resolution, __init__.py]
problem_patterns: [同名模块和目录导致 import 失败]
source_sessions: [unknown]
project: gleanchwah
severity: high
quality_score: 85
hit_count: 0
last_hit_at: null
low_quality_hit_count: 0
tier: S
related_experiences: []
---

# Python 模块与同名目录的命名冲突解决方案

## Scenario

在一个 Python 项目中同时存在 `gleanchwah/cli.py`（模块文件）和 `gleanchwah/cli/`（子目录），当试图导入 `gleanchwah.cli.skill_manager` 时失败。

## Key Signals

```
ImportError: No module named 'gleanchwah.cli.skill_manager';
'gleanchwah.cli' is not a package
```

测试在 `pytest collection` 阶段立即失败，无法执行任何测试用例。

## Essence

Python 在解析 `import package.submodule` 时遵循特定规则：

1. 如果 `package/` 是包（有 `__init__.py`），则在其中查找 `submodule.py`
2. 如果 `package.py` 是模块，则 `package.submodule` 永远无法解析

**关键根因**：`gleanchwah/cli/` 目录**没有 `__init__.py`**，因此 Python 把它视为"目录而非包"，优先级让给同名 `cli.py` 模块。

注意：`cli/` 没有 `__init__.py` 意味着它本来就**不能**作为 Python 包导入。所以问题不是命名冲突，而是把模块放错了位置。

## Approach

**方案 A（推荐）：移动模块到已存在的包内**

将子模块从 `gleanchwah/cli/<x>.py` 移动到 `gleanchwah/<other>/<x>.py`（其中 `<other>` 是已存在的包，如 `skills/`、`core/`、`multi_tenant/`）：

```bash
Move-Item "gleanchwah\cli\skill_manager.py" "gleanchwah\skills\manager.py"
```

更新所有 `from gleanchwah.cli.skill_manager import ...` 为 `from gleanchwah.skills.manager import ...`。

**方案 B（不推荐）：将 cli.py 重构为 cli/ 包**

将 `cli.py` 内容移到 `cli/__init__.py`，再把子命令拆到 `cli/<subcommand>.py`。工作量大且破坏现有 `pyproject.toml` 中的 entry_point 配置。

## Faster Next Time

- **早期检查**：在新模块设计时，先用 `python -c "import parent.submodule"` 验证导入路径
- **避免布局反模式**：不要让 `<name>.py` 与 `<name>/` 在同一目录下共存，即使 `<name>/` 没有 `__init__.py`
- **命名一致性原则**：模块文件的"家"应是语义相关的包（如技能管理 → `skills/`，记忆管理 → `core/`），而非 CLI 专属的目录
- **CI 防御**：在 CI 中添加 smoke test，对每个 `from package.submodule import` 都做导入验证

## Applicability Boundaries

**适用**：
- Python 3.12+ 项目，遵循 setuptools 自动发现
- 项目已有命名规范的子包（skills、core、plugins 等）
- 短期内无法重构整个目录结构

**不适用**：
- 全新项目（应一开始就建立清晰的模块边界）
- cli.py 仅含十几行入口代码的情况（重命名为 main.py 即可）

## Evidence or Examples

**事件**：在拾遗项目中实现 B5 任务（技能包管理器）时，最初创建 `gleanchwah/cli/skill_manager.py`，随后 `from gleanchwah.cli.skill_manager import SkillManager` 失败。

**诊断**：
- `gleanchwah/cli/` 目录下仅有 `skill_manager.py` 和 `skill_cli.py`，**没有 `__init__.py`**
- `gleanchwah/cli.py` 是主 CLI 入口（644 行），作为模块存在
- Python 优先解析 `cli.py`，将 `cli/` 当作普通目录

**解决方案**：将 `skill_manager.py` 移动到 `gleanchwah/skills/manager.py`，因为技能管理在语义上属于 `skills/` 子包。

**路径计算验证**：`Path(__file__).resolve().parents[2]` 在 `gleanchwah/skills/manager.py` 中仍指向项目根目录（`parents[2]` = `gleanchwah` 的父目录），无需修改。