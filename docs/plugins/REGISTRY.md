# 🧩 GleanChwah 插件注册表

> 拾遗 (GleanChwah) 社区插件索引

想上架你的插件？只需 [提交一个 PR](SUBMIT.md) 在下表加一行即可。

## 📦 官方插件（随主仓库发布）

| 插件 | 作者 | 安装 | 描述 | 类别 |
|:---:|:---:|:---:|------|:---:|
| olap-analytics | @koko0200 | `gleanchwah plugin install olap-analytics` | OLAP 多维分析引擎（drill/pivot/rank/compare） | analytics |
| data-quality-gate | @koko0200 | `gleanchwah plugin install data-quality-gate` | 数据质量检查门控（完整性/一致性/准确性） | data |
| report-scheduler | @koko0200 | `gleanchwah plugin install report-scheduler` | 定时报告生成与分发 | automation |
| supply-chain-monitor | @koko0200 | `gleanchwah plugin install supply-chain-monitor` | 供应链指标监控（缺货/运费/告警）| domain |
| mcp-echo-server | @koko0200 | `gleanchwah plugin install mcp-echo-server` | MCP 协议示例：echo 测试服务器 | integration |
| jwt-auth | @koko0200 | `gleanchwah plugin install jwt-auth` | JWT 认证集成（含刷新令牌）| security |
| prometheus-exporter | @koko0200 | `gleanchwah plugin install prometheus-exporter` | Prometheus 指标导出（QPS/延迟/错误率）| observability |
| slack-notifier | @koko0200 | `gleanchwah plugin install slack-notifier` | Slack 通知推送（事件订阅 + 消息模板）| integration |
| wechat-work-bot | @koko0200 | `gleanchwah plugin install wechat-work-bot` | 企业微信机器人推送（适配中国市场）| integration |
| dingtalk-notifier | @koko0200 | `gleanchwah plugin install dingtalk-notifier` | 钉钉机器人推送 | integration |

## 🌟 社区插件（第三方贡献）

> 📝 等待第一批社区贡献者提交！查看 [SUBMIT.md](SUBMIT.md) 了解上架流程。

| 插件 | 作者 | 安装 | 描述 | 类别 | 状态 |
|:---:|:---:|:---:|------|:---:|:---:|
| *暂无* | — | — | 成为第一个上架社区插件的贡献者！🎉 | — | 🟡 招募中 |

## 🔌 内置 Expert Kits（不需要安装）

Expert Kits 是预设技能组合，开箱即用：

| Kit | 包含技能 | 适用场景 |
|:---:|----------|----------|
| `data-analyst` | calculator, code-execution, data-table, chart-gen | 数据分析师 |
| `developer` | code-execution, file-operations, regex-tool, json-yaml-editor | 软件开发者 |
| `doc-engineer` | doc-processing, pdf-processing, markdown-render, file-format-convert | 文档工程师 |
| `pm` | calendar, notes, scheduled-tasks, email | 项目经理 |
| `ops` | network-diag, system-info, log-analyzer, scheduled-tasks | 运维工程师 |
| `operator` | email, calendar, notes, scheduled-tasks | 运营 |
| `supply-chain` | data-table, code-execution, chart-gen, log-analyzer | 供应链分析师 |

使用方式：
```bash
gleanchwah kit apply data-analyst    # CLI
# 或在代码中：
from gleanchwah.skills import ExpertKits
expert_kits.apply('data-analyst', skill_system)
```

## 🛒 上架你的插件

详见 [SUBMIT.md](SUBMIT.md)。流程：

1. Fork 仓库
2. 在下表添加一行（含你的插件信息）
3. 提交 PR（标签 `plugin-registry`）
4. 维护者 7 天内审核通过即合并

## 🏷️ 插件分类索引

- **analytics**：分析、统计、可视化
- **automation**：调度、批处理、工作流
- **data**：数据处理、ETL、质量检查
- **domain**：垂直行业（供应链/金融/医疗）
- **integration**：第三方集成（Slack/微信/钉钉）
- **observability**：监控、日志、追踪
- **security**：认证、加密、审计

## 📊 注册表统计

- 官方插件：**10**
- 社区插件：**0**（🎯 目标 6 个月内 ≥ 20）
- Expert Kits：**7**
- 总计：**17**

---

*最后更新：2026-07-28*  
*下一次审核：2026-08-15*