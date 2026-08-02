"""typed_graph_memory — 类型化多模态图记忆测试.

融合ABot-AgentOS「Universal Multi-modal Graph Memory」核心能力。
"""
from __future__ import annotations

import json

import pytest

from gleanchwah.skills.builtin.typed_graph_memory import (
    EdgeRelation,
    NodeType,
    RetrievalResult,
    TypedGraphMemory,
    execute,
    skill_meta,
)

# ── 接口契约 ────────────────────────────────────────────────────────────────


class TestSkillInterface:
    def test_skill_meta(self):
        meta = skill_meta
        assert meta["name"] == "typed_graph_memory"
        assert meta["category"] == "memory"
        assert meta["version"] == "0.1.0"

    def test_execute_async(self):
        import inspect

        assert inspect.iscoroutinefunction(execute)


# ── 枚举与数据类 ────────────────────────────────────────────────────────────


class TestEnums:
    def test_node_types(self):
        assert NodeType.SOURCE_CONTAINER.value == "source_container"
        assert NodeType.EVIDENCE_UNIT.value == "evidence_unit"
        assert NodeType.ENTITY.value == "entity"
        assert NodeType.PLACE.value == "place"
        assert NodeType.SESSION.value == "session"
        assert NodeType.SEMANTIC_EVENT.value == "semantic_event"

    def test_edge_relations(self):
        assert EdgeRelation.TEMPORAL.value == "temporal"
        assert EdgeRelation.CONTAINS.value == "contains"
        assert EdgeRelation.OBSERVES.value == "observes"
        assert EdgeRelation.LOCATED_AT.value == "located_at"
        assert EdgeRelation.IDENTIFIES.value == "identifies"
        assert EdgeRelation.INTERACTS_WITH.value == "interacts_with"
        assert EdgeRelation.SOURCE_OF.value == "source_of"


# ── 节点管理 ────────────────────────────────────────────────────────────────


class TestNodeManagement:
    def test_add_node_returns_with_id(self):
        mem = TypedGraphMemory()
        node = mem.add_node(NodeType.ENTITY, "alice", content="user")
        assert node.id.startswith("n-")
        assert node.type == NodeType.ENTITY
        assert node.name == "alice"
        assert node.schema_version == "1.0"

    def test_add_node_string_type(self):
        mem = TypedGraphMemory()
        node = mem.add_node("entity", "alice")
        assert node.type == NodeType.ENTITY

    def test_node_includes_provenance_fields(self):
        mem = TypedGraphMemory()
        node = mem.add_node(
            NodeType.EVIDENCE_UNIT,
            "screenshot-1",
            source_ref="screenshot.png",
            time_ref="2026-08-02T10:00:00",
            evidence_summary="关键截图证据",
            confidence=0.85,
            provenance="user upload",
        )
        assert node.source_ref == "screenshot.png"
        assert node.time_ref == "2026-08-02T10:00:00"
        assert node.evidence_summary == "关键截图证据"
        assert node.confidence == 0.85
        assert node.provenance == "user upload"

    def test_confidence_clamped(self):
        mem = TypedGraphMemory()
        n1 = mem.add_node(NodeType.ENTITY, "x", confidence=2.0)
        assert n1.confidence == 1.0
        n2 = mem.add_node(NodeType.ENTITY, "y", confidence=-0.5)
        assert n2.confidence == 0.0

    def test_get_node_returns_none_for_missing(self):
        mem = TypedGraphMemory()
        assert mem.get_node("nonexistent") is None

    def test_get_nodes_by_type(self):
        mem = TypedGraphMemory()
        mem.add_node(NodeType.ENTITY, "alice")
        mem.add_node(NodeType.ENTITY, "bob")
        mem.add_node(NodeType.PLACE, "office")
        entities = mem.get_nodes_by_type(NodeType.ENTITY)
        assert len(entities) == 2
        places = mem.get_nodes_by_type(NodeType.PLACE)
        assert len(places) == 1

    def test_node_to_dict_roundtrip(self):
        mem = TypedGraphMemory()
        node = mem.add_node(
            NodeType.SESSION,
            "task-1",
            content="analysis task",
            metadata={"priority": "high"},
        )
        d = node.to_dict()
        assert d["type"] == "session"
        assert d["name"] == "task-1"
        assert d["content"] == "analysis task"
        assert d["metadata"]["priority"] == "high"


# ── 边管理 ────────────────────────────────────────────────────────────────


