"""Tests for P3.3 memory: threads, store, promotion."""

from __future__ import annotations

from gleanchwah.engine.memory import (
    AnalysisThread,
    MemoryStore,
    promote_insight,
    should_promote,
    summarize_learnings,
)
from gleanchwah.engine.narrator import Claim, Evidence, Insight, Recommendation


def _make_insight(conf: float, severity: str = "high") -> Insight:
    return Insight(
        id="i1",
        title="测试洞察",
        claim=Claim(text="发现异常", confidence=conf, severity=severity),
        evidence=[Evidence(source="t", description="d")],
        recommendations=[Recommendation(action="核查", priority=1)],
    )


def test_thread_append_and_serialize():
    t = AnalysisThread(id="t1", title="会话")
    t.append("step", {"op": "stl"})
    t.add_insight("i1")
    d = t.to_dict()
    assert d["entries"][0]["kind"] == "step"
    assert "i1" in d["insight_ids"]
    t2 = AnalysisThread.from_dict(d)
    assert len(t2.entries) == 1


def test_store_create_and_record():
    store = MemoryStore()
    th = store.create_thread("根因分析")
    ins = _make_insight(0.9)
    store.record_insight(th.id, ins)
    assert th.id in store.list_threads()
    assert ins.id in store.get_thread(th.id).insight_ids


def test_promote_gate():
    assert should_promote(_make_insight(0.8)) is True
    assert should_promote(_make_insight(0.3)) is False
    assert should_promote(_make_insight(0.9, severity="info")) is False


def test_promote_and_summarize():
    store = MemoryStore()
    th = store.create_thread("t")
    ins = _make_insight(0.9)
    ok = promote_insight(store, ins, key="root:north", thread_id=th.id)
    assert ok is True
    assert len(store.get_learnings()) == 1
    summary = summarize_learnings(store)
    assert summary[0]["key"] == "root:north"


def test_persistence(tmp_path):
    path = tmp_path / "mem.json"
    store = MemoryStore(str(path))
    th = store.create_thread("持久化")
    promote_insight(store, _make_insight(0.9), key="k", thread_id=th.id)
    store.save(str(path))
    store2 = MemoryStore(str(path))
    assert "k" in {lrn.key for lrn in store2.get_learnings()}
