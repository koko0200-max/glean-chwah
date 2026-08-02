"""Tests for A3 EvoAssets + A4 MemoryGraph + B3 triggers."""

from __future__ import annotations

from gleanchwah.core.memory_graph import EdgeType, MemoryGraph, NodeType
from gleanchwah.learning.evo_assets import AssetKind, EvoAssetManager


class TestEvoAssetManager:
    """A3 进化资产 + B3 触发机制测试。"""

    def test_create_asset(self):
        mgr = EvoAssetManager()
        asset = mgr.evolve("skill1", AssetKind.skill, "content v1", reason="initial")
        assert asset is not None
        assert asset.version == 1
        assert asset.gate_passed is True

    def test_evolve_increments_version(self):
        mgr = EvoAssetManager()
        mgr.evolve("s", AssetKind.skill, "v1")
        asset = mgr.evolve("s", AssetKind.skill, "v2", reason="improve")
        assert asset.version == 2

    def test_rollback(self):
        mgr = EvoAssetManager()
        mgr.evolve("s", AssetKind.skill, "v1")
        mgr.evolve("s", AssetKind.skill, "v2")
        rolled = mgr.rollback("s")
        assert rolled is not None
        assert rolled.version == 1
        assert rolled.content == "v1"

    def test_rollback_no_history(self):
        mgr = EvoAssetManager()
        mgr.evolve("s", AssetKind.skill, "v1")
        assert mgr.rollback("s") is None

    def test_gate_check_blocks(self):
        mgr = EvoAssetManager()
        gate = lambda name, content: False  # noqa: E731
        result = mgr.evolve("s", AssetKind.skill, "v1", gate_check=gate)
        assert result is None

    def test_gate_check_passes(self):
        mgr = EvoAssetManager()
        gate = lambda name, content: True  # noqa: E731
        result = mgr.evolve("s", AssetKind.skill, "v1", gate_check=gate)
        assert result is not None

    def test_list_by_kind(self):
        mgr = EvoAssetManager()
        mgr.evolve("s1", AssetKind.skill, "c")
        mgr.evolve("p1", AssetKind.prompt, "c")
        skills = mgr.list_assets(AssetKind.skill)
        assert len(skills) == 1

    def test_keyword_trigger(self):
        assert EvoAssetManager.should_trigger_by_keyword("以后都用这个格式")
        assert EvoAssetManager.should_trigger_by_keyword("remember this")
        assert not EvoAssetManager.should_trigger_by_keyword("just a question")

    def test_failure_trigger(self):
        assert EvoAssetManager.should_trigger_by_failure(5, 3)
        assert EvoAssetManager.should_trigger_by_failure(10, 0)
        assert not EvoAssetManager.should_trigger_by_failure(2, 1)

    def test_persistence(self, tmp_path):
        mgr1 = EvoAssetManager(store_dir=tmp_path)
        mgr1.evolve("s", AssetKind.skill, "v1")
        mgr2 = EvoAssetManager(store_dir=tmp_path)
        asset = mgr2.get("s")
        assert asset is not None
        assert asset.content == "v1"


class TestMemoryGraph:
    """A4 类型化图记忆测试。"""

    def test_add_and_get_node(self):
        g = MemoryGraph()
        g.add_node("n1", NodeType.entity, "Python")
        node = g.get_node("n1")
        assert node is not None
        assert node.content == "Python"

    def test_add_edge_and_query(self):
        g = MemoryGraph()
        g.add_node("n1", NodeType.entity, "Python")
        g.add_node("n2", NodeType.skill, "coding")
        g.add_node("n3", NodeType.fact, "Python is dynamic")
        g.add_edge("n1", "n2", EdgeType.references)
        g.add_edge("n2", "n3", EdgeType.contains)
        results = g.query("n1", hops=2)
        assert len(results) == 2

    def test_query_with_edge_type_filter(self):
        g = MemoryGraph()
        g.add_node("n1", NodeType.entity, "A")
        g.add_node("n2", NodeType.entity, "B")
        g.add_node("n3", NodeType.entity, "C")
        g.add_edge("n1", "n2", EdgeType.references)
        g.add_edge("n1", "n3", EdgeType.causes)
        results = g.query("n1", hops=1, edge_types=[EdgeType.references])
        assert len(results) == 1
        assert results[0].content == "B"

    def test_search(self):
        g = MemoryGraph()
        g.add_node("n1", NodeType.entity, "Python language")
        g.add_node("n2", NodeType.skill, "Python coding")
        g.add_node("n3", NodeType.fact, "Java facts")
        results = g.search("Python")
        assert len(results) == 2

    def test_get_neighbors(self):
        g = MemoryGraph()
        g.add_node("n1", NodeType.entity, "A")
        g.add_node("n2", NodeType.entity, "B")
        g.add_edge("n1", "n2", EdgeType.references)
        neighbors = g.get_neighbors("n1")
        assert len(neighbors) == 1

    def test_remove_node(self):
        g = MemoryGraph()
        g.add_node("n1", NodeType.entity, "A")
        g.add_node("n2", NodeType.entity, "B")
        g.add_edge("n1", "n2", EdgeType.references)
        g.remove_node("n1")
        assert g.get_node("n1") is None
        assert g.edge_count == 0

    def test_stats(self):
        g = MemoryGraph()
        g.add_node("n1", NodeType.entity, "A")
        g.add_node("n2", NodeType.skill, "B")
        g.add_edge("n1", "n2", EdgeType.references)
        stats = g.stats()
        assert stats["nodes"] == 2
        assert stats["edges"] == 1

    def test_query_nonexistent_start(self):
        g = MemoryGraph()
        assert g.query("nonexistent") == []
