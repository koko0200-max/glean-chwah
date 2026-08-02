---
title: Governance Model
version: v0.7.0
date: 2026-07-25
status: stable
scope: governance
---

# 治理模型 (Governance)

> 拾遗 (GleanChwah) 项目治理框架

---

## 角色与职责

### 项目所有者 (Owner)

- **koko0200**
- 职责：最终决策权、发布审批、方向把控

### 核心维护者 (Core Maintainers)

- 当前：koko0200
- 职责：代码审查、合并 PR、架构决策
- 加入方式：持续贡献 3 个月以上 + 所有者邀请

### 贡献者 (Contributors)

- 任何提交 PR 并被合并的开发者
- 职责：提交 Issue、PR、文档改进

---

## 决策流程

| 决策类型 | 流程 | 决策者 |
|:------|:-----|:------|
| 日常代码合并 | PR + 1 个维护者审查通过 | 核心维护者 |
| 架构变更 | RFC 文档 + 讨论 + 所有者批准 | 所有者 |
| 新适配器加入 | 提案 Issue + 兼容性审查 | 核心维护者 |
| 许可证变更 | 必须所有者批准 | 所有者 |
| 发布新版本 | 质量门控全部通过 + 所有者批准 | 所有者 |

---

## 行为准则 (Code of Conduct)

本项目遵循 [Contributor Covenant v2.1](https://www.contributor-covenant.org/version/2/1/code_of_conduct/)。

核心原则：
1. 尊重与包容
2. 建设性反馈
3. 聚焦技术问题
4. 禁止骚扰与歧视

---

## 发布流程

1. 质量门控全部通过（测试 / lint / 安全扫描）
2. CHANGELOG 更新
3. 打 Tag（语义化版本：vMAJOR.MINOR.PATCH）
4. 发布说明
5. 所有者最终批准

---

*最后更新：2026-07-25*