class TestEdgeManagement:
    def test_add_edge_requires_valid_nodes(self):
        mem = TypedGraphMemory()
        n = mem.add_node(NodeType.ENTITY, "alice")
        edge = mem.add_edge(n.id, "nonexistent", EdgeRelation.IDENTIFIES)
        assert edge is None

    def test_add_edge_creates_edge(self):
        mem = TypedGraphMemory()
        a = mem.add_node(NodeType.ENTITY, "alice")
        b = mem.add_node(NodeType.ENTITY, "project")
        edge = mem.add_edge(a.id, b.id, EdgeRelation.INTERACTS_WITH, confidence=0.9)
        assert edge is not None
        assert edge.relation == EdgeRelation.INTERACTS_WITH
        assert edge.confidence == 0.9

    def test_get_edges_of_returns_outgoing_and_incoming(self):
        mem = TypedGraphMemory()
        a = mem.add_node(NodeType.ENTITY, "alice")
        b = mem.add_node(NodeType.ENTITY, "bob")
        c = mem.add_node(NodeType.PLACE, "office")
        mem.add_edge(a.id, b.id, EdgeRelation.INTERACTS_WITH)
        mem.add_edge(c.id, a.id, EdgeRelation.LOCATED_AT)
        edges = mem.get_edges_of(a.id)
        assert len(edges) == 2

    def test_bidirectional_edge(self):
        mem = TypedGraphMemory()
        a = mem.add_node(NodeType.ENTITY, "alice")
        b = mem.add_node(NodeType.ENTITY, "bob")
        mem.add_edge(a.id, b.id, EdgeRelation.INTERACTS_WITH, bidirectional=True)
        # 双向边实际存储为两条 (a→b 和 b→a), a 和 b 各能看见 2 条
        assert len(mem.get_edges_of(a.id)) == 2
        assert len(mem.get_edges_of(b.id)) == 2


# ── 混合检索 ────────────────────────────────────────────────────────────────


class TestHybridRetrieval:
    def _sample_mem(self) -> TypedGraphMemory:
        mem = TypedGraphMemory()
        mem.add_node(NodeType.ENTITY, "Alice", content="项目所有者", confidence=1.0)
        mem.add_node(NodeType.ENTITY, "Bob", content="开发工程师", confidence=1.0)
        mem.add_node(NodeType.PLACE, "Beijing Office")
        mem.add_node(NodeType.SEMANTIC_EVENT, "weekly meeting")
        return mem

    def test_query_returns_results(self):
        mem = self._sample_mem()
        results = mem.query("项目所有者", top_k=3)
        assert len(results) > 0
        assert isinstance(results[0], RetrievalResult)
        assert results[0].node.name == "Alice"

    def test_query_filters_by_type(self):
        mem = self._sample_mem()
        results = mem.query("Alice", top_k=5, node_types=[NodeType.PLACE])
        # 没有PLACE节点匹配Alice
        assert all(r.node.type == NodeType.PLACE for r in results)

    def test_query_filters_by_min_confidence(self):
        mem = TypedGraphMemory()
        mem.add_node(NodeType.ENTITY, "low", confidence=0.3)
        mem.add_node(NodeType.ENTITY, "high", confidence=0.95)
        results = mem.query("low high", top_k=5, min_confidence=0.5)
        for r in results:
            assert r.node.confidence >= 0.5

    def test_query_top_k_limits(self):
        mem = self._sample_mem()
        results = mem.query("Alice", top_k=1)
        assert len(results) <= 1

    def test_query_returns_signals(self):
        mem = self._sample_mem()
        results = mem.query("Alice")
        assert "semantic" in results[0].matched_signals
        assert "lexical" in results[0].matched_signals
        assert "metadata" in results[0].matched_signals
        assert "confidence" in results[0].matched_signals


# ── 子图扩展 ────────────────────────────────────────────────────────────────


class TestSubgraphExpansion:
    def _graph(self) -> TypedGraphMemory:
        mem = TypedGraphMemory()
        alice = mem.add_node(NodeType.ENTITY, "Alice")
        bob = mem.add_node(NodeType.ENTITY, "Bob")
        office = mem.add_node(NodeType.PLACE, "Office")
        project = mem.add_node(NodeType.SOURCE_CONTAINER, "Project-X")
        mem.add_edge(alice.id, bob.id, EdgeRelation.INTERACTS_WITH)
        mem.add_edge(alice.id, office.id, EdgeRelation.LOCATED_AT)
        mem.add_edge(alice.id, project.id, EdgeRelation.CONTAINS)
        return mem

    def test_get_subgraph_single_seed(self):
        mem = self._graph()
        alice = mem.get_nodes_by_type(NodeType.ENTITY)[0]
        sg = mem.get_subgraph(alice.id, depth=1)
        assert sg is not None
        assert any(n.name == "Alice" for n in sg.nodes)

    def test_get_subgraph_multiple_seeds(self):
        mem = self._graph()
        alice = mem.get_nodes_by_type(NodeType.ENTITY)[0]
        sg = mem.get_subgraph([alice.id], depth=2)
        assert len(sg.nodes) >= 1

    def test_get_subgraph_depth(self):
        mem = self._graph()
        alice = mem.get_nodes_by_type(NodeType.ENTITY)[0]
        sg1 = mem.get_subgraph([alice.id], depth=1)
        sg2 = mem.get_subgraph([alice.id], depth=2)
        # depth=2 应包含depth=1的所有节点
        assert len(sg2.nodes) >= len(sg1.nodes)

    def test_get_subgraph_relation_filter(self):
        mem = self._graph()
        alice = mem.get_nodes_by_type(NodeType.ENTITY)[0]
        sg = mem.get_subgraph(
            [alice.id],
            depth=2,
            relation_filter=[EdgeRelation.INTERACTS_WITH],
        )
        # 只保留 INTERACTS_WITH 边
        for edge in sg.edges:
            assert edge.relation == EdgeRelation.INTERACTS_WITH

    def test_get_subgraph_includes_trace(self):
        mem = self._graph()
        alice = mem.get_nodes_by_type(NodeType.ENTITY)[0]
        sg = mem.get_subgraph([alice.id], depth=2)
        assert len(sg.retrieval_trace) > 0

    def test_get_subgraph_unknown_seed(self):
        mem = TypedGraphMemory()
        sg = mem.get_subgraph(["nonexistent"], depth=1)
        assert len(sg.nodes) == 0

    def test_helper_seed_id(self, request):  # 兼容标记
        pass


