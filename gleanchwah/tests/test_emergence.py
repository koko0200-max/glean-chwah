"""涌现式行为聚类测试。

构造合成 trace 数据，验证纯标准库 DBSCAN 正确分簇/识别噪声点，
以及 ``SkillCandidateExtractor`` 的阈值提炼与 crystallizer 接口对接。
不依赖网络 / sklearn / chromadb。
"""

from __future__ import annotations

import pytest

from gleanchwah.learning.emergence import (
    DBSCAN,
    EmergentClusterer,
    SkillCandidateExtractor,
    TraceVectorizer,
    euclidean_distance,
)
from gleanchwah.types import ExecutionTrace, ToolCall


def make_trace(tid: str, tools: list[str], success: bool = True) -> ExecutionTrace:
    """构造一条带工具序列的追踪记录。"""
    return ExecutionTrace(
        query="q",
        plan=[],
        tool_calls=[ToolCall(id=f"{tid}-{i}", name=n, arguments={}) for i, n in enumerate(tools)],
        success=success,
        trace_id=tid,
    )


# ── DBSCAN ──────────────────────────────────────────────────────────────────


class TestDBSCAN:
    """纯标准库 DBSCAN 的分簇与噪声识别。"""

    def test_two_dense_clusters_and_noise(self):
        pts = [{"a": 1.0}, {"a": 1.0}, {"a": 1.0}, {"a": 1.0}, {"a": 100.0}]
        res = DBSCAN(eps=0.5, min_samples=2).fit(pts)
        assert res.n_clusters == 1
        assert res.labels[:4] == [0, 0, 0, 0]
        assert res.labels[4] == -1  # 远离点 -> 噪声

    def test_separable_clusters(self):
        pts = [
            {"x": 1.0, "y": 0.0},
            {"x": 1.0, "y": 0.0},
            {"x": 0.0, "y": 1.0},
            {"x": 0.0, "y": 1.0},
            {"x": 10.0, "y": 10.0},
        ]
        res = DBSCAN(eps=0.5, min_samples=2).fit(pts)
        assert res.n_clusters == 2
        assert res.labels[4] == -1  # 离群点噪声
        assert res.labels[0] == res.labels[1]
        assert res.labels[2] == res.labels[3]
        assert res.labels[0] != res.labels[2]

    def test_min_samples_semantics_matches_sklearn(self):
        # 两点簇：含自身邻域=2 即满足 min_samples=2 -> 形成簇
        pts = [{"a": 1.0}, {"a": 1.0}]
        res = DBSCAN(eps=0.5, min_samples=2).fit(pts)
        assert res.n_clusters == 1
        assert res.labels == [0, 0]

    def test_custom_metric_injected(self):
        def hamming(a, b):
            keys = set(a) | set(b)
            return sum(1 for k in keys if a.get(k, 0) != b.get(k, 0))

        pts = [{"a": 1}, {"a": 1}, {"b": 1}]
        res = DBSCAN(eps=0, min_samples=2, metric=hamming).fit(pts)
        assert res.n_clusters == 1
        assert res.labels[0] == res.labels[1]
        assert res.labels[2] == -1

    def test_euclidean_distance(self):
        assert euclidean_distance({"a": 3.0}, {"a": 0.0}) == pytest.approx(3.0)
        assert euclidean_distance({"a": 1.0, "b": 1.0}, {}) == pytest.approx(2**0.5)

    def test_fit_predict_returns_labels(self):
        pts = [{"a": 1.0}, {"a": 1.0}, {"a": 9.0}]
        labels = DBSCAN(eps=0.5, min_samples=2).fit_predict(pts)
        assert labels == [0, 0, -1]


# ── TraceVectorizer ──────────────────────────────────────────────────────────


