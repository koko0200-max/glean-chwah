"""Agentic RAG 单元测试 — 全部使用 fake retriever，不依赖 chromadb / 网络 / LLM。

覆盖：
- 查询分解：单查询不拆、对比句拆 2+ 子查询、多实体拆分；
- 自适应路由：关键词型 → fts5、语义型 → vector、关系型 → hypergraph；
- 推理链：覆盖即终止、迭代改写后终止；
- 门面端到端：组件可注入，返回 AgenticResult。
"""

from __future__ import annotations

from gleanchwah.rag.agentic import (
    AdaptiveRouter,
    AgenticRAG,
    AgenticResult,
    QueryDecomposer,
    ReasoningChain,
    RouteDecision,
    Strategy,
)
from gleanchwah.rag.types import Chunk, RetrievalResult

# ── 测试桩：固定 chunk 列表的 fake retriever ──────────────────────────────


class FakeRetriever:
    """永远返回固定 chunks 的桩对象（用于“覆盖即终止”测试）。"""

    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        self.calls = 0
        self.last_strategy = None
        self.last_query = None

    def retrieve(self, query: str, strategy=None) -> RetrievalResult:
        self.calls += 1
        self.last_strategy = strategy
        self.last_query = query
        return RetrievalResult(chunks=list(self.chunks), query=query, method="fake")


class CountingFakeRetriever:
    """前 N 次返回 early（不覆盖），之后返回 later（覆盖）的桩对象。"""

    def __init__(self, early: list[Chunk], later: list[Chunk]) -> None:
        self.early = early
        self.later = later
        self.calls = 0
        self.queries: list[str] = []

    def retrieve(self, query: str, strategy=None) -> RetrievalResult:
        self.calls += 1
        self.queries.append(query)
        if self.calls < 2:
            return RetrievalResult(chunks=list(self.early), query=query, method="fake")
        return RetrievalResult(chunks=list(self.later), query=query, method="fake")


def _chunk(cid: str, text: str, score: float = 1.0) -> Chunk:
    return Chunk(id=cid, text=text, score=score)


# ── 1. 查询分解 ──────────────────────────────────────────────────────────


def test_decompose_single_query_not_split():
    d = QueryDecomposer()
    out = d.decompose("什么是向量数据库")
    assert out == ["什么是向量数据库"]


def test_decompose_comparison_split_two():
    d = QueryDecomposer()
    out = d.decompose("Python和Java区别")
    assert len(out) >= 2
    assert "Python" in out and "Java" in out


def test_decompose_comparison_with_spaces():
    d = QueryDecomposer()
    out = d.decompose("传统检索 对比 AgenticRAG 的优势")
    assert len(out) >= 2


def test_decompose_conjunction_split():
    d = QueryDecomposer()
    out = d.decompose("如何建立索引 并且 如何做查询优化")
    assert len(out) >= 2


def test_decompose_llm_enhanced_fallback_to_rules():
    # llm_fn 抛错 → 降级规则
    d = QueryDecomposer(llm_fn=lambda q: (_ for _ in ()).throw(RuntimeError("boom")))
    out = d.decompose("Python和Java区别")
    assert len(out) >= 2


def test_decompose_llm_used_when_present():
    d = QueryDecomposer(llm_fn=lambda q: "子查询一\n子查询二\n子查询三")
    out = d.decompose("复杂问题")
    assert out == ["子查询一", "子查询二", "子查询三"]


# ── 2. 自适应路由 ─────────────────────────────────────────────────────────


def test_route_keyword_to_fts5():
    r = AdaptiveRouter()
    dec = r.route("Redis 配置参数")
    assert isinstance(dec, RouteDecision)
    assert dec.strategy == Strategy.FTS5


def test_route_exact_identifier_to_fts5():
    r = AdaptiveRouter()
    dec = r.route("BGE-small-zh-v1.5")
    assert dec.strategy == Strategy.FTS5


def test_route_semantic_to_vector():
    r = AdaptiveRouter()
    dec = r.route("如何在高并发场景下设计一个低延迟的缓存淘汰策略")
    assert dec.strategy == Strategy.VECTOR


