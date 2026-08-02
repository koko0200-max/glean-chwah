"""Tests for the CodeGraph engine."""

from __future__ import annotations

import pytest

from gleanchwah.codegraph.indexer import ProjectIndexer
from gleanchwah.codegraph.models import RelationType
from gleanchwah.codegraph.parser import parse_python_file
from gleanchwah.codegraph.process_discovery import ProcessDiscovery
from gleanchwah.codegraph.queries import CodeGraphQueries
from gleanchwah.codegraph.store import GraphStore


@pytest.fixture
def sample_source() -> str:
    return '''
"""A sample module."""

import os
from pathlib import Path


class Calculator:
    """Simple calculator."""

    def add(self, a: int, b: int) -> int:
        return a + b

    def sum_list(self, items: list[int]) -> int:
        total = 0
        for item in items:
            total = self.add(total, item)
        return total


def main() -> None:
    calc = Calculator()
    result = calc.sum_list([1, 2, 3])
    print(result)
'''


def test_parse_simple_module(tmp_path, sample_source):
    file_path = tmp_path / "calc.py"
    file_path.write_text(sample_source, encoding="utf-8")
    symbols, relations = parse_python_file(file_path)

    names = {s.name for s in symbols}
    assert "Calculator" in names
    assert "add" in names
    assert "sum_list" in names
    assert "main" in names
    assert "os" in names
    assert "Path" in names

    calls = [r for r in relations if r.type == RelationType.CALLS]
    call_pairs = {(r.source.split(".")[-1], r.target) for r in calls}
    # self.add is resolved to the full class-qualified method id.
    assert any(src == "sum_list" and tgt.endswith(".add") for src, tgt in call_pairs)
    # main calls calc.sum_list (instance call, kept as-is for now).
    assert any(src == "main" and "sum_list" in tgt for src, tgt in call_pairs)


def test_store_traversal(tmp_path, sample_source):
    file_path = tmp_path / "calc.py"
    file_path.write_text(sample_source, encoding="utf-8")
    symbols, relations = parse_python_file(file_path)

    store = GraphStore()
    store.add_symbols(symbols)
    store.add_relations(relations)

    assert store.node_count >= 6

    # Resolve downstream calls for sum_list -> add
    sum_list_symbols = store.find_by_name("sum_list")
    assert len(sum_list_symbols) == 1
    sum_list_id = sum_list_symbols[0].id
    callees = store.callees(sum_list_id)
    assert any(s.name == "add" for s in callees)

    # Upstream of add should include sum_list
    add_symbols = store.find_by_name("add")
    assert len(add_symbols) == 1
    add_id = add_symbols[0].id
    callers = store.callers(add_id)
    assert any(s.name == "sum_list" for s in callers)


def test_indexer_scan(tmp_path):
    src_dir = tmp_path / "pkg"
    src_dir.mkdir()
    (src_dir / "__init__.py").write_text("", encoding="utf-8")
    (src_dir / "math_utils.py").write_text(
        "def square(x: int) -> int:\n    return x * x\n",
        encoding="utf-8",
    )
    (src_dir / "app.py").write_text(
        "from pkg.math_utils import square\n\ndef run():\n    return square(4)\n",
        encoding="utf-8",
    )

    indexer = ProjectIndexer("test_project", src_dir)
    snapshot = indexer.index()

    assert indexer.store.node_count > 0
    assert any(s.name == "square" for s in indexer.store.all_symbols())
    assert any(s.name == "run" for s in indexer.store.all_symbols())
    assert snapshot.project_id == "test_project"


def test_search_and_context(tmp_path, sample_source):
    file_path = tmp_path / "calc.py"
    file_path.write_text(sample_source, encoding="utf-8")
    symbols, relations = parse_python_file(file_path)

    store = GraphStore()
    store.add_symbols(symbols)
    store.add_relations(relations)

    queries = CodeGraphQueries(store)
    results = queries.search("add", top_k=5)
    assert len(results) > 0
    assert results[0].symbol.name == "add"

    symbol_id = queries.find_symbol_id("sum_list")
    assert symbol_id is not None
    ctx = queries.context(symbol_id)
    assert ctx is not None
    assert ctx.symbol.name == "sum_list"
    assert any(c.name == "add" for c in ctx.callees)


def test_snapshot_round_trip(tmp_path, sample_source):
    file_path = tmp_path / "calc.py"
    file_path.write_text(sample_source, encoding="utf-8")
    symbols, relations = parse_python_file(file_path)

    store = GraphStore()
    store.add_symbols(symbols)
    store.add_relations(relations)

    snapshot = store.snapshot("round_trip", str(tmp_path))
    new_store = GraphStore()
    new_store.load_snapshot(snapshot)

    assert new_store.node_count == store.node_count
    assert new_store.edge_count == store.edge_count


def test_execution_paths(tmp_path):
    file_path = tmp_path / "workflow.py"
    file_path.write_text(
        """
def step_a():
    return step_b()

def step_b():
    return step_c()

def step_c():
    return 42

def entry():
    return step_a()
""",
        encoding="utf-8",
    )
    symbols, relations = parse_python_file(file_path)
    store = GraphStore()
    store.add_symbols(symbols)
    store.add_relations(relations)

    discovery = ProcessDiscovery(store)
    paths = discovery.discover(max_depth=10, max_paths=100)
    path_tuples = [tuple(p.path) for p in paths]

    entry_id = [s.id for s in symbols if s.name == "entry"][0]
    c_id = [s.id for s in symbols if s.name == "step_c"][0]
    assert any(entry_id in p and c_id in p for p in path_tuples)

    direct = discovery.find_paths_between(entry_id, c_id, cutoff=10)
    assert len(direct) >= 1


def test_impact_analysis(tmp_path):
    file_path = tmp_path / "workflow.py"
    file_path.write_text(
        """
def helper():
    return 1

def worker():
    return helper()

def entry():
    return worker()
""",
        encoding="utf-8",
    )
    symbols, relations = parse_python_file(file_path)
    store = GraphStore()
    store.add_symbols(symbols)
    store.add_relations(relations)

    queries = CodeGraphQueries(store)
    helper_id = queries.find_symbol_id("helper")
    assert helper_id is not None

    impact = queries.impact(helper_id, depth=5)
    assert impact is not None
    assert impact.symbol.name == "helper"
    assert any(s.name == "worker" for s in impact.direct_callers)
    assert any(s.name == "entry" for s in impact.transitive_upstream)
    assert len(impact.affected_entry_points) >= 1
    assert impact.risk_level in {"low", "medium", "high"}