class TestTraceVectorizer:
    """向量化器：工具词袋 / 序列 n-gram / 参数键。"""

    def test_identical_sequences_yield_equal_vectors(self):
        v = TraceVectorizer()
        t1 = make_trace("a", ["search", "read", "write"])
        t2 = make_trace("b", ["search", "read", "write"])
        assert v.vectorize(t1) == v.vectorize(t2)

    def test_different_sequences_yield_distance(self):
        v = TraceVectorizer()
        t1 = make_trace("a", ["search", "read"])
        t2 = make_trace("b", ["compute", "write"])
        assert euclidean_distance(v.vectorize(t1), v.vectorize(t2)) > 0.0

    def test_sequence_ngram_present(self):
        v = TraceVectorizer(ngram_max=2)
        vec = v.vectorize(make_trace("a", ["x", "y", "z"]))
        assert vec.get("seq2:x>y", 0) == 1.0
        assert vec.get("tool:x", 0) == 1.0

    def test_argument_keys_hashed(self):
        t = ExecutionTrace(
            query="q",
            plan=[],
            tool_calls=[ToolCall(id="1", name="run", arguments={"path": "/tmp"})],
            trace_id="a",
        )
        vec = TraceVectorizer().vectorize(t)
        assert vec.get("arg:run:path", 0) == 1.0


# ── EmergentClusterer ───────────────────────────────────────────────────────


class TestEmergentClusterer:
    """端到端聚类：相似序列成簇，离群序列为噪声。"""

    def test_clusters_similar_sequences(self):
        traces = [
            make_trace("t1", ["search", "read", "write"]),
            make_trace("t2", ["search", "read", "write"]),
            make_trace("t3", ["search", "read", "write"]),
            make_trace("t4", ["compute", "write"]),
            make_trace("t5", ["compute", "write"]),
            make_trace("t6", ["odd", "unique", "tool"]),  # 噪声
        ]
        clusters = EmergentClusterer(eps=1e-6, min_samples=2).fit(traces)
        assert len(clusters) == 2
        seqs = {tuple(c.representative_sequence) for c in clusters}
        assert ("search", "read", "write") in seqs
        assert ("compute", "write") in seqs
        by_seq = {tuple(c.representative_sequence): c for c in clusters}
        assert by_seq[("search", "read", "write")].frequency == 3

    def test_success_rate_computed(self):
        traces = [
            make_trace("a", ["x", "y"], success=True),
            make_trace("b", ["x", "y"], success=True),
            make_trace("c", ["x", "y"], success=False),
        ]
        clusters = EmergentClusterer(eps=1e-6, min_samples=2).fit(traces)
        assert len(clusters) == 1
        assert clusters[0].success_rate == pytest.approx(2 / 3)

    def test_noise_excluded_from_clusters(self):
        traces = [make_trace(f"u{i}", [f"tool-{i}"]) for i in range(4)]
        clusters = EmergentClusterer(eps=1e-6, min_samples=2).fit(traces)
        assert clusters == []  # 全部孤立 -> 噪声，无簇


# ── SkillCandidateExtractor ─────────────────────────────────────────────────


class TestSkillCandidateExtractor:
    """候选提炼阈值与 crystallizer 接口对接。"""

    def test_extracts_high_freq_high_success(self):
        traces = [make_trace(f"a{i}", ["x", "y"], success=True) for i in range(5)]
        clusters = EmergentClusterer(eps=1e-6, min_samples=2).fit(traces)
        cands = SkillCandidateExtractor(min_frequency=3, min_success_rate=0.6).extract(clusters)
        assert len(cands) == 1
        c = cands[0]
        assert c.frequency == 5
        assert c.success_rate == 1.0
        assert c.step_sequence_summary == ["x", "y"]
        inp = c.to_crystallizer_input()
        assert inp["skill_name"].startswith("emergent-")
        assert "instructions" in inp and "related_tools" in inp
        assert inp["related_tools"] == ["x", "y"]

    def test_threshold_filters_low_success(self):
        traces = [make_trace(f"b{i}", ["p", "q"], success=(i % 2 == 0)) for i in range(4)]
        clusters = EmergentClusterer(eps=1e-6, min_samples=2).fit(traces)
        cands = SkillCandidateExtractor(min_frequency=2, min_success_rate=0.6).extract(clusters)
        assert cands == []  # 成功率 0.5 < 0.6

    def test_threshold_filters_low_frequency(self):
        traces = [make_trace("c1", ["m"]), make_trace("c2", ["n"])]
        clusters = EmergentClusterer(eps=1e-6, min_samples=2).fit(traces)
        assert clusters == []
        cands = SkillCandidateExtractor(min_frequency=2).extract(clusters)
        assert cands == []

    def test_extract_from_traces_convenience(self):
        traces = [make_trace(f"d{i}", ["s", "t"], success=True) for i in range(4)]
        cands = SkillCandidateExtractor(min_frequency=2).extract_from_traces(
            traces, eps=1e-6, min_samples=2
        )
        assert len(cands) == 1
