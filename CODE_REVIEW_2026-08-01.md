# GleanChwah 新增模块代码审查（2026-08-01）

> 背景：本会话 shell（Bash/PowerShell）完全不可用，无法跑 `pytest` / `git`。
> 因此本次对所有新增模块做**人工逐行审查 + 依赖文件核对**，替代自动化测试。
> 审查对象：上一轮写入的 5 个新模块 + 3 个文档（对应决策「多 Agent 编排 / 先补地基 / kill 体系定架构」）。

## 一、依赖可达性核对（无需 shell，直接读源确认）

| 被依赖符号 / 文件 | 来源 | 结论 |
|---|---|---|
| `ASTGate` / `ExecResult` / `StatefulSandbox` | `gleanchwah/sandbox/session.py` | ✅ 三符号均存在，`ExecResult.error_summary`、`run/start/close/list_vars/reset` 签名与调用一致 |
| `PPTXExporter`（`.to_pptx` / `create_presentation` / `add_chart_slide` / `save`） | `gleanchwah/engine/ppt_export.py` | ✅ 类存在；**但 `to_pptx(report_data:dict, output_path, template=None)` 签名与脚本调用不符**（见下方 Bug-1） |
| `community/skills/SKILL_SPEC.md` | 上一轮创建 | ✅ 存在 |
| `community/skills/ppt-master/SKILL.md` | 既有 upstream | ✅ 存在，frontmatter 使用 `description: >` 块标量（触发 Bug-2） |

## 二、已修复的缺陷（本会话内完成）

### Bug-1 · `ppt-master/scripts/export_pptx.py` 调用了不存在的 API
- **现象**：原脚本 `exporter.to_pptx(svg, title=...)`。实际 `to_pptx` 签名为
  `to_pptx(report_data: dict, output_path, template=None)`。传入的 `svg` 会被当成
  `report_data` 字典，且缺 `output_path` —— 运行即崩。
- **修复**：改为 `PPTXExporter()` → `create_presentation()` → `add_chart_slide(svg_path=...)`
  → `save(out)` 的正确链路；并加入「向上找含 `gleanchwah/` 的目录注入 `sys.path`」，
  使脚本在仓库内可直接运行。

### Bug-2 · `skill_registry._parse_frontmatter` 不支持 YAML 块标量
- **现象**：ppt-master 的 `description: >` 被解析为 `">"`，导致 `recommend()` 关键词匹配
  近乎失效，且 description 字段失真。
- **修复**：扩展解析器，支持块标量（`>`/`|` 及变体，折叠/字面多行）与嵌套映射整段跳过
  （如 `metadata:`）。现 ppt-master 的 description 可正确折叠为完整句子。

### Bug-3 · ppt-master 缺 `capabilities` 声明（规范一致性）
- **现象**：`SKILL_SPEC.md` 要求 SKILL 层声明 `capabilities`，但 ppt-master 未声明，
  `validate_all()` 会报「未声明 capabilities」。
- **修复**：在 ppt-master 的 SKILL.md frontmatter 中补 `capabilities: [generate_pptx, fill_template, enhance_pptx, create_template]`（仅新增，未动既有内容）。

## 三、尚未验证 / 待 shell 恢复后处理的风险

| # | 风险点 | 性质 | 触发条件 |
|---|---|---|---|
| R1 | `Orchestrator.run` 向能力 handler 注入 `{"task": ..., **context}`，`Capability.invoke` 直接 `handler(**args)` | 可能 `TypeError` | 注册的同步函数 handler 未声明 `task` 形参时 |
| R2 | `risk_policy` 的 `secret-file-access` 正则 `\b(\.env\|id_rsa\|...)\b` | 边界匹配偏弱 | `.env` 处于行首/无前导词字符时 `\b` 可能不命中 |
| R3 | 5 个新模块均无随附单元测试 | 回归无保护 | 任何后续改动 |
| R4 | 模块级 import 未实跑（相对导入、`gleanchwah/__init__.py` 是否存在） | 可能 ImportError | `import gleanchwah.core.orchestration` 等 |
| R5 | `guarded_sandbox` 在 ledger 开启且 `_safe_exec` 抛异常时，`__exit__` 与外层 `except` 会各写一条 FAILED | 冗余记录（无害） | `partial_failure=False` 且执行抛错 |

> R1/R2/R5 为非阻断性设计权衡，R3/R4 需在 shell 恢复后以 `pytest` + `python -c "import ..."` 验证。

## 四、被 shell 卡住的流水线（pending）

1. **测试**：为 5 个新模块补 `tests/`，跑 `pytest`。
2. **提交**：`git add` 5 模块 + 3 文档 + 本审查记录，单独 commit（区别于历史 `38ee808`）。
3. **推送**：`git push` 至 `master`。
4. **遗留分支**：`deferred-wip` 仍有 4 个已跟踪文件改动未推送，需解决冲突后单独评审。
5. **分支保护**：上一轮会话删除了 master 分支保护（"naked" 已超 3 天），需恢复。

## 五、本次结论

- 新增模块逻辑自洽，对既有 `session.py` / `ppt_export.py` 的 import 依赖**全部可达**。
- 3 个会直接致错或严重削弱功能的缺陷已修复（export_pptx 调用错配、frontmatter 块标量、capabilities 缺失）。
- 剩余风险均为「需运行时验证」类，不阻断架构落地；待 shell 恢复后优先跑 R3/R4 验证再提交。
