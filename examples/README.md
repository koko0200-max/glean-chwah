# GleanChwah Examples Cookbook

Short, runnable scripts demonstrating every major subsystem of the
GleanChwah AI Agent framework. Each file is self-contained, under 80
lines, and starts with a docstring explaining what it does and what
output to expect.

## Setup

```bash
# From the repository root
pip install -e .            # core framework
cp .env.example .env        # 模板中已使用 GLEANCHWAH_* 前缀，填入你的 key
export GLEANCHWAH_LLM_API_KEY=sk-...   # DeepSeek-compatible key
```

- Examples marked **offline** need **no API key**.
- LLM examples accept `GLEANCHWAH_EXAMPLE_PROVIDER=mock` to run without
  a key (mock provider returns canned responses).
- RAG examples need extras: `pip install chromadb sentence-transformers rank-bm25`
  (without them they still run, degrading to hash embeddings + vector-only search).

Run any example from the repository root:

```bash
python examples/quickstart/01_hello_agent.py
```

> Some examples create scratch files like `_example_skills.db` in the
> current directory — safe to delete at any time.

## Index

### quickstart/ — first steps

| Example | Shows | Needs LLM key |
|---|---|---|
| [01_hello_agent.py](quickstart/01_hello_agent.py) | `bootstrap()` + `UnifiedAgent.run()` | yes (or mock) |
| [02_streaming_chat.py](quickstart/02_streaming_chat.py) | `run_stream()` token streaming | yes (or mock) |
| [03_skill_invocation.py](quickstart/03_skill_invocation.py) | Forcing a specific skill via `SkillSystem` | no |
| [04_multi_turn.py](quickstart/04_multi_turn.py) | Conversation history, `reset_history()` | yes (or mock) |

### agents/ — multi-agent management

| Example | Shows | Needs LLM key |
|---|---|---|
| [01_create_custom_agent.py](agents/01_create_custom_agent.py) | `AgentConfig` + `AgentManager.create()` | no |
| [02_agent_switching.py](agents/02_agent_switching.py) | `switch()` / `current_agent()` / capability lookup | no |
| [03_orchestrator_basic.py](agents/03_orchestrator_basic.py) | `OrchestratorAgent.execute()` task decomposition | yes |
| [04_expert_kit_apply.py](agents/04_expert_kit_apply.py) | `ExpertKits.apply()` skill bundles | no |

### skills/ — the skill system

| Example | Shows | Needs LLM key |
|---|---|---|
| [01_list_skills.py](skills/01_list_skills.py) | `scan_directory()`, `list()`, `find()` | no |
| [02_calculator_demo.py](skills/02_calculator_demo.py) | Built-in calculator (safe AST eval) | no |
| [03_code_execution_demo.py](skills/03_code_execution_demo.py) | Sandboxed subprocess code execution | no |
| [04_custom_skill_creation.py](skills/04_custom_skill_creation.py) | `Skill` dataclass + `register()` + lifecycle | no |

### rag/ — retrieval-augmented generation

| Example | Shows | Extras |
|---|---|---|
| [01_create_kb.py](rag/01_create_kb.py) | `KBConfig` + `KBManager.create_kb()` | chromadb |
| [02_ingest_documents.py](rag/02_ingest_documents.py) | `add_file()` / `add_text()` ingestion | chromadb |
| [03_semantic_search.py](rag/03_semantic_search.py) | Hybrid vector+BM25 `search()` | chromadb |

### analytics/ — data analysis engine

| Example | Shows | Extras |
|---|---|---|
| [01_olap_drill.py](analytics/01_olap_drill.py) | `DataCube` drill / pivot / rank | pandas |
| [02_sql_generation.py](analytics/02_sql_generation.py) | NL→SQL `SQLGenerator` + validation | — |
| [03_anomaly_detection.py](analytics/03_anomaly_detection.py) | zscore + rules + isolation forest | pandas, sklearn |

### plugins/ — extending the framework

| Example | Shows | Needs network |
|---|---|---|
| [01_use_builtin_plugin.py](plugins/01_use_builtin_plugin.py) | Discover → load → activate lifecycle | no |
| [02_install_from_pip.py](plugins/02_install_from_pip.py) | `install_from_pip()` / plugin index | optional |
| [03_simple_custom_plugin.py](plugins/03_simple_custom_plugin.py) | Minimal `BasePlugin` with events | no |

Full plugin *packages* (manifest + code) also live here:
[`data_quality_gate/`](plugins/data_quality_gate),
[`report_scheduler/`](plugins/report_scheduler),
[`supply_chain_monitor/`](plugins/supply_chain_monitor).

## Conventions

- **Environment first**: no API keys in code — everything reads
  `GLEANCHWAH_*` environment variables (see `.env.example`).
- **Scratch databases**: examples that need SQLite use local
  `_example_*.db` files instead of touching `~/.gleanchwah/`.
- **Fail helpfully**: every script wraps `main()` in try/except and
  prints a hint about the most likely fix.
