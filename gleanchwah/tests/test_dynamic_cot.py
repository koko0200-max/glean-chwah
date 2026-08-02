"""DynamicCoT 测试 — D1 动态思维链。"""

from __future__ import annotations

from pathlib import Path

from gleanchwah.core.dynamic_cot import CoTEntry, DynamicCoT


class TestDynamicCoT:
    def test_record_basic(self):
        cot = DynamicCoT()
        entry = cot.record("How to sort?", ["step1", "step2"], "Use quicksort")
        assert entry.query == "How to sort?"
        assert entry.steps == ["step1", "step2"]
        assert entry.conclusion == "Use quicksort"

    def test_record_with_tags(self):
        cot = DynamicCoT()
        entry = cot.record("query", ["s1"], "conclusion", tags=["algo", "sort"])
        assert entry.tags == ["algo", "sort"]

    def test_retrieve_similar(self):
        cot = DynamicCoT()
        cot.record("How to sort a list?", ["s1"], "Use quicksort")
        cot.record("How to search?", ["s1"], "Use binary search")
        results = cot.retrieve("sort algorithm")
        assert len(results) > 0
        assert "sort" in results[0].query.lower()

    def test_retrieve_limit(self):
        cot = DynamicCoT()
        for i in range(5):
            cot.record(f"sort question {i}", ["s1"], "answer")
        results = cot.retrieve("sort", limit=3)
        assert len(results) <= 3

    def test_retrieve_no_match(self):
        cot = DynamicCoT()
        cot.record("How to cook?", ["s1"], "Use oven")
        results = cot.retrieve("programming python")
        assert len(results) == 0

    def test_template_extraction(self):
        cot = DynamicCoT()
        cot.record("q1", ["step1", "step2", "step3"], "conclusion")
        templates = cot.get_templates()
        assert "template_3_steps" in templates

    def test_no_template_for_short_steps(self):
        cot = DynamicCoT()
        cot.record("q1", ["step1"], "conclusion")
        templates = cot.get_templates()
        assert len(templates) == 0

    def test_persistence_save_load(self, tmp_path: Path):
        cot1 = DynamicCoT(store_dir=tmp_path)
        cot1.record("query1", ["s1", "s2"], "conclusion1", tags=["tag1"])
        cot2 = DynamicCoT(store_dir=tmp_path)
        assert len(cot2._entries) == 1
        assert cot2._entries[0].query == "query1"

    def test_cot_entry_to_dict(self):
        entry = CoTEntry(query="q", steps=["s1"], conclusion="c", tags=["t1"])
        d = entry.to_dict()
        assert d["query"] == "q"
        assert d["steps"] == ["s1"]
        assert d["conclusion"] == "c"
        assert d["tags"] == ["t1"]
        assert "timestamp" in d
