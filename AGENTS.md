# AGENTS.md — 拾遗 (GleanChwah) 项目指南

## 项目概述

拾遗 (GleanChwah) 是一个通用 AI Agent 框架，融合学习循环、插件系统、分析引擎。
版本: v0.7.0 | 语言: Python 3.12+ | 许可证: MIT

## 目录结构

```
gleanchwah/           # 核心框架 (345 个 .py 文件)
├── core/             # 核心引擎: FSM状态机, Planner规划器, UIA统一接口
├── agents/           # Agent实现
├── engine/           # 分析引擎: 异常检测, 图表, 预测, OLAP, 质量, 可视化
├── learning/         # 学习循环: forage觅食, GEP基因表达式编程
├── skills/           # 技能系统: builtin内置, crystallized固化
├── community/        # 社区生态: Hub, 去重引擎, registry
├── cli.py            # 命令行入口
├── config.py         # 配置管理
├── types.py          # 类型定义
├── plugin/           # 插件系统 + 适配器
├── gep/              # 基因表达式编程
├── rag/              # 检索增强生成
├── sandbox/          # 代码沙箱
├── security/         # 安全模块
├── observability/    # 可观测性
├── multi_tenant/     # 多租户
├── enterprise/       # 企业级特性
├── integrations/     # 第三方集成
├── im_gateway/       # IM网关
├── speech/           # 语音
├── i18n/             # 国际化
├── document/         # 文档处理
├── interfaces/       # 接口层
├── data/             # 数据层 (FTS5)
├── tests/            # 测试套件 (96 个测试文件)
├── benchmarks/       # 基准测试
├── desktop/          # 桌面服务
└── ui_dist/          # UI前端资源

community/            # 社区资源 (93 个文件)
├── prompts/          # 36 个提示词模板 (10个领域)
├── agents/           # 16 个 Agent 模板
├── workflows/        # 11 个工作流模板
├── packs/            # 8 个技能包
├── mcp-servers/      # 10 个 MCP 服务器配置
├── registry.json     # 社区资源注册表 (81+ 条目)
└── dedup.py          # 多层去重引擎

desktop/              # 桌面应用
├── server/api.py     # FastAPI REST API
└── ui/hub.html       # Hub Web UI

scripts/              # 工具脚本
├── hub_collector.py  # 每日社区搜集器
└── archive/          # 归档脚本

docs/                 # 文档
```

## 开发规范

- 代码规范: ruff (check + format)
- 测试: pytest, 运行命令 `PYTHONPATH=. python -m pytest gleanchwah/tests/ --tb=no -q -p no:warnings`
- CI门禁: ruff check 0 errors + ruff format --check + pytest 全通过
- 导入顺序: core/__init__.py 有循环依赖保护, 不能被 ruff 重排 (noqa: I001)

## 关键配置

- DeepSeek API: 用于 LLM 调用
- 配置文件: .env (含敏感凭证, 不提交到 git)
- Gitee 仓库: https://gitee.com/koko0200/glean-chwah.git
