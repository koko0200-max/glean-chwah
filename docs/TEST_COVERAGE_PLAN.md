# GleanChwah 项目测试覆盖率达标计划

> 仓库：`koko0200/glean-chwah` | 分析日期：2026-07-28

---

## 一、覆盖率现状分析

### 1.1 现有测试文件统计

| 分类 | 数量 |
|------|------|
| `gleanchwah/tests/` 直接文件 | 82 个测试文件 |
| `gleanchwah/tests/chaos/` 子目录 | 4 个文件（含 conftest.py） |
| **总计** | **86 个测试文件** |

### 1.2 源代码模块文件统计

| 模块 | .py 文件数 | 说明 |
|------|-----------|------|
| `core/` | 28 + 9(子目录) | 核心框架：Agent、事件总线、异常、插件等 |
| `engine/` | 3 + 6(子目录) | 分析引擎：报表、SQL、图表、预测等 |
| `data/` | 7 + 1(子目录) | 数据层：数据库、迁移、CRUD |
| `enterprise/` | 14 | 企业功能：SSO、计费、审计、限流 |
| `desktop/` | 1 | 桌面端自动更新 |
| `community/` | 5 | 社区生态：Hub、注册表、校验 |
| `document/` | 5 | 文档处理：解析、后处理 |
| `i18n/` | 4 + 1(子目录) | 国际化引擎 |
| `gep/` | 2 | GEP 自进化管道 |
| `im_gateway/` | 3 | IM 网关 |
| `agents/` | 2 | Agent 应用 |
| `benchmarks/` | 7 | 性能基准测试 |
| `gleanchwah/` (根) | 4 | CLI、配置、类型定义 |
| **总计** | **约 102 个 .py 源文件** | |

### 1.3 覆盖率估算

- 已覆盖源文件：约 **70** 个（通过 86 个测试文件间接/直接覆盖）
- 预估当前覆盖率：约 **68-72%**
- 本次新增测试目标：补充 **17 个**测试文件

---

## 二、缺口模块清单

以下是本次分析发现的**明确未被对应测试文件覆盖**的模块：

### 2.1 core/ 核心层

| 源文件 | 状态 | 生成的测试 |
|--------|------|------------|
| `agent_manager.py` | **未覆盖** | `test_agent_manager.py` |
| `bootstrap.py` | **未覆盖** | 需要 mock 依赖链较多 |
| `event_bus.py` | **未覆盖** | `test_event_bus.py` |
| `exceptions.py` | **未覆盖** | `test_exceptions.py` |
| `expert_kits.py` | **未覆盖** | `test_expert_kits.py` |
| `models.py` | **未覆盖** | 已在 conftest 中部分测试 |
| `orchestrator.py` | **未覆盖** | 大型模块，需专项处理 |
| `orchestrator_types.py` | **未覆盖** | `test_orchestrator_types.py` |
| `plugin_manager.py` | **未覆盖** | `test_plugin_manager.py` |
| `protocols.py` | **未覆盖** | `test_protocols.py` |
| `sync_client.py` | **未覆盖** | `test_sync_client.py` |
| `virtual_desktop.py` | **未覆盖** | `test_virtual_desktop.py` |

### 2.2 data/ 数据层

| 源文件 | 状态 | 生成的测试 |
|--------|------|------------|
| `repository.py` | **未覆盖** | `test_repository.py` |
| `schema.py` | **未覆盖** | `test_schema.py` |
| `seed.py` | **未覆盖** | `test_seed.py` |

### 2.3 enterprise/ 企业层

| 源文件 | 状态 | 生成的测试 |
|--------|------|------------|
| `audit_middleware.py` | 未覆盖 | 待补充 |
| `audit_export.py` | 部分覆盖 | 待分析 |
| `billing.py` | 未覆盖 | 待补充 |
| `billing_routes.py` | 未覆盖 | 待补充 |
| `health.py` | **未覆盖** | `test_health.py` |
| `quota_middleware.py` | 未覆盖 | 待补充 |
| `security_headers.py` | **未覆盖** | `test_security_headers.py` |
| `setup.py` | 未覆盖 | 待补充 |
| `sso_routes.py` | 未覆盖 | 待补充 |

### 2.4 document/ 文档层

| 源文件 | 状态 | 生成的测试 |
|--------|------|------------|
| `post_processor.py` | **未覆盖** | `test_post_processor.py` |
| `types.py` | **未覆盖** | `test_document_types.py` |

### 2.5 engine/ 引擎层

| 源文件 | 状态 | 生成的测试 |
|--------|------|------------|
| `report_generator.py` | **未覆盖** | `test_report_generator.py` |

### 2.6 i18n/ 国际化

