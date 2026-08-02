# P3-4 贡献者基础扩展指南

> 对应评测报告 P3-4「扩大贡献者基础」。与 `community/COMMUNITY.md`（P2-3 社区运营）互补：本文聚焦「如何把旁观者变成贡献者」。

## 一、现状（v0.8.0）

- 280 次提交中约 94% 来自两位核心开发者
- 社区规模为零（无外部 contributor）
- 代码门槛：Python ≥3.12、27 模块、6.79 万行

## 二、降低贡献门槛（代码侧）

| 举措 | 状态 | 说明 |
|------|------|------|
| 统一 API 入口 `gleanchwah/api.py` | ✅ P1-4 | 贡献者无需通读 9 个 router |
| 可观测性适配层 | ✅ P2-1 | 本地零依赖即可跑通埋点 |
| SDK 便捷入口 `serve_api()` | ✅ P2-2 | `import gleanchwah` 即用 |
| Provider 注册表 | ✅ P3-2 | 新增 LLM 仅加一条 `ProviderSpec` |
| 测试归档策略 | ✅ P2-4 | 历史测试不再干扰新贡献者 |

## 三、运营侧（需人工）

1. **Good First Issue**：每周维护 ≥3 个新手友好 issue
2. **文档即贡献**：允许非代码贡献计入 CONTRIBUTING
3. **Hub 激励**：`community/registry.json` 技能被采用 → Maintainer 推荐标记
4. **Office Hours**：每月最后一个周四公开答疑（见 COMMUNITY.md）
5. **贡献者 spotlight**：在 Release Notes 致谢外部 PR 作者

## 四、度量（月度）

- 新增 contributor 数（非核心两位）
- 合并外部 PR 数
- Good First Issue 转化率
- Hub 注册技能外部占比

## 五、目标

- v1.0.0：至少 5 位外部 contributor
- v1.2.0：外部贡献占比 ≥ 20%

---

*本指南随贡献者生态成长迭代。*
