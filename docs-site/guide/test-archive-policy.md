# 测试归档清理策略（P2-4）

> 对应评测报告 P2-4「清理测试归档」。本文档明确 `gleanchwah/tests/_archive` 与 `gleanchwah/tests/chaos` 的处置原则。

## 背景

- `_archive/`：共 9 个文件，为历史迭代中临时归档的测试（不再纳入 pytest 收集，已由 `pyproject.toml` 的 `norecursedirs = ["scripts", "node_modules", "_archive"]` 排除）
- `chaos/`：共 4 个文件，混沌/故障注入测试，运行成本高，默认不参与常规 CI

## 处置原则

1. **保留但隔离**：两类目录默认保留，避免历史覆盖测试丢失，但不计入常规 `pytest` 收集（通过 `norecursedirs` 实现）
2. **显式运行**：需要回归历史场景时，用 `pytest gleanchwah/tests/_archive --no-cov` 或 `pytest gleanchwah/tests/chaos`
3. **季度评审**：每进入一个新 minor 版本，由 Maintainer 评审一次——可删除明显过期的归档，或迁移仍有价值的用例回主测试树
4. **迁移优于删除**：若某归档用例仍验证有效逻辑，应重构后迁入 `gleanchwah/tests/<module>/` 对应模块，而非直接删除

## 操作命令

```bash
# 仅运行归档回归
pytest gleanchwah/tests/_archive -q

# 仅运行混沌测试（建议本地或专用 CI 节点）
pytest gleanchwah/tests/chaos -q

# 统计归档规模
find gleanchwah/tests/_archive -name "*.py" | wc -l
find gleanchwah/tests/chaos -name "*.py" | wc -l
```

## 当前状态（v0.8.0）

| 目录 | 文件数 | 决议 |
|------|--------|------|
| `gleanchwah/tests/_archive` | 9 | 保留隔离，季度评审 |
| `gleanchwah/tests/chaos` | 4 | 保留隔离，专用 CI 运行 |

---

*本报告随归档规模变化更新。如文件数连续两个季度为零增长且无引用，建议整体删除。*