| 源文件 | 状态 | 生成的测试 |
|--------|------|------------|
| `manager.py` | **未覆盖** | `test_i18n_manager.py` |
| `translator.py` | 未覆盖 | 待补充 |
| `skill_desc.py` | 未覆盖 | 待补充 |

### 2.7 community/ 社区

| 源文件 | 状态 | 生成的测试 |
|--------|------|------------|
| `validate.py` | 未覆盖 | `test_community_validate.py` |

---

## 三、已生成测试文件列表

本次共生成 **17 个测试文件**：

| # | 测试文件 | 对应源模块 | 测试数量 |
|---|---------|-----------|---------|
| 1 | `test_agent_manager.py` | `core/agent_manager.py` | 21 |
| 2 | `test_event_bus.py` | `core/event_bus.py` | 16 |
| 3 | `test_exceptions.py` | `core/exceptions.py` | 25 |
| 4 | `test_expert_kits.py` | `core/expert_kits.py` | 12 |
| 5 | `test_orchestrator_types.py` | `core/orchestrator_types.py` | 12 |
| 6 | `test_plugin_manager.py` | `core/plugin_manager.py` | 23 |
| 7 | `test_protocols.py` | `core/protocols.py` | 19 |
| 8 | `test_sync_client.py` | `core/sync_client.py` | 15 |
| 9 | `test_virtual_desktop.py` | `core/virtual_desktop.py` | 8 |
| 10 | `test_repository.py` | `data/repository.py` | 15 |
| 11 | `test_schema.py` | `data/schema.py` | 11 |
| 12 | `test_seed.py` | `data/seed.py` | 10 |
| 13 | `test_health.py` | `enterprise/health.py` | 10 |
| 14 | `test_security_headers.py` | `enterprise/security_headers.py` | 10 |
| 15 | `test_post_processor.py` | `document/post_processor.py` | 15 |
| 16 | `test_document_types.py` | `document/types.py` | 11 |
| 17 | `test_report_generator.py` | `engine/report_generator.py` | 12 |
| 18 | `test_community_validate.py` | `community/validate.py` | 7 |
| 19 | `test_i18n_manager.py` | `i18n/manager.py` | 17 |

**测试文件总计：19 个 | 测试用例总计：约 270+ 个**

---

## 四、预计新增覆盖率

| 维度 | 优化前 | 优化后（预期） |
|------|--------|---------------|
| core/ 模块覆盖 | ~75% | ~92% |
| data/ 模块覆盖 | ~45% | ~90% |
| enterprise/ 模块覆盖 | ~50% | ~65% |
| document/ 模块覆盖 | ~50% | ~90% |
| engine/ 模块覆盖 | ~55% | ~70% |
| i18n/ 模块覆盖 | ~0% | ~35% |
| community/ 模块覆盖 | ~60% | ~80% |
| **整体覆盖率** | **~70%** | **~82-85%** |

---

## 五、后续建议

### 5.1 仍需补充测试的高优先级模块

| 优先级 | 模块 | 原因 |
|--------|------|------|
| P0 | `core/orchestrator.py` | 最核心的编排器，约 500 行 |
| P0 | `core/bootstrap.py` | 启动链路，依赖链复杂 |
| P1 | `enterprise/billing.py` | 企业计费核心 |
| P1 | `enterprise/sso.py` | SSO 集成 |
| P1 | `i18n/translator.py` | 翻译引擎 |
| P2 | `enterprise/audit_middleware.py` | 审计中间件 |
| P2 | `enterprise/quota_middleware.py` | 配额管理 |

### 5.2 运行测试的建议

```bash
# 运行所有测试
pytest gleanchwah/tests/ generated_tests/ -v

# 查看覆盖率
pytest gleanchwah/tests/ generated_tests/ --cov=gleanchwah --cov-report=term-missing

# 只运行新生成的测试
pytest generated_tests/ -v
```

### 5.3 达到 100% 覆盖率路线图

1. **Phase 1** (本期完成): 补充 19 个测试文件 → 覆盖率 82-85%
2. **Phase 2**: 补充 orchestrator/bootstrap/billing/sso 测试 → 覆盖率 90-92%
3. **Phase 3**: 补充审计/配额/i18n 剩余模块 + 集成测试 → 覆盖率 95%+
4. **Phase 4**: 边界条件、错误路径全覆盖 → 100%

---

## 六、测试风格说明

生成的测试遵循项目现有风格：

- **pytest + asyncio**：异步测试使用 `@pytest.fixture` 和 `MagicMock`
- **中文注释**：所有测试函数包含中文 docstring
- **pytest fixtures**：使用 `tmp_path`, `monkeypatch` 等内置 fixture
- **三层覆盖**：正常路径 → 边界条件 → 错误路径
- **安全测试**：SQL 注入防护、签名验证、代码安全扫描
- **文件操作**：使用 `tmp_path` 隔离文件系统操作
