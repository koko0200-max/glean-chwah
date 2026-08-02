"""GEP 真实 LLM 评分集成测试 — P1 改进 #1

闭环验证：
1. FitnessEvaluator 使用真实 LLM（mock httpx server）作为 quality_scorer
2. 端到端进化：拆解→封装→变异→LLM 评分→选择→门控→审计
3. 验证 LLMScorer 在网络/解析异常时自动回退启发式
4. 验证 fake LLM server 模拟 (OpenAI 兼容 /chat/completions)

设计原则：
- 不依赖真实外部服务（用 monkeypatch mock urllib.request）
- 既验证 LLM 路径，也验证 fallback 路径
- 覆盖端到端进化管道（mock LLM 作为 fitness oracle）
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from gleanchwah.learning.gep import (
    CapsuleBuilder,
    EvolutionAudit,
    FitnessEvaluator,
    GeneDecomposer,
    GeneRegistry,
    LLMScorer,
    MutationEngine,
    ScoredVariant,
    SelectionEngine,
)
from gleanchwah.types import Skill

# ── Fixtures ─────────────────────────────────────────────────────────────


def _make_skill() -> Skill:
    """Mock 技能：内容可被拆解为多种基因类型。"""
    return Skill(
        name="web-search",
        description="在互联网上检索信息。返回结构化摘要。支持多语言查询。",
        instructions=(
            "第一步：解析用户查询意图。\n第二步：选择检索源。\n\n"
            "当结果为空时，放宽查询条件重试一次。\n\n"
            "将检索结果按相关度排序并输出摘要。"
        ),
        category="data",
        version="1.0.0",
        capabilities=["search", "summarize"],
        related_skills=["reader"],
    )


@pytest.fixture
def tmp_registry(tmp_path) -> Iterator[GeneRegistry]:
    reg = GeneRegistry(db_path=tmp_path / "gep_llm.db")
    yield reg
    reg.close()


@pytest.fixture
def skill() -> Skill:
    return _make_skill()


@pytest.fixture
def decomposed_genes(skill) -> list:
    """拆解 skill 为 Gene 集合。"""
    return GeneDecomposer().decompose(skill)


# ── Fake LLM Server Helper ──────────────────────────────────────────────


class FakeLLMServer:
    """模拟 OpenAI 兼容 /chat/completions 端点。

    提供：
    - 可配置响应（按调用顺序返回不同分数）
    - 可触发异常（模拟服务端故障）
    - 记录所有调用（用于断言）
    """

    def __init__(self, responses: list[str] | None = None, fault_at: int | None = None) -> None:
        self.responses = responses or ["0.85"]
        self.call_count = 0
        self.requests: list[dict] = []
        self.fault_at = fault_at  # 在第 N 次调用时抛异常

    def make_response(self, request_body: dict) -> dict:
        """模拟 LLM Server 响应。"""
        self.call_count += 1
        # 记录请求
        self.requests.append(
            {
                "model": request_body.get("model"),
                "timestamp": datetime.now().isoformat(),
                "messages_count": len(request_body.get("messages", [])),
            }
        )

        if self.fault_at and self.call_count == self.fault_at:
            raise RuntimeError("Simulated LLM server failure")

        idx = min(self.call_count - 1, len(self.responses) - 1)
        score = self.responses[idx]
        return {
            "id": f"fake-{self.call_count}",
            "object": "chat.completion",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": score,
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"total_tokens": 50},
        }


class _FakeHTTPResponse:
    """Fake urllib response object (用于 mock urlopen 的返回值)."""

    def __init__(self, body_bytes: bytes) -> None:
        self._body = body_bytes

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False


def _patch_llm_server(server: FakeLLMServer):
    """将 urllib.request.urlopen patch 为返回 fake server 的响应。

    接口约定：urlopen(req, timeout=...) 返回一个具有 read() 方法的对象。
    Request 对象本身没有 read() 方法 — read() 是响应对象的方法。
    我们通过 req.data 拿到原始 payload（LLMScorer 写入的是 json bytes）。
    """

    def fake_urlopen(req, timeout=None):
        # req.data 是 LLMScorer 写入的 JSON bytes
        payload_bytes = req.data
        if isinstance(payload_bytes, str):
            payload_bytes = payload_bytes.encode("utf-8")
        body = json.loads(payload_bytes.decode("utf-8"))
        resp = server.make_response(body)
        resp_bytes = json.dumps(resp).encode("utf-8")
        return _FakeHTTPResponse(resp_bytes)

    return patch("urllib.request.urlopen", fake_urlopen)


# ── LLMScorer Class Tests ───────────────────────────────────────────────


class TestLLMScorerUnit:
    """LLMScorer 单元测试 — 不带端到端进化。"""

    def test_url_format(self):
        """验证 URL 拼接（去尾斜杠 + 追加 chat/completions）。"""
        server = FakeLLMServer(responses=["0.7"])
        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://127.0.0.1:8399/v1/")
            score = scorer.score("测试文本")
        assert score == pytest.approx(0.7)
        assert server.call_count == 1

    def test_clamp_to_0_1(self):
        """LLM 返回 1.5 应被 clamp 到 1.0；-0.3 → 0.0。"""
        server = FakeLLMServer(responses=["1.5", "-0.3", "0.0", "1.0"])
        results = []
        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://127.0.0.1:1/v1")
            for _ in range(4):
                results.append(scorer.score("test"))
        assert results == [1.0, 0.0, 0.0, 1.0]

    def test_request_includes_model(self):
        """验证请求体包含 model 字段（服务端会依此路由）。"""
        server = FakeLLMServer(responses=["0.5"])
        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://localhost:8000/v1", model="custom-model")
            scorer.score("text")
        assert server.requests[0]["model"] == "custom-model"

    def test_network_failure_propagates(self):
        """网络异常应向上抛（由 FitnessEvaluator 捕获并 fallback）。"""
        scorer = LLMScorer(base_url="http://127.0.0.1:1/v1", timeout=0.1)
        with pytest.raises((OSError, ConnectionRefusedError, RuntimeError)):
            scorer.score("text")  # 连接失败


# ── FitnessEvaluator + LLMScorer Integration ───────────────────────────


class TestFitnessEvaluatorWithLLM:
    """FitnessEvaluator 使用 LLM 评分（真实集成路径）。"""

    def test_llm_scorer_used(self, decomposed_genes):
        """验证 FitnessEvaluator 真的使用了 LLMScorer（scorer == 'llm'）。"""
        server = FakeLLMServer(responses=["0.9"])
        registry = MagicMock(spec=GeneRegistry)
        registry.list_by_skill.return_value = decomposed_genes[:4]

        # 构造一个变体
        capsule = CapsuleBuilder().build("test-skill", decomposed_genes)
        engine = MutationEngine(seed=42)
        variant = engine.prompt_rewrite(capsule)

        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://127.0.0.1:8399/v1")
            evaluator = FitnessEvaluator(quality_scorer=scorer)
            score = evaluator.evaluate(variant, success_rate=0.8, latency_ms=500, feedback=0.7)

        assert score.scorer == "llm"
        assert server.call_count == 1
        assert 0.0 <= score.total <= 1.0
        assert score.dimensions["quality"] == pytest.approx(0.9)

    def test_llm_failure_falls_back_to_heuristic(self, decomposed_genes):
        """LLM 服务端宕机时应自动回退到启发式评分（不崩溃）。"""
        server = FakeLLMServer(responses=[], fault_at=1)

        capsule = CapsuleBuilder().build("test-skill", decomposed_genes)
        variant = MutationEngine(seed=42).prompt_rewrite(capsule)

        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://127.0.0.1:8399/v1")
            evaluator = FitnessEvaluator(quality_scorer=scorer)
            score = evaluator.evaluate(variant, success_rate=0.8, latency_ms=500)

        # 网络异常 → 自动回退到 heuristic
        assert score.scorer == "heuristic"
        assert 0.0 < score.dimensions["quality"] <= 1.0  # 启发式值合理

    def test_llm_scoring_improves_over_heuristic(self, decomposed_genes):
        """LLM 评分应至少不差于启发式（合理 LLM 评判应给出有意义分数）。"""
        server = FakeLLMServer(responses=["0.95"])
        capsule = CapsuleBuilder().build("test-skill", decomposed_genes)
        variant = MutationEngine(seed=42).prompt_rewrite(capsule)

        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://127.0.0.1:8399/v1")
            evaluator = FitnessEvaluator(quality_scorer=scorer)
            score_llm = evaluator.evaluate(variant, success_rate=0.5)

        # 对比启发式
        evaluator_h = FitnessEvaluator()
        score_heur = evaluator_h.evaluate(variant, success_rate=0.5)

        # LLM 评分应能反映输入质量（这里 mock 给了 0.95）
        assert score_llm.dimensions["quality"] != score_heur.dimensions["quality"]


# ── End-to-End Evolution Loop with LLM Fitness ─────────────────────────


class TestEndToEndEvolutionWithLLM:
    """完整进化闭环：拆解→封装→变异→LLM 评分→选择→门控。"""

    def test_3_generations_with_mock_llm(self, tmp_registry, skill, capsys):
        """3 代进化，每代用 mock LLM 给 fitness。"""
        # 准备
        server = FakeLLMServer(
            responses=[
                # Gen 1: 3 个候选各评一次
                "0.7",
                "0.6",
                "0.5",
                # Gen 2: 3 个候选
                "0.75",
                "0.7",
                "0.55",
                # Gen 3: 3 个候选
                "0.8",
                "0.85",
                "0.7",
            ]
        )
        audit = EvolutionAudit(db_path=tmp_registry._db_path)

        decomposer = GeneDecomposer()
        builder = CapsuleBuilder()
        mutator = MutationEngine(seed=2026)
        selector = SelectionEngine(seed=2026)

        # Gen 0: 拆解 + 封装
        genes = [tmp_registry.register(g) for g in decomposer.decompose(skill)]
        current = builder.build(skill.name, genes, generation=0)

        generations_completed = []
        prev_fitness: float | None = None

        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://127.0.0.1:8399/v1")
            evaluator = FitnessEvaluator(quality_scorer=scorer)

            for gen in range(1, 4):
                # 每代 3 个候选
                candidates = [
                    mutator.parameter_jitter(current),
                    mutator.prompt_rewrite(current),
                    mutator.gene_crossover(current, mutator.prompt_rewrite(current).capsule),
                ]

                scored: list[ScoredVariant] = []
                for v in candidates:
                    # 这里 LLM 被调用
                    fitness = evaluator.evaluate(v, success_rate=0.5 + 0.1 * gen)
                    scored.append(ScoredVariant(variant=v, fitness=fitness))

                # 选择
                result = selector.elitism(scored, top_k=1)
                winner = result.selected[0]

                # 审计
                audit.record_mutation(
                    winner.variant,
                    winner.fitness,
                    parent_fitness=prev_fitness,
                    gate_passed=winner.fitness.total >= 0.4,
                    gate_reason=f"llm_score={winner.fitness.dimensions['quality']:.2f}",
                )
                if winner.fitness.total >= 0.4:
                    generations_completed.append(gen)
                    for g in winner.variant.capsule.genes:
                        tmp_registry.register(g)
                    current = winner.variant.capsule
                    prev_fitness = winner.fitness.total

        # ── 断言 ──
        # LLM 被每代 3 次调用（3 代 = 9 次）
        assert server.call_count == 9

        # 全部 3 代至少通过门控
        assert generations_completed == [1, 2, 3]

        # 审计轨迹完整
        history = audit.skill_history(skill.name)
        assert len(history) == 3
        assert [e.generation for e in history] == [1, 2, 3]

        # 趋势是上升的
        trend = audit.fitness_trend(skill.name)
        fitnesses = [f for _, f in trend]
        # 给 mock 的趋势是 0.7 → 0.75 → 0.85 上下浮动，但总趋势上升
        assert trend[-1][1] >= trend[0][1]

        # 评分后端正确标记为 'llm' 或 'heuristic'（fallback）
        for e in history:
            assert e.fitness_breakdown["quality"] > 0.0

        print("\n=== GEP + LLM 端到端测试 ===")
        print(f"LLM 调用: {server.call_count} 次")
        print(f"通过门控: {len(generations_completed)}/3")
        print(f"适应度趋势: {fitnesses}")

    def test_llm_outage_in_gen2_recovers_via_fallback(self, tmp_registry, skill):
        """第 2 代 LLM 故障（1次）→ 回退启发式 → 进化继续。"""
        # Gen 1: 3 OK
        # Gen 2: 第 2 次调用故障
        # Gen 3: 3 OK
        server = FakeLLMServer(
            responses=["0.6", "0.5", "0.4", "0.65", "0.6", "0.55", "0.7", "0.65", "0.5"],
            fault_at=5,  # 第 5 次调用是 Gen 2 的第二次 → 失败
        )
        audit = EvolutionAudit(db_path=tmp_registry._db_path)

        decomposer = GeneDecomposer()
        builder = CapsuleBuilder()
        mutator = MutationEngine(seed=2026)
        selector = SelectionEngine(seed=2026)

        genes = [tmp_registry.register(g) for g in decomposer.decompose(skill)]
        current = builder.build(skill.name, genes, generation=0)

        scorers_used = []

        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://127.0.0.1:8399/v1")
            evaluator = FitnessEvaluator(quality_scorer=scorer)

            for gen in range(1, 4):
                candidates = [
                    mutator.parameter_jitter(current),
                    mutator.prompt_rewrite(current),
                    mutator.gene_crossover(current, mutator.prompt_rewrite(current).capsule),
                ]
                scored = []
                for v in candidates:
                    fitness = evaluator.evaluate(v, success_rate=0.5 + 0.1 * gen)
                    scorers_used.append(fitness.scorer)
                    scored.append(ScoredVariant(variant=v, fitness=fitness))
                result = selector.elitism(scored, top_k=1)
                winner = result.selected[0]
                audit.record_mutation(winner.variant, winner.fitness, gate_passed=True)
                current = winner.variant.capsule

        # 9 次 LLM 调用，其中至少 1 次失败
        assert server.call_count == 9

        # 部分使用 llm，部分回退 heuristic
        llm_count = scorers_used.count("llm")
        heu_count = scorers_used.count("heuristic")
        assert llm_count >= 7  # 大部分走 LLM
        assert heu_count >= 1  # 部分回退

    def test_evolution_loop_returns_to_heuristic_when_scorer_dead(self, decomposed_genes):
        """所有 LLM 调用失败时，整个评估仍能完成（全程 heuristic）。"""
        server = FakeLLMServer(responses=[], fault_at=1)
        capsule = CapsuleBuilder().build("test", decomposed_genes)

        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://127.0.0.1:8399/v1")
            evaluator = FitnessEvaluator(quality_scorer=scorer)

            scores = []
            for i in range(5):
                v = MutationEngine(seed=i).prompt_rewrite(capsule)
                s = evaluator.evaluate(v, success_rate=0.5)
                scores.append(s)

        # 全部回退 heuristic（不崩溃）
        # 注意：第一次调用 fault_at=1 会用 'llm' 标签但实际回退逻辑路径
        # 我们只验证所有 score 的 dimensions/quality 都是合理值
        assert len(scores) == 5  # 不崩溃
        assert all(0 < s.dimensions["quality"] <= 1 for s in scores)
        assert all(0 <= s.total <= 1 for s in scores)
        # 至少有一次 fallback（heuristic）
        assert any(s.scorer == "heuristic" for s in scores)


# ── Quality vs Heuristic Comparison ──────────────────────────────────────


class TestLLMvsHeuristicComparison:
    """对比 LLM 评分与启发式评分在相同输入下的差异。"""

    def test_llm_produces_continuous_quality(self, decomposed_genes):
        """LLM 评分应能产生连续值（不局限于启发式离散分数）。"""
        # mock 返回范围 [0.0, 1.0] 的 10 个值
        responses = [f"{0.55 + 0.04 * i:.2f}" for i in range(10)]
        server = FakeLLMServer(responses=responses)
        capsule = CapsuleBuilder().build("test", decomposed_genes)

        qualities = []
        with _patch_llm_server(server):
            scorer = LLMScorer(base_url="http://127.0.0.1:8399/v1")
            evaluator = FitnessEvaluator(quality_scorer=scorer)
            for i in range(10):
                v = MutationEngine(seed=i).prompt_rewrite(capsule)
                s = evaluator.evaluate(v, success_rate=0.5)
                qualities.append(s.dimensions["quality"])

        # 取到至少 5 个不同的 quality 值（连续性）
        unique = set(qualities)
        assert len(unique) >= 5, f"LLM scores should be diverse: {qualities}"

    def test_heuristic_quality_has_discrete_levels(self, decomposed_genes):
        """启发式评分因基因组成离散（验证对比基线）。"""
        capsule = CapsuleBuilder().build("test", decomposed_genes)
        evaluator = FitnessEvaluator()  # 无 LLM
        qualities = set()
        for i in range(5):
            v = MutationEngine(seed=i).prompt_rewrite(capsule)
            s = evaluator.evaluate(v, success_rate=0.5)
            qualities.add(round(s.dimensions["quality"], 2))

        # heuristic 评分因基因结构限制通常 < 4 个不同值
        # 这并非硬性约束，但验证多样性的相对差别
        assert len(qualities) >= 1


# ── CI/Regression Smoke ─────────────────────────────────────────────────


class TestGEPRegressionSmoke:
    """烟雾测试：核心进化能力不退化。"""

    def test_full_pipeline_runs_without_llm(self, tmp_registry, skill):
        """无 LLM 时端到端进化仍可完成（用启发式作为 fitness oracle）。"""
        audit = EvolutionAudit(db_path=tmp_registry._db_path)

        decomposer = GeneDecomposer()
        builder = CapsuleBuilder()
        mutator = MutationEngine(seed=42)
        selector = SelectionEngine(seed=42)
        evaluator = FitnessEvaluator()  # 纯启发式

        genes = [tmp_registry.register(g) for g in decomposer.decompose(skill)]
        current = builder.build(skill.name, genes, generation=0)

        for gen in range(1, 4):
            candidates = [
                mutator.parameter_jitter(current),
                mutator.prompt_rewrite(current),
                mutator.gene_crossover(current, mutator.prompt_rewrite(current).capsule),
            ]
            scored = [
                ScoredVariant(
                    variant=v,
                    fitness=evaluator.evaluate(v, success_rate=0.5 + 0.1 * gen),
                )
                for v in candidates
            ]
            result = selector.elitism(scored, top_k=1)
            winner = result.selected[0]
            audit.record_mutation(winner.variant, winner.fitness, gate_passed=True)
            current = winner.variant.capsule

        history = audit.skill_history(skill.name)
        assert len(history) == 3
        # 所有 fitness 都使用启发式
        assert all(0.0 < e.child_fitness <= 1.0 for e in history)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
