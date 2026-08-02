# P3-3 移动端 App 蓝图

> 对应评测报告 P3-3「移动端 App」。本文档为设计草案，非代码实现。

## 一、目标

开发 iOS / Android 客户端，让用户在移动场景中使用 GleanChwah 的 Agent 对话、技能触发、供应链看板查看。

## 二、技术选型（建议）

| 方案 | 说明 | 取舍 |
|------|------|------|
| React Native / Expo | 复用桌面端 React 组件经验 | ✅ 团队熟悉，推荐 |
| Flutter | 性能优，但需 Dart 新栈 | ⚪ 备选 |
| 纯 Web PWA | 最低成本，但能力受限（推送/离线） | 🟡 MVP 阶段可用 |

## 三、架构复用

- 后端：复用 `gleanchwah/api.py` 统一入口（P1-4）+ `Dockerfile.api`（P1-3）
- 多通道：复用 `desktop/server/multi_channel.py`（已有多通道抽象）
- 认证：复用 `enterprise/sso_routes.py`
- 状态：复用 Zustand 思路（移动端可用同类轻量 store）

## 四、MVP 范围

1. Agent 对话（流式，SSE）
2. 技能市场浏览 / 安装
3. 供应链看板只读视图
4. 推送通知（任务完成 / 异常）

## 五、里程碑

- v1.2.0：PWA 版（最低成本验证需求）
- v1.3.0：React Native 原生壳
- v1.4.0：iOS / Android 上架

---

*本蓝图随移动战略演进而迭代。*
