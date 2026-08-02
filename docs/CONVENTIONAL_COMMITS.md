# Conventional Commits（§5.8）

团队统一采用 [Conventional Commits](https://www.conventionalcommits.org/)
规范，便于自动生成 CHANGELOG、关联 CI 与代码评审路由。

## 格式

```
<type>(<scope>): <subject>

<body>            # 可选，说明「为什么」
<footer>         # 可选，如 BREAKING CHANGE / 关联 issue
```

## Type 对照表

| type | 含义 | 示例 |
|---|---|---|
| `feat` | 新功能 | `feat(engine): add EXPLAIN precheck` |
| `fix` | 缺陷修复 | `fix(olap): guard div-by-zero in pct` |
| `security` | 安全修复 | `security(plugin): static scan before install` |
| `perf` | 性能优化 | `perf(rag): fuse vector+BM25 via RRF` |
| `refactor` | 重构（无行为变化） | `refactor(core): lazy import engine package` |
| `test` | 测试补充 | `test(webhook): HMAC sign/verify roundtrip` |
| `docs` | 文档 | `docs(adr): plugin security model` |
| `chore` | 构建/工具 | `chore(ci): add ruff+mypy quality gate` |

## 规则（硬约束）

- subject 使用**祈使句、小写开头、不加句号**，≤ 72 字符。
- 安全相关改动 **必须** 用 `security` 或 `fix` 并关联 issue。
- 破坏性变更在 footer 写 `BREAKING CHANGE: <说明>`。
- 一次提交只做一类事情；混改请拆分。

## 与 CODEOWNERS / CI 的关系

- 命中 `security/`、`core/plugin_manager.py`、`desktop/server/` 的提交，
  按 `CODEOWNERS` 必须由 @koko0200 评审通过。
- CI（`quality-gate.yml`）对每次 push 跑 ruff + mypy + pytest，
  不通过禁止合并。
