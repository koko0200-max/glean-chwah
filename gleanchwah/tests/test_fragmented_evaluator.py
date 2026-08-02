"""FragmentedEvaluator 测试 — D5 碎片化评估。"""

from __future__ import annotations

from gleanchwah.learning.fragmented_evaluator import FragmentedEvaluator, FragmentMetric


class TestFragmentedEvaluator:
    def test_register_and_evaluate(self):
        ev = FragmentedEvaluator()
        ev.register("accuracy", weight=0.5, fn=lambda r: r["correct"] / r["total"])
        result = ev.evaluate({"correct": 8, "total": 10})
        assert 0.0 <= result.score <= 1.0

    def test_weighted_aggregation(self):
        ev = FragmentedEvaluator()
        ev.register("m1", weight=1.0, fn=lambda _r: 1.0)
        ev.register("m2", weight=1.0, fn=lambda _r: 0.0)
        result = ev.evaluate({})
        assert abs(result.score - 0.5) < 0.01

    def test_evaluate_single(self):
        ev = FragmentedEvaluator()
        ev.register("accuracy", weight=1.0, fn=lambda r: r["correct"] / r["total"])
        metric = ev.evaluate_single("accuracy", {"correct": 5, "total": 10})
        assert abs(metric.score - 0.5) < 0.01

    def test_evaluate_single_unknown(self):
        ev = FragmentedEvaluator()
        metric = ev.evaluate_single("nonexistent", {})
        assert metric.score == 0.0

    def test_unregister(self):
        ev = FragmentedEvaluator()
        ev.register("m1", fn=lambda _r: 1.0)
        ev.unregister("m1")
        assert "m1" not in ev.metric_names

    def test_cache_enabled(self):
        ev = FragmentedEvaluator(cache_enabled=True)
        call_count = 0

        def counting_fn(_r):
            nonlocal call_count
            call_count += 1
            return 0.5

        ev.register("m1", fn=counting_fn)
        ev.evaluate({}, cache_key="run1")
        ev.evaluate({}, cache_key="run1")
        assert call_count == 1

    def test_cache_disabled(self):
        ev = FragmentedEvaluator(cache_enabled=False)
        call_count = 0

        def counting_fn(_r):
            nonlocal call_count
            call_count += 1
            return 0.5

        ev.register("m1", fn=counting_fn)
        ev.evaluate({}, cache_key="run1")
        ev.evaluate({}, cache_key="run1")
        assert call_count == 2

    def test_clear_cache(self):
        ev = FragmentedEvaluator()
        ev.register("m1", fn=lambda _r: 0.5)
        ev.evaluate({}, cache_key="run1")
        ev.clear_cache()
        assert len(ev._cache) == 0

    def test_metric_failure_fallback(self):
        ev = FragmentedEvaluator()
        ev.register("bad", fn=lambda _r: 1 / 0)
        result = ev.evaluate({})
        assert result.score == 0.0

    def test_score_clamped(self):
        ev = FragmentedEvaluator()
        ev.register("high", fn=lambda _r: 2.0)
        ev.register("low", fn=lambda _r: -1.0)
        result = ev.evaluate({})
        assert 0.0 <= result.score <= 1.0

    def test_empty_metrics(self):
        ev = FragmentedEvaluator()
        result = ev.evaluate({})
        assert result.score == 0.0

    def test_metric_names(self):
        ev = FragmentedEvaluator()
        ev.register("a", fn=lambda _r: 0.0)
        ev.register("b", fn=lambda _r: 0.0)
        assert set(ev.metric_names) == {"a", "b"}

    def test_fragment_metric_defaults(self):
        m = FragmentMetric(name="test")
        assert m.weight == 1.0
        assert m.score == 0.0
        assert m.detail == {}
        assert m.cached is False
