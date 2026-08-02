# 贡献指南

> 感谢你对拾遗 (GleanChwah) 项目的关注！

## 如何贡献

### 报告问题 (Issues)

- 使用 [Issue 模板](https://gitee.com/koko0200/glean-chwah/issues/new)
- 提供：操作系统 / Python 版本 / 复现步骤 / 期望行为 / 实际行为
- 安全漏洞请私下报告（不要公开 Issue）

### 提交代码 (Pull Requests)

1. **Fork** 本仓库
2. **创建分支**：`git checkout -b feature/your-feature`
3. **编写代码**：遵循代码规范（见下）
4. **编写测试**：新功能必须附带单元测试
5. **提交 PR**：填写 PR 模板，关联 Issue

### PR 检查清单

- [ ] 代码通过 `ruff check`（无 lint 错误）
- [ ] 代码通过 `mypy`（类型检查）
- [ ] 新功能附带单元测试（pytest）
- [ ] 所有测试通过（`pytest gleanchwah/tests/`）
- [ ] 文档已更新（如适用）
- [ ] Commit message 遵循 Conventional Commits

## 代码规范

### Python 风格

- 遵循 **PEP 8**，使用 `ruff` 作为 linter + formatter
- 行宽：**100 字符**
- 类型注解：所有公开函数必须有类型注解
- 文档字符串：Google Style

```python
def execute(self, action: str, params: dict[str, Any]) -> str:
    """执行操作。

    Args:
        action: 操作名称
        params: 操作参数

    Returns:
        执行结果描述

    Raises:
        ValueError: 当 action 不支持时
    """
```

### Commit Message 规范

遵循 [Conventional Commits](https://www.conventionalcommits.org/)：

```
<type>(<scope>): <subject>

<body>
```

类型：`feat` / `fix` / `docs` / `refactor` / `test` / `chore` / `perf`

示例：

```
feat(puppeteer): 新增 GUI 路径控件点击支持
fix(fsm): 修复状态转换竞态条件
docs(readme): 更新快速开始指南
```

### 分支策略

- `master`：稳定分支，仅接受 release 合并
- `develop`：开发主分支
- `feature/*`：功能分支
- `fix/*`：修复分支
- `docs/*`：文档分支

## 开发环境搭建

```bash
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
pytest tests/
```

## 新增适配器指南

如需为新的开源项目添加 UIP 适配器：

1. 在 `glean/core/unified_interface/adapters/` 下创建 `<name>_adapter.py`
2. 实现 `IExtensionAdapter` 接口
3. 在 `AdapterRegistry` 中注册
4. 编写集成测试
5. 更新 COMPATIBILITY.md（许可证审计）

## 新增插件指南

详见[插件开发教程](/plugins/tutorial)。

## 新增技能指南

在 `gleanchwah/skills/builtin/<skill_name>.py` 创建技能文件并实现 `Skill` 接口。

## 翻译贡献

我们正在国际化文档。详见：
- [good-first-issue #2 — 翻译 README 为英文](https://gitee.com/koko0200/glean-chwah/issues)
- [good-first-issue #9 — 翻译 CONTRIBUTING 为英文](https://gitee.com/koko0200/glean-chwah/issues)

## 🆕 新手友好入口

如果你第一次贡献，建议从 [good-first-issue](/community/good-first-issues) 开始，每个任务 30 分钟 - 4 小时可完成。

---

*最后更新：2026-07-28*