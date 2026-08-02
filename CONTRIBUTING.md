# 贡献指南 / Contributing to GleanChwah

Thanks for considering contributing! GleanChwah is an open-source AI agent framework targeting a 9.8/10 quality score.

## 行为准则 / Code of Conduct

- Be respectful and constructive
- Use both English and Chinese where helpful (项目主要面向中文用户)
- Follow the [conventional commits](docs/CONVENTIONAL_COMMITS.md) spec

## 开发环境 / Development Setup

```bash
# Clone
git clone https://gitee.com/koko0200/glean-chwah.git
cd glean-chwah

# Create venv + install
python -m venv .venv
.venv/Scripts/activate        # Windows
source .venv/bin/activate     # Linux/macOS
pip install -e ".[dev,doc]"

# Run tests
pytest gleanchwah/tests/ -q

# Code quality
ruff check gleanchwah/
mypy gleanchwah/
```

## 项目结构 / Project Structure

```
gleanchwah/
├── core/          # Runtime — agent, memory, models, skills, orchestrator
├── learning/      # Forage (觅食) + GEP (基因进化)
├── engine/        # OLAP, forecasting, anomaly, visualization
├── rag/           # Hypergraph RAG + FTS5 knowledge base
├── enterprise/    # SSO, billing, audit, rate limit, security headers
├── security/      # RBAC, JWT, audit, vault, nudge, prompt guard
├── multi_tenant/  # Org isolation, row-level security
├── plugin/        # 4-layer plugin security + MCP adapters
├── skills/        # 29 builtin + crystallized skills
├── observability/ # Structured logging, metrics, tracing, degradation
├── i18n/          # Bilingual zh_CN / en_US (154 keys)
├── document/      # DOCX/PDF/Markdown parsing
├── agents/        # Agent preset configs
└── tests/         # pytest suite + chaos resilience
```

## 提交流程 / Pull Request Process

1. **Fork** the repository
2. Create a feature branch: `feat/xxx` or `fix/xxx`
3. Write tests for your changes
4. Run `pytest gleanchwah/tests/ -q` — must be all green
5. Run `ruff check gleanchwah/` — zero warnings
6. Commit with [conventional commit](docs/CONVENTIONAL_COMMITS.md) message
7. Open a PR against `master`

## 代码规范 / Code Style

- **Python 3.12+** with full type hints
- Follow the protocol-based architecture (`gleanchwah/core/protocols.py`)
- Use the unified exception hierarchy (`gleanchwah/core/exceptions.py`)
- All new features must include tests
- All user-facing text must have i18n keys (zh_CN + en_US)
- Follow the logging convention: DEBUG for bootstrap, INFO for operational, WARNING for recoverable, ERROR for failures

## 测试要求 / Testing Requirements

| Type | Target |
|------|--------|
| Unit | ≥ 95% line coverage on core modules |
| Integration | All API endpoints tested |
| Chaos | All 6 resilience vectors pass |
| Regression | Full suite (~1042 tests) green before merge |

## 社区贡献路径 / Community Contribution Paths

除代码 PR 外，社区贡献有三种形式（详见 [community/README.md](community/README.md)）：

### 技能贡献 (Skills)
- 目录：`community/skills/<name>/SKILL.md`
- 模板与流程见 [community/skills/README.md](community/skills/README.md)
- 适合：领域专家、Prompt 工程师（垂直行业技能尤佳）

### 适配器贡献 (Adapters)
- 目录：`community/adapters/mcp/<name>/` 或 `community/adapters/channels/<name>/`
- 模板与流程见 [community/adapters/README.md](community/adapters/README.md)
- 适合：集成开发者（MCP 服务 / 钉钉等新渠道）

### MCP 服务贡献
- MCP（Model Context Protocol）服务以**进程隔离**方式挂载，不走代码级移植
- 贡献方式：在 `community/adapters/mcp/<name>/` 放 `mcp.json` 片段 + README
- **许可红线**：AGPL 项目（Firecrawl、MiroFish）只能 MCP 进程隔离调用，禁止代码入库；详见 [docs/OPEN_SOURCE_LICENSE_GUIDE.md](docs/OPEN_SOURCE_LICENSE_GUIDE.md)

### good-first-issue
- 在 Gitee Issue 搜索 `good-first-issue` 标签
- 推荐：i18n 翻译、技能 references 补充、简单垂直技能、适配器示例

## 安全 / Security

Report vulnerabilities to **security@gleanchwah.dev** — see [SECURITY.md](SECURITY.md).