def test_route_relation_to_hypergraph():
    r = AdaptiveRouter()
    dec = r.route("用户 与 订单 的关联关系")
    assert dec.strategy == Strategy.HYPERGRAPH


def test_route_default_hybrid():
    r = AdaptiveRouter()
    # 中等长度、无关系词/语义疑问词/精确标识符/高密度短词 → 兜底 HYBRID
    dec = r.route("请解释一下机器学习模型训练流程")
    assert dec.strategy == Strategy.HYBRID
    assert dec.confidence > 0.0


# ── 3. 推理链 ────────────────────────────────────────────────────────────


def test_reasoning_chain_terminates_when_covered():
    chunks = [_chunk("c1", "python 是动态语言"), _chunk("c2", "java 是静态语言")]
    rc = ReasoningChain(max_iters=3, coverage_threshold=0.6)
    res = rc.run(
        "Python和Java区别",
        FakeRetriever(chunks),
        subqueries=["Python", "Java"],
        strategy=Strategy.FTS5,
    )
    assert isinstance(res, AgenticResult)
    assert res.iterations == 1
    assert res.coverage >= 0.6
    assert len(res.chunks) == 2


def test_reasoning_chain_iterates_then_terminates():
    early = [_chunk("x", "无关内容")]
    later = [_chunk("c1", "python 是动态语言"), _chunk("c2", "java 是静态语言")]
    fake = CountingFakeRetriever(early, later)
    rc = ReasoningChain(max_iters=3, coverage_threshold=0.6)
    res = rc.run(
        "Python和Java区别",
        fake,
        subqueries=["Python", "Java"],
        strategy=Strategy.FTS5,
    )
    # 第 1 轮未覆盖 → 改写 → 第 2 轮覆盖 → 终止
    assert fake.calls == 2
    assert res.iterations == 2
    assert res.coverage >= 0.6
    assert len(res.chunks) == 2


def test_reasoning_chain_respects_max_iters():
    # 永远不覆盖 → 跑满 max_iters
    fake = FakeRetriever([_chunk("x", "完全无关")])
    rc = ReasoningChain(max_iters=3, coverage_threshold=0.9)
    res = rc.run(
        "Python和Java区别",
        fake,
        subqueries=["Python", "Java"],
        strategy=Strategy.FTS5,
    )
    assert res.iterations == 3
    assert fake.calls == 3


# ── 4. 门面端到端 ─────────────────────────────────────────────────────────


def test_facade_end_to_end_with_injected_components():
    chunks = [_chunk("c1", "redis 是内存数据库"), _chunk("c2", "mysql 是关系数据库")]
    facade = AgenticRAG(
        decomposer=QueryDecomposer(),
        router=AdaptiveRouter(),
        reasoner=ReasoningChain(max_iters=3, coverage_threshold=0.6),
    )
    res = facade.search("Redis 配置参数", retriever=FakeRetriever(chunks))
    assert isinstance(res, AgenticResult)
    assert res.strategy == Strategy.FTS5.value
    assert len(res.chunks) == 2
    assert res.iterations >= 1


def test_facade_injects_custom_router():
    # 注入一个始终返回 HYPERGRAPH 的路由器，验证依赖注入生效
    custom_router = AdaptiveRouter()
    custom_router.route = lambda q: RouteDecision(Strategy.HYPERGRAPH, 0.99, {})
    chunks = [_chunk("c1", "用户与订单的关联")]
    facade = AgenticRAG(router=custom_router)
    res = facade.search("任意查询", retriever=FakeRetriever(chunks))
    assert res.strategy == Strategy.HYPERGRAPH.value


def test_facade_requires_retriever_or_kb():
    facade = AgenticRAG()
    try:
        facade.search("查询")
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_facade_uses_kb_manager_adapter():
    # 用一个 duck-typed kb_manager 桩验证 KBManagerAdapter 路径
    class FakeKB:
        def search(self, query):
            return RetrievalResult(chunks=[_chunk("k1", "知识库内容")], query=query)

    facade = AgenticRAG()
    res = facade.search("测试查询", kb_manager=FakeKB())
    assert isinstance(res, AgenticResult)
    assert len(res.chunks) == 1
