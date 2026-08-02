"""Agentic RAG — 查询分解、自适应检索路由、推理链（检索编排前置层）。

本模块在既有 ``retriever`` / ``kb_manager`` / ``rerank`` 之上提供一层
"Agentic" 编排能力，对应业界 Agentic RAG 方法论的三板斧：

1. 查询分解（QueryDecomposer）：把复杂查询拆为若干子查询；
2. 自适应检索路由（AdaptiveRouter）：按查询特征在 fts5 / vector /
   hybrid / hypergraph 四种策略间路由，并给出置信度；
3. 推理链（ReasoningChain）：检索-推理交替迭代，评估覆盖度不足则改写
   查询再检索，最终汇总、去重、重排。

设计原则：
- 纯规则引擎为主，LLM 为可选增强（通过 ``llm_fn`` 注入），**绝不 import
  任何 LLM SDK**，无 LLM 依赖时完全降级为规则模式；
- 所有组件均可依赖注入，便于测试；不改动既有检索器内部逻辑；
- 门面 ``AgenticRAG`` 提供 ``search(query, kb_manager, retriever)`` 一站式入口。
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from gleanchwah.rag.types import Chunk, RetrievalResult

logger = logging.getLogger(__name__)


# ── 共享：轻量实体抽取（零依赖，避免与 hypergraph 强耦合） ──────────────────

_CN_STOPWORDS = {
    "什么",
    "怎么",
    "如何",
    "为什么",
    "哪些",
    "哪个",
    "谁",
    "哪里",
    "何时",
    "区别",
    "对比",
    "比较",
    "差异",
    "不同",
    "优缺点",
    "优劣",
    "优势",
    "好处",
    "特点",
    "定义",
    "含义",
    "意思",
    "作用",
    "用途",
    "简介",
    "概述",
    "介绍",
    "是",
    "的",
    "了",
    "和",
    "与",
    "及",
    "在",
    "我",
    "你",
    "他",
    "它",
    "这",
    "那",
    "一种",
    "可以",
    "还是",
    "以及",
    "并且",
    "而且",
    "同时",
    "此外",
    "另外",
    "还有",
    "我们",
    "他们",
    "自己",
    "这个",
    "那个",
    "一个",
    "没有",
    "就是",
    "进行",
    "通过",
    "对于",
    "关于",
    "是否",
    "因为",
    "所以",
    "如果",
}

_EN_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "into",
    "your",
    "are",
    "use",
    "using",
    "based",
    "via",
    "when",
    "then",
    "what",
    "how",
    "why",
    "is",
    "of",
    "to",
    "a",
    "an",
    "can",
    "does",
    "or",
    "not",
    "it",
    "in",
    "on",
    "as",
    "by",
    "at",
    "be",
    "do",
    "if",
    "so",
    "but",
    "we",
    "you",
    "they",
    "their",
    "our",
    "its",
    "vs",
    "versus",
}

_CN_TERM_RE = re.compile(r"[\u4e00-\u9fff]{2,5}")
_EN_TERM_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+#.\-]{1,}")


def extract_entities(text: str) -> list[str]:
    """从文本中抽取实体（英文标识符 + 中文 2~5 字术语），去停用词、保序去重。"""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for m in _EN_TERM_RE.findall(text):
        ml = m.lower()
        if ml in _EN_STOPWORDS or len(ml) < 2:
            continue
        if ml not in seen:
            seen.add(ml)
            found.append(ml)
    for m in _CN_TERM_RE.findall(text):
        if m in _CN_STOPWORDS:
            continue
        if m not in seen:
            seen.add(m)
            found.append(m)
    return found


def _strip_entities(text: str, entities: list[str]) -> str:
    """从文本中移除已知实体，返回剩余上下文（用于多实体拆分）。"""
    s = text
    for e in entities:
        s = s.replace(e, " ")
    return s


# ── 策略枚举与路由决策 ─────────────────────────────────────────────────────


class Strategy(StrEnum):
    """检索策略枚举；继承自 str 便于序列化与日志输出。"""

    FTS5 = "fts5"  # 关键词 / 精确匹配检索
    VECTOR = "vector"  # 语义向量检索
    HYBRID = "hybrid"  # 混合检索（默认兜底）
    HYPERGRAPH = "hypergraph"  # 实体关系推理（超图多跳）


@dataclass
class RouteDecision:
    """一次路由决策的结果。"""

    strategy: Strategy
    confidence: float
    signals: dict[str, float] = field(default_factory=dict)


@dataclass
class AgenticResult(RetrievalResult):
    """门面 / 推理链的统一返回类型，携带 Agentic 元信息（仍是 RetrievalResult）。"""

    strategy: str = "agentic"
    subqueries: list[str] = field(default_factory=list)
    iterations: int = 0
    coverage: float = 0.0


# ── 1. 查询分解 ───────────────────────────────────────────────────────────

_COMPARE_WORDS = [
    "哪个更好",
    "哪个好",
    "优缺点",
    "优劣",
    "区别",
    "差异",
    "不同",
    "对比",
    "比较",
    "优势",
    "好处",
    "特点",
    "有何不同",
]
_COMPARE_CONNECTORS = ["和", "与", "及", "同", "跟", "vs", "vs.", "versus", "对比", "比较"]
_CONJUNCTION_RE = re.compile(
    r"(?:并且|而且|同时|以及|此外|另外|还有| 和 | 与 | 及 | and | or | plus | furthermore )"
)
_SPLIT_PUNCT = [",", "，", ";", "；", "、", "\n", "\t"]


class QueryDecomposer:
    """复杂查询分解器。

    以规则引擎为主；若注入 ``llm_fn``，则优先用 LLM 增强（LLM 失败或返回空时
    自动降级回规则）。绝不 import 任何 LLM SDK。

    Args:
        llm_fn: 可选，签名为 ``Callable[[str], str | list[str]]`` 的 LLM 调用，
            输入原查询，输出子查询列表（文本或换行/编号分隔字符串）。
        max_subqueries: 子查询数量上限。
    """

    def __init__(
        self,
        llm_fn: Callable[[str], str] | None = None,
        max_subqueries: int = 6,
    ) -> None:
        self.llm_fn = llm_fn
        self.max_subqueries = max_subqueries

    def decompose(self, query: str) -> list[str]:
        """把查询拆为子查询列表；单查询不解。

        Returns:
            子查询字符串列表（至少含 1 项；若输入为空则返回空列表）。
        """
        query = (query or "").strip()
        if not query:
            return []
        # 1) LLM 增强路径（可选）
        if self.llm_fn is not None:
            subs = self._llm_decompose(query)
            if subs:
                return subs[: self.max_subqueries]
        # 2) 规则路径
        return self._rule_decompose(query)

    # --- LLM 路径 ----------------------------------------------------------

    def _llm_decompose(self, query: str) -> list[str]:
        try:
            raw = self.llm_fn(query)  # type: ignore[call-arg]
        except Exception as e:  # LLM 不可用 → 安全降级
            logger.debug("llm_fn decompose failed, fallback to rules: %s", e)
            return []
        if not raw:
            return []
        items = list(raw) if isinstance(raw, list) else re.split(r"[\n;；]+", str(raw))
        subs: list[str] = []
        for it in items:
            it = it.strip()
            it = re.sub(r"^\s*\d+[.、)]\s*", "", it)  # 去掉 "1. " 前缀
            if it:
                subs.append(it)
        return subs

    # --- 规则路径 ----------------------------------------------------------

    def _rule_decompose(self, query: str) -> list[str]:
        # a) 对比句式（A 和 B 的区别 / 对比 / 比较 ...）
        comp = self._split_comparison(query)
        if comp:
            return comp[: self.max_subqueries]
        # b) 多实体且无显式连接词：按实体拆分并保留剩余上下文
        ents = extract_entities(query)
        if len(ents) >= 2:
            non_ent = _strip_entities(query, ents).strip()
            if non_ent:
                return [f"{e} {non_ent}".strip() for e in ents][: self.max_subqueries]
        # c) 连接词 / 标点切分
        parts = self._split_conjunction(query)
        if len(parts) >= 2:
            return parts[: self.max_subqueries]
        # d) 单一查询，不分解
        return [query]

    def _find_compare_word(self, query: str) -> str | None:
        for w in sorted(_COMPARE_WORDS, key=len, reverse=True):
            if w in query:
                return w
        return None

    def _split_comparison(self, query: str) -> list[str] | None:
        cw = self._find_compare_word(query)
        if cw is None:
            return None
        conn_alt = "|".join(re.escape(c) for c in _COMPARE_CONNECTORS)
        m = re.search(r"(.+?)\s*(?:" + conn_alt + r")\s*(.+?)\s*" + re.escape(cw), query)
        if m:
            a, b = m.group(1).strip(), m.group(2).strip()
            if a and b:
                return [a, b]
        # 退化：直接以对比词断开
        parts = [p.strip() for p in re.split(re.escape(cw), query) if p.strip()]
        return parts if len(parts) >= 2 else None

    def _split_conjunction(self, query: str) -> list[str]:
        s = query
        for p in _SPLIT_PUNCT:
            s = s.replace(p, " ")
        parts = [p.strip() for p in _CONJUNCTION_RE.split(s) if p and p.strip()]
        return [o for o in parts if len(o) >= 1]


# ── 2. 自适应检索路由 ─────────────────────────────────────────────────────

_RELATION_WORDS = [
    "关系",
    "关联",
    "依赖",
    "因果",
    "影响",
    "导致",
    "包含",
    "组成",
    "属于",
    "链接",
    "图谱",
    "网络",
    "路径",
    "映射",
    "对应",
    "相连",
    "耦合",
    "继承",
    "related",
    "depends",
    "cause",
    "link",
    "graph",
    "network",
    "map",
    "couple",
]
_SEMANTIC_WORDS = ["为什么", "如何", "怎么", "怎样", "how", "why", "what"]
_EXACT_IDENT_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*[-][A-Za-z0-9_]+|[A-Z][a-z]+[A-Z][A-Za-z0-9]*")
_QUOTE_RE = re.compile(r"[\"']")


class AdaptiveRouter:
    """按查询特征自适应选择检索策略。

    决策优先级（高 → 低）：
    1. 关系推理：含关系词且实体数 >= 2 → HYPERGRAPH；
    2. 精确匹配意图：短查询含标识符 / 引号 / "X 是什么" → FTS5；
    3. 高关键词密度 + 短查询且无关词 → FTS5；
    4. 长查询或语义疑问词（如何 / 为什么 / how / why）→ VECTOR；
    5. 兜底 → HYBRID。

    Args:
        density_threshold: 关键词密度阈值（默认 0.5）。
        short_len: 判定为短查询的长度（默认 14 字符）。
        long_len: 判定为长查询的长度（默认 20 字符）。
    """

    def __init__(
        self,
        density_threshold: float = 0.5,
        short_len: int = 14,
        long_len: int = 20,
    ) -> None:
        self.density_threshold = density_threshold
        self.short_len = short_len
        self.long_len = long_len

    def route(self, query: str) -> RouteDecision:
        """返回 (策略, 置信度, 信号字典)。"""
        q = (query or "").strip()
        sig = self._features(q)
        if sig["relation_hits"] >= 1 and sig["entity_count"] >= 2:
            return RouteDecision(Strategy.HYPERGRAPH, 0.90, sig)
        if sig["exact_match"]:
            return RouteDecision(Strategy.FTS5, 0.85, sig)
        if sig["keyword_density"] >= self.density_threshold and len(q) <= self.short_len:
            return RouteDecision(Strategy.FTS5, 0.80, sig)
        if len(q) >= self.long_len or sig["semantic_question"]:
            return RouteDecision(Strategy.VECTOR, 0.80, sig)
        return RouteDecision(Strategy.HYBRID, 0.70, sig)

    # --- 特征抽取 ----------------------------------------------------------

    def _features(self, q: str) -> dict[str, float]:
        entities = extract_entities(q)
        relation_hits = sum(1 for w in _RELATION_WORDS if w in q)
        semantic_question = any(w in q for w in _SEMANTIC_WORDS)
        has_ident = bool(_EXACT_IDENT_RE.search(q))
        has_quote = bool(_QUOTE_RE.search(q))
        # 精确匹配意图：标识符 / 引号 / "X 是什么" 形态 / 短且含实体
        exact_match = (
            has_ident
            or has_quote
            or bool(re.search(r".{1,20}(是什么|的定义|definition of|what is)", q))
            or (len(q) <= 8 and len(entities) >= 1 and not semantic_question and relation_hits == 0)
        )
        # 关键词密度：内容实体数相对查询长度的比例（截断到 1.0）
        density = min(1.0, len(entities) / max(1, len(q) // 4))
        return {
            "entity_count": float(len(entities)),
            "relation_hits": float(relation_hits),
            "semantic_question": 1.0 if semantic_question else 0.0,
            "has_identifier": 1.0 if has_ident else 0.0,
            "has_quote": 1.0 if has_quote else 0.0,
            "exact_match": 1.0 if exact_match else 0.0,
            "keyword_density": density,
            "length": float(len(q)),
        }


# ── 3. 推理链 ─────────────────────────────────────────────────────────────


def _keywords(text: str) -> list[str]:
    """子查询关键词（用于覆盖度评估），回退到实体集合。"""
    return extract_entities(text)


class ReasoningChain:
    """检索-推理交替迭代的推理链。

    每轮：检索 → 评估子查询覆盖度（关键词命中率）→ 不足则改写查询再检索 →
    最终汇总、去重、重排输出。

    Args:
        max_iters: 最大迭代轮数（默认 3）。
        coverage_threshold: 覆盖度阈值（默认 0.6），达到即提前终止。
        reranker: 可选重排器，需提供 ``rerank(query, chunks) -> list[Chunk]``。
    """

    def __init__(
        self,
        max_iters: int = 3,
        coverage_threshold: float = 0.6,
        reranker: Any = None,
    ) -> None:
        self.max_iters = max_iters
        self.coverage_threshold = coverage_threshold
        self.reranker = reranker

    def run(
        self,
        query: str,
        retriever: Any,
        subqueries: list[str] | None = None,
        strategy: Strategy | None = None,
    ) -> AgenticResult:
        """执行推理链。

        Args:
            query: 原始查询。
            retriever: 兼容对象，需提供 ``retrieve(query, strategy=None) ->
                RetrievalResult``（门面会负责把 Retriever / KBManager 适配成此接口）。
            subqueries: 子查询列表；缺省时退化为 ``[query]``。
            strategy: 路由策略，逐轮透传给 retriever。

        Returns:
            AgenticResult（含 chunks / iterations / coverage / strategy 等）。
        """
        subqueries = subqueries or [query]
        collected: dict[str, Chunk] = {}
        last_query = query
        iters = 0
        coverage = 0.0

        for iters in range(1, self.max_iters + 1):  # noqa: B007
            result = self._retrieve(retriever, last_query, strategy)
            # 仅保留本轮检索结果：推理链通过改写查询逐轮收敛，最终输出应为
            # 覆盖度达标的最后一轮证据，避免混入早期未覆盖的无关片段。
            collected = {c.id: c for c in result.chunks}
            coverage = self._coverage(subqueries, list(collected.values()))
            if coverage >= self.coverage_threshold:
                break
            # 覆盖不足 → 改写查询（追加未覆盖子查询关键词）
            last_query = self._rewrite(query, subqueries, list(collected.values()))

        final = self._finalize(list(collected.values()), query)
        return AgenticResult(
            chunks=final,
            query=query,
            total_time_ms=0.0,
            method="agentic",
            strategy=(strategy.value if strategy else "agentic"),
            subqueries=list(subqueries),
            iterations=iters,
            coverage=coverage,
        )

    # --- 内部步骤 ----------------------------------------------------------

    def _retrieve(self, retriever: Any, query: str, strategy: Strategy | None) -> RetrievalResult:
        try:
            return retriever.retrieve(query, strategy=strategy)
        except TypeError:
            return retriever.retrieve(query)

    def _subq_covered(self, subq: str, chunks: list[Chunk]) -> bool:
        kws = _keywords(subq)
        if not kws:
            return True
        for ch in chunks:
            text = getattr(ch, "text", None) or ""
            if all(kw in text for kw in kws):
                return True
        return False

    def _coverage(self, subqueries: list[str], chunks: list[Chunk]) -> float:
        if not subqueries:
            return 1.0
        covered = sum(1 for sq in subqueries if self._subq_covered(sq, chunks))
        return covered / len(subqueries)

    def _rewrite(self, query: str, subqueries: list[str], chunks: list[Chunk]) -> str:
        uncovered = [sq for sq in subqueries if not self._subq_covered(sq, chunks)]
        if not uncovered:
            # 已全覆盖但整体仍低于阈值：放宽，追加原查询关键词
            return f"{query} {' '.join(_keywords(query))}".strip()
        return f"{query} {' '.join(uncovered)}".strip()

    def _finalize(self, chunks: list[Chunk], query: str) -> list[Chunk]:
        if self.reranker is not None:
            try:
                return self.reranker.rerank(query, chunks)
            except Exception as e:  # 重排失败则回退简单排序
                logger.debug("reranker failed, fallback to score sort: %s", e)
        chunks.sort(key=lambda c: float(getattr(c, "score", 0.0) or 0.0), reverse=True)
        return chunks


# ── 检索调度适配（把既有 Retriever / KBManager 统一为 retrieve(query, strategy)） ──


class RetrieverAdapter:
    """把既有 ``Retriever`` 适配为 ``retrieve(query, strategy)`` 接口。

    - VECTOR 策略 → ``retriever.retrieve_vector_only``；
    - 其余（fts5 / hybrid / hypergraph 在 Retriever 中均走混合检索）→ ``retriever.retrieve``。
    """

    def __init__(self, retriever: Any) -> None:
        self.rt = retriever

    def retrieve(self, query: str, strategy: Strategy | None = None) -> RetrievalResult:
        if strategy == Strategy.VECTOR and hasattr(self.rt, "retrieve_vector_only"):
            return self.rt.retrieve_vector_only(query)
        return self.rt.retrieve(query, collection=None)


class CallableRetriever:
    """包裹一个 ``retrieve(query, strategy=None)`` 风格的对象（含测试桩）。"""

    def __init__(self, retriever: Any) -> None:
        self.rt = retriever

    def retrieve(self, query: str, strategy: Strategy | None = None) -> RetrievalResult:
        try:
            return self.rt.retrieve(query, strategy=strategy)
        except TypeError:
            return self.rt.retrieve(query)


class KBManagerAdapter:
    """把 ``KBManager.search(query) -> RetrievalResult`` 适配为统一接口。"""

    def __init__(self, kb_manager: Any) -> None:
        self.kb = kb_manager

    def retrieve(self, query: str, strategy: Strategy | None = None) -> RetrievalResult:
        return self.kb.search(query)


# ── 门面 ──────────────────────────────────────────────────────────────────


class AgenticRAG:
    """Agentic RAG 门面：组合分解 / 路由 / 推理链的一站式入口。

    组件（decomposer / router / reasoner）全部可依赖注入；检索后端
    （retriever / kb_manager）可在 ``search`` 调用时传入。

    Args:
        decomposer: 查询分解器（默认 QueryDecomposer）。
        router: 自适应路由器（默认 AdaptiveRouter）。
        reasoner: 推理链（默认 ReasoningChain）。
        retriever: 默认检索器（可选）。
        kb_manager: 默认知识库管理器（可选）。
    """

    def __init__(
        self,
        decomposer: QueryDecomposer | None = None,
        router: AdaptiveRouter | None = None,
        reasoner: ReasoningChain | None = None,
        retriever: Any = None,
        kb_manager: Any = None,
    ) -> None:
        self.decomposer = decomposer or QueryDecomposer()
        self.router = router or AdaptiveRouter()
        self.reasoner = reasoner or ReasoningChain()
        self.retriever = retriever
        self.kb_manager = kb_manager

    def search(
        self,
        query: str,
        kb_manager: Any = None,
        retriever: Any = None,
    ) -> AgenticResult:
        """一站式 Agentic 检索。

        Args:
            query: 用户查询。
            kb_manager: 调用级知识库管理器（优先于实例默认）。
            retriever: 调用级检索器（优先于实例默认）。

        Returns:
            AgenticResult（RetrievalResult 子类），含策略、子查询、迭代轮数、
            覆盖度与已去重重排的 chunks。
        """
        kb = kb_manager or self.kb_manager
        rt = retriever or self.retriever
        dispatch = self._build_dispatch(kb, rt)

        subqueries = self.decomposer.decompose(query)
        decision = self.router.route(query)

        result = self.reasoner.run(
            query, dispatch, subqueries=subqueries, strategy=decision.strategy
        )
        # 门面补充路由元信息（推理链已填 strategy，此处确保与决策一致）
        result.strategy = decision.strategy.value
        result.subqueries = subqueries
        return result

    def _build_dispatch(self, kb: Any, rt: Any) -> Any:
        if rt is not None:
            # 既有 Retriever：映射到 retrieve_vector_only / retrieve
            if hasattr(rt, "retrieve_vector_only") and not hasattr(rt, "retrieve_strategy"):
                return RetrieverAdapter(rt)
            # 测试桩 / 自定义：统一 retrieve(query, strategy)
            return CallableRetriever(rt)
        if kb is not None:
            return KBManagerAdapter(kb)
        raise ValueError("AgenticRAG.search 需要 retriever 或 kb_manager")
