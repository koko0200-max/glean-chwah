# 团队代码质量规范（Code Quality Standards）

> 由 Senior Developer 制定，面向「拾遗 GleanChwah」研发团队。
> 目标：把「安全默认值、类型体系、错误不静默、测试门禁」钉成团队肌肉记忆。

---

## 1. 四条铁律（PR 合并前必须全满足）

1. **安全默认关闭危险能力**：鉴权/远程安装/文件访问等能力，默认**关闭或最小权限**，显式开启且需鉴权。不允许「默认公开 + 注释说生产要开」。
2. **错误绝不静默**：`except Exception` 必须 `logger.error(...)` 或显式重抛；禁止 `except: pass`、禁止把失败伪装成成功（参考 webhook 修复）。
3. **对外标识符必须校验**：拼进 SQL/命令的字符串（表名、列名、路径）先过白名单；用户输入一律参数化。
4. **改动必须带测试**：新功能/修 bug 至少 1 个回归测试；CI 红则禁止合并。

---

## 2. Code Review 清单（每条 Comment 必核）

### 安全
- [ ] 新增/修改的 HTTP 端点是否需要鉴权？危险端点是否 `require_role(ADMIN)`？
- [ ] 是否引入任意命令执行 / 任意文件读 / 任意包安装？如有，是否有白名单 + 鉴权 + 沙箱？
- [ ] 用户输入是否进入 SQL/Shell/模板？是否参数化或校验？
- [ ] 密钥是否落入日志或明文落盘？是否走环境变量/密钥库？
- [ ] CORS / 重定向 / 上传 是否受限？

### 正确性
- [ ] 聚合/边界/空值/除零/Nan/Inf 是否处理？
- [ ] 异常路径返回值是否会被误判为成功？
- [ ] 并发/异步是否正确处理（锁、await、cancel）？

### 类型与可维护性
- [ ] 公共函数/方法有类型注解？是否用 `Protocol` 替代 `Any`？
- [ ] 是否新增全局可变单例？能否改为注入？
- [ ] 是否有重复实现可合并？

### 测试
- [ ] 关键逻辑有单测？失败场景有覆盖？
- [ ] 测试是否依赖真实网络/外部服务？（应 mock）

---

## 3. 本地质量门禁（每次提交前跑）

```bash
# lint + 类型 + 测试，三者全绿再 push
python -m ruff check gleanchwah desktop
python -m ruff format --check gleanchwah desktop
python -m mypy gleanchwah
python -m pytest gleanchwah/tests/ -q
```

推荐加 **pre-commit**：

```yaml
# .pre-commit-config.yaml（精简版）
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.6.0
    hooks: [{id: ruff}, {id: ruff-format}]
  - repo: local
    hooks:
      - id: pytest
        name: pytest
        entry: python -m pytest gleanchwah/tests/ -q
        language: system
        pass_filenames: false
```

---

## 4. 提交与分支约定

- 分支：`main`（保护）← `feat/xxx`、`fix/xxx`、`chore/xxx`。
- 提交：Conventional Commits（`feat:`、`fix:`、`refactor:`、`test:`、`chore:`）。
- 合并：PR + 至少 1 人 Review + CI 全绿。禁止直接 push `main`。
- `CODEOWNERS`：核心模块指定 owner，强制领域专家评审。

---

## 5. 类型化目标（季度）

- 全包 `py.typed` 已就位；下一阶段：
  - 公共 API（`UnifiedAgent`、`SQLGenerator`、`Repository`、`PluginManager`、`SSOManager`）补全注解；
  - `mypy` 从 `ignore_missing_imports` 逐步收紧到 `disallow_untyped_defs=true`；
  - CI 中 mypy 失败即红。

---

## 6. 安全红线（触碰即阻断）

- 不得提交硬编码口令/密钥/`admin/admin123` 之类默认凭证。
- 不得新增 `shell=True` 执行用户可控字符串。
- 不得新增 `eval`/`exec` 于不可信输入路径。
- 不得把未鉴权的「安装/写文件/执行」端点暴露为默认公开。

> 违反任一条，CI 应直接 fail，Reviewer 应直接 Request Changes。