# ── 统计与序列化 ────────────────────────────────────────────────────────────


class TestStatsAndSerialization:
    def test_stats(self):
        mem = TypedGraphMemory()
        mem.add_node(NodeType.ENTITY, "a")
        mem.add_node(NodeType.ENTITY, "b")
        mem.add_node(NodeType.PLACE, "office")
        n1 = mem.get_nodes_by_type(NodeType.ENTITY)[0]
        n2 = mem.get_nodes_by_type(NodeType.ENTITY)[1]
        mem.add_edge(n1.id, n2.id, EdgeRelation.INTERACTS_WITH)
        stats = mem.stats()
        assert stats["total_nodes"] == 3
        assert stats["total_edges"] == 1
        assert stats["by_type"]["entity"] == 2
        assert stats["by_relation"]["interacts_with"] == 1

    def test_to_json_roundtrip(self):
        mem = TypedGraphMemory()
        mem.add_node(NodeType.ENTITY, "alice")
        j = mem.to_json()
        data = json.loads(j)
        assert len(data["nodes"]) == 1
        assert "stats" in data

    def test_clear(self):
        mem = TypedGraphMemory()
        mem.add_node(NodeType.ENTITY, "x")
        mem.clear()
        assert mem.stats()["total_nodes"] == 0


# ── execute() 端到端 ─────────────────────────────────────────────────────────


class TestExecute:
    @pytest.mark.asyncio
    async def test_add_node(self):
        result = await execute(
            {
                "action": "add_node",
                "node_type": "entity",
                "name": "Alice",
                "content": "项目所有者",
            },
            {},
        )
        data = json.loads(result)
        assert data["type"] == "entity"
        assert "node_id" in data

    @pytest.mark.asyncio
    async def test_full_graph_flow(self):
        context: dict = {}
        # 创建节点
        alice_id = json.loads(
            await execute(
                {"action": "add_node", "node_type": "entity", "name": "Alice"},
                context,
            )
        )["node_id"]
        bob_id = json.loads(
            await execute(
                {"action": "add_node", "node_type": "entity", "name": "Bob"},
                context,
            )
        )["node_id"]
        # 创建边
        edge_result = json.loads(
            await execute(
                {
                    "action": "add_edge",
                    "source_id": alice_id,
                    "target_id": bob_id,
                    "relation": "interacts_with",
                },
                context,
            )
        )
        assert edge_result["relation"] == "interacts_with"
        # 检索
        query_result = json.loads(
            await execute({"action": "query", "query": "Alice", "top_k": 3}, context)
        )
        assert len(query_result["results"]) > 0
        # 子图
        sg_result = json.loads(
            await execute(
                {
                    "action": "get_subgraph",
                    "seed_ids": alice_id,
                    "depth": 2,
                },
                context,
            )
        )
        assert len(sg_result["nodes"]) >= 1

    @pytest.mark.asyncio
    async def test_stats(self):
        context: dict = {}
        await execute(
            {"action": "add_node", "node_type": "entity", "name": "x"}, context
        )
        result = await execute({"action": "stats"}, context)
        data = json.loads(result)
        assert data["total_nodes"] >= 1

    @pytest.mark.asyncio
    async def test_to_json(self):
        context: dict = {}
        await execute(
            {"action": "add_node", "node_type": "entity", "name": "y"}, context
        )
        result = await execute({"action": "to_json"}, context)
        data = json.loads(result)
        assert len(data["nodes"]) >= 1

    @pytest.mark.asyncio
    async def test_unknown_action(self):
        result = await execute({"action": "unknown"}, {})
        assert "error" in json.loads(result)

    @pytest.mark.asyncio
    async def test_add_edge_missing_node(self):
        context: dict = {}
        node_id = json.loads(
            await execute(
                {"action": "add_node", "node_type": "entity", "name": "x"}, context
            )
        )["node_id"]
        result = json.loads(
            await execute(
                {
                    "action": "add_edge",
                    "source_id": node_id,
                    "target_id": "nonexistent",
                    "relation": "interacts_with",
                },
                context,
            )
        )
        assert "error" in result