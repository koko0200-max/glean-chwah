"""CandidateActions 测试 — D4 候选动作。"""

from __future__ import annotations

import random

from gleanchwah.core.candidate_actions import CandidateAction, CandidateActionGenerator


class TestCandidateActionGenerator:
    def test_generate_from_tools(self):
        gen = CandidateActionGenerator()
        candidates = gen.generate(context="search query", available_tools=["search", "calc"])
        assert len(candidates) == 2
        assert candidates[0].name == "search"

    def test_generate_max_limit(self):
        gen = CandidateActionGenerator(max_candidates=3)
        candidates = gen.generate(
            context="test",
            available_tools=["a", "b", "c", "d", "e"],
        )
        assert len(candidates) <= 3

    def test_generate_from_history(self):
        gen = CandidateActionGenerator()
        history = [{"action": "previous_action", "args": {"x": 1}}]
        candidates = gen.generate(context="test", history=history)
        assert any(c.name == "previous_action" for c in candidates)

    def test_evaluate_with_scorer(self):
        gen = CandidateActionGenerator()
        candidates = gen.generate(context="test", available_tools=["tool1"])
        scorer = lambda cand, ctx: 0.8  # noqa: E731
        gen.evaluate(candidates, context="test", scorer=scorer)
        assert candidates[0].expected_utility == 0.8

    def test_evaluate_heuristic(self):
        gen = CandidateActionGenerator()
        candidates = gen.generate(context="search", available_tools=["search_tool"])
        gen.evaluate(candidates, context="search")
        assert candidates[0].expected_utility > 0

    def test_select_best_exploit(self):
        gen = CandidateActionGenerator(exploration_rate=0.0)
        c1 = CandidateAction(name="a", expected_utility=0.3)
        c2 = CandidateAction(name="b", expected_utility=0.8)
        best = gen.select_best([c1, c2], exploit_only=True)
        assert best.name == "b"

    def test_select_best_empty(self):
        gen = CandidateActionGenerator()
        assert gen.select_best([]) is None

    def test_select_best_epsilon_greedy(self):
        rng = random.Random(42)
        gen = CandidateActionGenerator(exploration_rate=1.0, rng=rng)
        c1 = CandidateAction(name="a", expected_utility=0.9)
        c2 = CandidateAction(name="b", expected_utility=0.1)
        best = gen.select_best([c1, c2])
        assert best is not None

    def test_candidate_action_defaults(self):
        action = CandidateAction(name="test")
        assert action.args == {}
        assert action.expected_utility == 0.0
        assert action.source == "generated"

    def test_heuristic_score_source_weights(self):
        gen = CandidateActionGenerator()
        learned = CandidateAction(name="x", source="learned")
        generated = CandidateAction(name="x", source="generated")
        s_learned = gen._heuristic_score(learned, "x")
        s_generated = gen._heuristic_score(generated, "x")
        assert s_learned > s_generated
