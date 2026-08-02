# 拾遗 (GleanChwah)

> 通用 AI Agent 框架 — 融合 **学习循环** × **插件系统** × **分析引擎**，并提供顶级桌面体验。

GleanChwah 把"自动觅食知识 → 沙箱自验 → 结晶成技能 → 安全合并"的自进化闭环，与开箱即用的 OLAP / 预测 / 异常 / NL2SQL 分析能力，封装进一个 Electron + React 桌面客户端。

## 文档地图

| 文档 | 内容 |
| --- | --- |
| [用户手册](user-guide.md) | 安装、启动、桌面界面、技能 / 智能体 / 知识库 / 学习循环 / 插件的使用 |
| [架构](architecture.md) | 整体分层、外环自进化闭环（L0→L1→L2）、引擎层与设计要点（Mermaid 图） |
| [API 参考](api.md) | 92 个 REST 路由按 12 类分组速查；完整模式见 [OpenAPI 规范](openapi.json) |

## 快速开始

```bash
pip install -e .          # 安装内核
gleanchwah run            # 启动 API（:8765）
cd desktop/ui && npm start   # 启动桌面客户端
```

## 设计原则

- **桌面自包含**：生产环境无需用户单独安装 Python（PyInstaller 冻结运行时）。
- **主题无关 UI**：亮 / 暗 / 跟随系统，组件基于统一 CSS 变量令牌，深色不破版。
- **安全边界**：沙箱执行、密钥保险库、插件隔离、越权提示拦截，合并前必过质量门禁。
- **可演进**：学习循环带不可变溯源（`LineageAudit`），回归自动回滚，默认不强制推送。

> 版本 v0.5.0 · MIT 协议 · [源码](https://gitee.com/koko0200/glean-chwah)
