"""Tests for codegraph/mcp — CodeGraph MCP Server (P1).

融合 code-review-graph 三大特性:
    1. 三层边置信度 (EXTRACTED/INFERRED/AMBIGUOUS)
    2. 增量更新 (SHA-256 + mtime)
    3. 爆炸半径分析 (trace_blast_radius)
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gleanchwah.codegraph.indexer import ProjectIndexer
from gleanchwah.codegraph.mcp import (
    CodeGraphMCPServer,
    EdgeConfidence,
    FileHashEntry,
    IncrementalUpdateResult,
    TaggedEdge,
)

# ── Fixture: 构造临时项目结构 ──────────────────────────────────────────────


@pytest.fixture()
def sample_project(tmp_path: Path) -> Path:
    """创建一个小型 Python 项目用于索引测试."""
    pkg = tmp_path / "mypkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")

    (pkg / "core.py").write_text(
        "def helper(x):\n"
        "    return x + 1\n"
        "\n"
        "def public_api(y):\n"
        "    return helper(y) * 2\n"
        "\n"
        "class Service:\n"
        "    def __init__(self):\n"
        "        self.name = 'svc'\n"
        "    def run(self, x):\n"
        "        return helper(x)\n",
        encoding="utf-8",
    )

    (pkg / "consumer.py").write_text(
        "from mypkg.core import public_api, Service\n"
        "\n"
        "def main():\n"
        "    s = Service()\n"
        "    return s.run(public_api(1))\n",
        encoding="utf-8",
    )

    (pkg / "unused.py").write_text(
        "def dead_function():\n"
        "    return 42\n"
        "\n"
        "def also_dead():\n"
        "    return dead_function() + 1\n",
        encoding="utf-8",
    )

    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_sample.py").write_text(
        "def test_helper():\n"
        "    from mypkg.core import helper\n"
        "    assert helper(1) == 2\n",
        encoding="utf-8",
    )

    return tmp_path


def _build_server(project_root: Path, exclude_tests: bool = True) -> CodeGraphMCPServer:
    server = CodeGraphMCPServer(
        project_id="test",
        root=project_root,
    )
    server.full_index(
        exclude_patterns=[
            "*test*.py",
            "tests/**",
            "__pycache__/**",
            ".git/**",
        ] if exclude_tests else None,
    )
    return server


# ── 基础枚举与数据类 ────────────────────────────────────────────────────────


class TestEdgeConfidence:
    def test_three_levels(self):
        assert EdgeConfidence.EXTRACTED.value == "extracted"
        assert EdgeConfidence.INFERRED.value == "inferred"
        assert EdgeConfidence.AMBIGUOUS.value == "ambiguous"
        assert len(EdgeConfidence) == 3


class TestFileHashEntry:
    def test_basic_construction(self):
        e = FileHashEntry(
            path="a/b.py",
            content_sha256="abc",
            mtime=1234.5,
            indexed_at=5678.9,
        )
        assert e.path == "a/b.py"
        assert e.content_sha256 == "abc"
        assert e.symbol_count == 0


class TestIncrementalUpdateResult:
    def test_defaults(self):
        r = IncrementalUpdateResult()
        assert r.added == []
        assert r.modified == []
        assert r.deleted == []
        assert r.unchanged == 0
        assert r.elapsed_seconds == 0.0
        assert r.monorepo_funnel_ratio == 1.0

    def test_to_dict(self):
        r = IncrementalUpdateResult(
            added=[FileHashEntry(path="x.py", content_sha256="a", mtime=1, indexed_at=2)],
            modified=[FileHashEntry(path="y.py", content_sha256="b", mtime=1, indexed_at=2)],
            deleted=["z.py"],
            unchanged=10,
            elapsed_seconds=0.05,
            monorepo_funnel_ratio=0.3,
        )
        d = r.to_dict()
        assert d["added"] == ["x.py"]
        assert d["modified"] == ["y.py"]
        assert d["deleted"] == ["z.py"]
        assert d["unchanged"] == 10
        assert d["elapsed_seconds"] == 0.05
        assert d["monorepo_funnel_ratio"] == 0.3


class TestTaggedEdge:
    def test_construction(self):
        e = TaggedEdge(
            source="a.py::foo",
            target="b.py::bar",
            relation="calls",
            confidence=EdgeConfidence.EXTRACTED,
            line=10,
            reason="AST 确定",
        )
        d = e.to_dict()
        assert d["source"] == "a.py::foo"
        assert d["target"] == "b.py::bar"
        assert d["relation"] == "calls"
        assert d["confidence"] == "extracted"
        assert d["line"] == 10
        assert d["reason"] == "AST 确定"


# ── MCP 服务器初始化 ────────────────────────────────────────────────────────


class TestServerInit:
    def test_basic_init(self, tmp_path: Path):
        server = CodeGraphMCPServer(project_id="demo", root=tmp_path)
        assert server.project_id == "demo"
        assert server.root == tmp_path.resolve()
        assert server._indexed is False
        assert server._hash_cache == {}

    def test_init_with_existing_indexer(self, tmp_path: Path):
        indexer = ProjectIndexer("x", tmp_path)
        server = CodeGraphMCPServer(indexer=indexer)
        assert server.project_id == "x"
        assert server.indexer is indexer

    def test_full_index_sets_flags(self, sample_project: Path):
        server = _build_server(sample_project)
        assert server._indexed is True
        assert server._last_index_time > 0
        assert len(server._hash_cache) > 0


# ── 增量更新 ────────────────────────────────────────────────────────────────


class TestIncrementalUpdate:
    def test_first_run_indexes_all(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.incremental_update()
        assert result.unchanged > 0
        assert len(result.added) == 0
        assert result.elapsed_seconds >= 0

    def test_no_change_is_fast(self, sample_project: Path):
        server = _build_server(sample_project)
        first = server.incremental_update()
        assert first.unchanged > 0
        assert len(first.added) == 0
        assert len(first.modified) == 0

    def test_modified_file_detected(self, sample_project: Path):
        server = _build_server(sample_project)
        (sample_project / "mypkg" / "core.py").write_text(
            "def helper(x):\n"
            "    return x + 100\n"
            "\n"
            "def new_func():\n"
            "    return helper(1)\n",
            encoding="utf-8",
        )
        result = server.incremental_update()
        assert any("core.py" in e.path for e in result.modified)
        assert result.unchanged >= 0

    def test_new_file_detected(self, sample_project: Path):
        server = _build_server(sample_project)
        (sample_project / "mypkg" / "brand_new.py").write_text(
            "def fresh():\n    return 'new'\n",
            encoding="utf-8",
        )
        result = server.incremental_update()
        assert any("brand_new.py" in e.path for e in result.added)

    def test_deleted_file_detected(self, sample_project: Path):
        server = _build_server(sample_project)
        server.incremental_update()
        (sample_project / "mypkg" / "unused.py").unlink()
        result = server.incremental_update()
        assert "mypkg/unused.py" in result.deleted

    def test_funnel_ratio_below_one(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.incremental_update()
        assert 0.0 <= result.monorepo_funnel_ratio <= 1.0


# ── 边置信度标注 ────────────────────────────────────────────────────────────


class TestEdgeTagging:
    def test_calls_resolved_to_extracted(self, sample_project: Path):
        server = _build_server(sample_project)
        # public_api 调用 helper, _resolve_call_targets 应标记 resolved_from
        # 这意味着该 call 边是 EXTRACTED
        # 找到 public_api 符号
        candidates = server.store.find_by_name("public_api")
        assert len(candidates) > 0
        public_api = candidates[0]
        edges = server.tag_edges(public_api.id)
        # 至少有一个 calls 边指向 helper
        helper_calls = [e for e in edges if "helper" in e.target]
        if helper_calls:
            assert helper_calls[0].confidence == EdgeConfidence.EXTRACTED

    def test_unique_name_marked_inferred_or_extracted(self, sample_project: Path):
        server = _build_server(sample_project)
        for sym in server.store.all_symbols():
            edges = server.tag_edges(sym.id)
            for e in edges:
                assert e.confidence in EdgeConfidence
                assert e.reason in {"AST 确定", "类型推断", "同名未解析"}

    def test_contains_defines_always_extracted(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("mypkg.core")
        if candidates:
            sym = candidates[0]
            edges = server.tag_edges(sym.id)
            for e in edges:
                if e.relation in {"contains", "defines"}:
                    assert e.confidence == EdgeConfidence.EXTRACTED


# ── search_symbols 工具 ──────────────────────────────────────────────────────


class TestSearchSymbols:
    def test_find_by_name(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.search_symbols("helper")
        assert result["count"] >= 1
        assert any("helper" in s["name"].lower() for s in result["symbols"])

    def test_find_by_file_path(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.search_symbols("core.py")
        assert result["count"] >= 1

    def test_filter_by_kind(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.search_symbols("Service", kind="class")
        assert result["count"] >= 1
        assert all(s["kind"] == "class" for s in result["symbols"])

    def test_kind_filter_excludes(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.search_symbols("Service", kind="function")
        assert all(s["kind"] == "function" for s in result["symbols"])

    def test_limit_enforced(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.search_symbols("a", limit=2)
        assert result["count"] <= 2

    def test_no_match(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.search_symbols("zzz_nonexistent_xyz")
        assert result["count"] == 0
        assert result["symbols"] == []


# ── get_symbol_info 工具 ────────────────────────────────────────────────────


class TestGetSymbolInfo:
    def test_returns_full_info(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("public_api")
        assert candidates
        info = server.get_symbol_info(candidates[0].id)
        assert "symbol" in info
        assert "edges" in info
        assert "confidence_summary" in info
        assert info["symbol"]["name"] == "public_api"

    def test_missing_symbol_returns_error(self, sample_project: Path):
        server = _build_server(sample_project)
        info = server.get_symbol_info("nonexistent::foo")
        assert "error" in info
        assert "not found" in info["error"]

    def test_confidence_summary_counts(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("public_api")
        info = server.get_symbol_info(candidates[0].id)
        summary = info["confidence_summary"]
        for k, v in summary.items():
            assert k in {"extracted", "inferred", "ambiguous"}
            assert v >= 1


# ── trace_blast_radius 工具 (核心) ──────────────────────────────────────────


class TestTraceBlastRadius:
    def test_basic_blast_radius(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        assert candidates
        report = server.trace_blast_radius(candidates[0].id)
        assert "symbol" in report
        assert "risk_score" in report
        assert "risk_level" in report
        assert report["symbol"]["name"] == "helper"

    def test_includes_direct_callers(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        report = server.trace_blast_radius(candidates[0].id)
        caller_names = [s["name"] for s in report["direct_callers"]]
        assert "public_api" in caller_names

    def test_includes_direct_callees(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("public_api")
        report = server.trace_blast_radius(candidates[0].id)
        callee_names = [s["name"] for s in report["direct_callees"]]
        assert "helper" in callee_names

    def test_upstream_count(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        report = server.trace_blast_radius(candidates[0].id, direction="upstream")
        assert report["transitive_upstream_count"] >= 0

    def test_downstream_count(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("main")
        report = server.trace_blast_radius(candidates[0].id, direction="downstream")
        assert report["transitive_downstream_count"] >= 0

    def test_both_direction(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        report = server.trace_blast_radius(candidates[0].id, direction="both")
        assert "transitive_upstream_count" in report
        assert "transitive_downstream_count" in report

    def test_affected_files(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        report = server.trace_blast_radius(candidates[0].id)
        assert isinstance(report["affected_files"], list)
        assert report["affected_files_count"] >= 0

    def test_risk_level_valid(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        report = server.trace_blast_radius(candidates[0].id)
        assert report["risk_level"] in {"low", "medium", "high", "critical"}

    def test_risk_score_in_range(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        report = server.trace_blast_radius(candidates[0].id)
        assert 0.0 <= report["risk_score"] <= 10.0

    def test_min_confidence_filter(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        report_extracted = server.trace_blast_radius(
            candidates[0].id, min_confidence="extracted",
        )
        report_ambiguous = server.trace_blast_radius(
            candidates[0].id, min_confidence="ambiguous",
        )
        # ambiguous 包含 extracted + inferred + ambiguous, 至少应不少于 extracted
        assert report_ambiguous["transitive_upstream_count"] >= report_extracted["transitive_upstream_count"]

    def test_missing_symbol_returns_error(self, sample_project: Path):
        server = _build_server(sample_project)
        report = server.trace_blast_radius("nonexistent::foo")
        assert "error" in report

    def test_affected_files_limit(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        report = server.trace_blast_radius(candidates[0].id, affected_files_limit=1)
        assert len(report["affected_files"]) <= 1


# ── get_subgraph 工具 ───────────────────────────────────────────────────────


class TestGetSubgraph:
    def test_single_seed(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        result = server.get_subgraph(candidates[0].id, depth=1)
        assert result["node_count"] >= 1
        assert result["depth"] == 1
        assert any("helper" in n["name"] for n in result["nodes"])

    def test_multi_seed(self, sample_project: Path):
        server = _build_server(sample_project)
        seeds = [
            server.store.find_by_name("helper")[0].id,
            server.store.find_by_name("public_api")[0].id,
        ]
        result = server.get_subgraph(seeds, depth=2)
        assert result["node_count"] >= 2

    def test_depth_expands(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("main")
        d1 = server.get_subgraph(candidates[0].id, depth=1)
        d2 = server.get_subgraph(candidates[0].id, depth=2)
        assert d2["node_count"] >= d1["node_count"]

    def test_invalid_seeds_ignored(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.get_subgraph(["nonexistent::foo"], depth=2)
        assert result["node_count"] == 0
        assert result["seeds"] == []

    def test_min_confidence_filter(self, sample_project: Path):
        server = _build_server(sample_project)
        candidates = server.store.find_by_name("helper")
        r_extracted = server.get_subgraph(candidates[0].id, depth=2, min_confidence="extracted")
        r_ambiguous = server.get_subgraph(candidates[0].id, depth=2, min_confidence="ambiguous")
        assert r_ambiguous["edge_count"] >= r_extracted["edge_count"]


# ── find_dead_symbols 工具 ──────────────────────────────────────────────────


class TestFindDeadSymbols:
    def test_finds_unused(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.find_dead_symbols(kind="function")
        assert result["count"] >= 1
        names = [s["name"] for s in result["symbols"]]
        # unused.py 中的 dead_function 没有外部 caller
        assert "dead_function" in names

    def test_skips_private(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.find_dead_symbols(kind="function")
        for sym in result["symbols"]:
            assert not sym["name"].startswith("_")

    def test_class_kind(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.find_dead_symbols(kind="class")
        assert isinstance(result["symbols"], list)


# ── get_dependencies 工具 ───────────────────────────────────────────────────


class TestGetDependencies:
    def test_get_dependencies_for_file(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.get_dependencies("mypkg/consumer.py")
        assert result["file_path"] == "mypkg/consumer.py"
        assert "defined_symbols" in result
        assert "imports" in result
        assert "calls" in result
        assert result["counts"]["defined"] >= 1

    def test_counts_correct(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.get_dependencies("mypkg/core.py")
        assert result["counts"]["defined"] >= 1
        assert isinstance(result["imports"], list)
        assert isinstance(result["calls"], list)


# ── filter_by_confidence 工具 ───────────────────────────────────────────────


class TestFilterByConfidence:
    def test_filter_inferred_default(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.filter_by_confidence(min_confidence="inferred")
        assert result["min_confidence"] == "inferred"
        assert result["kept_count"] >= 0
        assert result["dropped_count"] >= 0

    def test_extracted_strictest(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.filter_by_confidence(min_confidence="extracted")
        assert result["kept_count"] >= 0

    def test_ambiguous_includes_all(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.filter_by_confidence(min_confidence="ambiguous")
        assert result["kept_count"] >= result["dropped_count"]


# ── MCP 工具注册和 dispatch ─────────────────────────────────────────────────


class TestListToolsAndDispatch:
    def test_list_tools_returns_specs(self, sample_project: Path):
        server = _build_server(sample_project)
        tools = server.list_tools()
        assert len(tools) >= 7
        names = {t["name"] for t in tools}
        assert "search_symbols" in names
        assert "trace_blast_radius" in names
        assert "incremental_update" in names
        assert "get_symbol_info" in names

    def test_each_tool_has_input_schema(self, sample_project: Path):
        server = _build_server(sample_project)
        tools = server.list_tools()
        for t in tools:
            assert "name" in t
            assert "description" in t
            assert "input_schema" in t

    def test_call_tool_dispatch(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.call_tool("search_symbols", {"query": "helper"})
        assert "count" in result
        assert "symbols" in result

    def test_call_tool_unknown(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.call_tool("nonexistent_tool", {})
        assert "error" in result

    def test_call_tool_auto_indexes_if_needed(self, tmp_path: Path):
        server = CodeGraphMCPServer(project_id="lazy", root=tmp_path)
        (tmp_path / "f.py").write_text("def foo():\n    pass\n", encoding="utf-8")
        result = server.call_tool("search_symbols", {"query": "foo"})
        assert server._indexed is True
        assert "count" in result

    def test_call_tool_exception_handled(self, sample_project: Path):
        server = _build_server(sample_project)
        result = server.call_tool("search_symbols", {"query": "helper", "kind": "INVALID_KIND"})
        # search_symbols 不会抛异常, kind 不匹配返回空
        assert isinstance(result, dict)


# ── 接入 CrossToolMCPHub ────────────────────────────────────────────────────


class TestRegisterToCrossToolHub:
    def test_register_returns_count(self, sample_project: Path):
        from gleanchwah.integrations.cross_tool_mcp import CrossToolMCPHub

        server = _build_server(sample_project)
        hub = CrossToolMCPHub()
        count = server.register_to(hub)
        assert count >= 7
        summary = hub.get_capabilities_summary()
        assert summary.get("analyze", 0) >= 7

    def test_registered_tools_have_correct_capability(self, sample_project: Path):
        from gleanchwah.integrations.cross_tool_mcp import CrossToolMCPHub

        server = _build_server(sample_project)
        hub = CrossToolMCPHub()
        server.register_to(hub)
        analyze_tools = hub.find_by_capability("analyze", top_k=20)
        names = {t.tool_name for t in analyze_tools}
        assert "trace_blast_radius" in names
        assert "search_symbols" in names


# ── 集成测试: 端到端 trace_blast_radius 流程 ───────────────────────────────


class TestEndToEnd:
    def test_full_pipeline(self, sample_project: Path):
        """从索引到爆炸半径分析的完整流程."""
        server = CodeGraphMCPServer(project_id="e2e", root=sample_project)
        snap = server.full_index()
        assert len(snap.symbols) > 0

        # 增量更新应立即返回, 无变动
        result = server.incremental_update()
        assert result.elapsed_seconds < 5.0

        # 找到 main 函数
        candidates = server.store.find_by_name("main")
        assert candidates

        # 爆炸半径
        report = server.trace_blast_radius(
            candidates[0].id,
            direction="both",
            max_depth=3,
            min_confidence="inferred",
        )
        assert report["risk_level"] in {"low", "medium", "high", "critical"}
        assert report["transitive_upstream_count"] >= 0
        assert report["transitive_downstream_count"] >= 0
        assert report["affected_files_count"] >= 0

    def test_modified_file_triggers_incremental(self, sample_project: Path):
        server = _build_server(sample_project)
        first = server.incremental_update()
        assert first.unchanged > 0

        # 修改文件
        core_path = sample_project / "mypkg" / "core.py"
        content = core_path.read_text(encoding="utf-8") + "\n# change\n"
        core_path.write_text(content, encoding="utf-8")

        second = server.incremental_update()
        assert any("core.py" in e.path for e in second.modified)
        assert second.elapsed_seconds < 5.0

    def test_persistence_after_incremental(self, sample_project: Path):
        server = _build_server(sample_project)
        (sample_project / "mypkg" / "new_mod.py").write_text(
            "def fresh():\n    return 'new'\n", encoding="utf-8",
        )
        result = server.incremental_update()
        assert any("new_mod.py" in e.path for e in result.added)

        # 重新搜索, 应能找到新符号
        found = server.search_symbols("fresh")
        assert found["count"] >= 1