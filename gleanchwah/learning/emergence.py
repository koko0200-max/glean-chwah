"""涌现式行为聚类（Emergent Clustering）。

参考 Vermes 2.3.5 emergent_clusterer 的思想，但完全用标准库重写：

1. 纯 Python 实现的 DBSCAN（不依赖 sklearn），距离函数可注入；
2. ``TraceVectorizer``：把 ``ExecutionTrace`` 向量化为稀疏特征字典
   （工具词袋 + 序列 n-gram 哈希 + 参数键哈希）；
3. ``EmergentClusterer``：对追踪记录做聚类，产出 ``BehaviorCluster``；
4. ``SkillCandidateExtractor``：从高频高成功率的簇提炼
   ``SkillCandidate``，并可通过 ``to_crystallizer_input()`` 对接
   现有 ``Crystallizer.crystallize`` 的 reflection 接口。

设计约束：零第三方依赖（仅标准库）、纯函数式距离、向量为
``dict[str, float]``（稀疏表示），便于注入自定义距离做可测试性验证。
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from gleanchwah.types import ExecutionTrace

logger = logging.getLogger(__name__)


# ── 纯标准库 DBSCAN ────────────────────────────────────────────────────────


def euclidean_distance(a: dict[str, float], b: dict[str, float]) -> float:
    """稀疏向量的欧氏距离（仅遍历并集维度）。

    Args:
        a: 特征字典（维度 -> 权重）。
        b: 特征字典（维度 -> 权重）。

    Returns:
        两向量的欧氏距离。
    """
    total = 0.0
    for key in set(a) | set(b):
        diff = a.get(key, 0.0) - b.get(key, 0.0)
        total += diff * diff
    return math.sqrt(total)


@dataclass
class DBSCANResult:
    """DBSCAN 拟合结果。

    属性：
        labels: 每个点的簇标号；``-1`` 表示噪声点。
        n_clusters: 发现的簇数量（不含噪声）。
        core_samples: 每个点是否为核点（在簇内且邻域达成 min_samples）。
    """

    labels: list[int]
    n_clusters: int
    core_samples: list[bool]


class DBSCAN:
    """纯 Python 实现的 DBSCAN 密度聚类。

    距离函数可注入（默认欧氏距离，作用于稀疏特征字典）。
    邻域定义包含点自身，与 sklearn 的 ``min_samples`` 语义一致：
    核点需满足 ``|N_eps(p)| >= min_samples``。

    Args:
        eps: 邻域半径（距离阈值）。
        min_samples: 成为核点所需的邻域最小样本数。
        metric: 距离函数 ``(a, b) -> float``，可注入。
    """

    def __init__(
        self,
        eps: float = 0.5,
        min_samples: int = 3,
        metric: Callable[[Any, Any], float] | None = None,
    ) -> None:
        self.eps = eps
        self.min_samples = min_samples
        self.metric = metric or euclidean_distance

    def fit(self, points: list) -> DBSCANResult:
        """对点集执行 DBSCAN，返回每个点的簇标号。

        Args:
            points: 任意可哈希/可比较的点列表（如特征字典）。

        Returns:
            ``DBSCANResult``，``labels[i]`` 为点 ``i`` 的簇标号（``-1`` 噪声）。
        """
        n = len(points)
        labels: list[int] = [-1] * n  # 默认 -1（噪声）
        visited: list[bool] = [False] * n
        is_core: list[bool] = [False] * n
        cluster_id = 0

        for i in range(n):
            if visited[i]:
                continue
            visited[i] = True
            neighbors = self._region_query(points, i)
            if len(neighbors) < self.min_samples:
                continue  # 邻域不足 -> 暂留噪声
            is_core[i] = True
            labels[i] = cluster_id
            # 种子队列扩展
            queue = list(neighbors)
            k = 0
            while k < len(queue):
                j = queue[k]
                k += 1
                if not visited[j]:
                    visited[j] = True
                    j_neighbors = self._region_query(points, j)
                    if len(j_neighbors) >= self.min_samples:
                        is_core[j] = True
                        for x in j_neighbors:
                            if x not in queue:
                                queue.append(x)
                if labels[j] == -1:
                    labels[j] = cluster_id
            cluster_id += 1

        core_samples = [is_core[i] and labels[i] != -1 for i in range(n)]
        return DBSCANResult(labels=labels, n_clusters=cluster_id, core_samples=core_samples)

    def fit_predict(self, points: list) -> list[int]:
        """便捷方法：直接返回每个点的簇标号列表。"""
        return self.fit(points).labels

    def _region_query(self, points: list, i: int) -> list[int]:
        """返回点 ``i`` 的 ``eps`` 邻域索引（含点自身，距离 0）。"""
        neigh: list[int] = []
        for j in range(len(points)):
            if self.metric(points[i], points[j]) <= self.eps:
                neigh.append(j)
        return neigh


# ── TraceVectorizer ─────────────────────────────────────────────────────────


def _tokenize(text: str) -> list[str]:
    """按非字母数字字符切分查询为小写 token。"""
    return list("".join(c if c.isalnum() else " " for c in text).lower().split())


class TraceVectorizer:
    """把 ``ExecutionTrace`` 向量化为稀疏特征字典。

    特征构成：
        - 工具词袋：``tool:<name>`` -> 调用次数；
        - 序列 n-gram（bigram/trigram）：``seq<n>:<a>><b>...`` -> 出现次数；
        - 参数键哈希：``arg:<tool>:<arg_key>`` -> 出现次数；
        - （可选）查询词：``q:<token>``。

    成败信号不进入特征向量（成功率在簇层面单独统计），
    以保证聚类只反映"行为模式"而非结果。

    Args:
        ngram_min: 序列 n-gram 最小阶（含）。
        ngram_max: 序列 n-gram 最大阶（含）。
        include_query: 是否把查询词纳入特征。
    """

    def __init__(
        self,
        ngram_min: int = 1,
        ngram_max: int = 3,
        include_query: bool = False,
    ) -> None:
        self.ngram_min = max(1, ngram_min)
        self.ngram_max = max(self.ngram_min, ngram_max)
        self.include_query = include_query

    def vectorize(self, trace: ExecutionTrace) -> dict[str, float]:
        """将单条追踪记录向量化。

        Args:
            trace: 待向量化的 ``ExecutionTrace``。

        Returns:
            稀疏特征字典 ``feature -> weight``。
        """
        vec: dict[str, float] = {}
        tool_names = [tc.name for tc in (trace.tool_calls or [])]

        # 工具词袋
        for name in tool_names:
            key = f"tool:{name}"
            vec[key] = vec.get(key, 0.0) + 1.0

        # 序列 n-gram
        for n in range(self.ngram_min, self.ngram_max + 1):
            if len(tool_names) < n:
                continue
            for w in range(0, len(tool_names) - n + 1):
                gram = ">".join(tool_names[w : w + n])
                key = f"seq{n}:{gram}"
                vec[key] = vec.get(key, 0.0) + 1.0

        # 参数键哈希（按 工具:参数名 分桶）
        for tc in trace.tool_calls or []:
            for arg_key in tc.arguments or {}:
                key = f"arg:{tc.name}:{arg_key}"
                vec[key] = vec.get(key, 0.0) + 1.0

        # 查询词（可选）
        if self.include_query and trace.query:
            for tok in _tokenize(trace.query):
                key = f"q:{tok}"
                vec[key] = vec.get(key, 0.0) + 1.0

        return vec

    def vectorize_many(self, traces: list[ExecutionTrace]) -> list[dict[str, float]]:
        """批量向量化。"""
        return [self.vectorize(t) for t in traces]


# ── EmergentClusterer ───────────────────────────────────────────────────────


@dataclass
class BehaviorCluster:
    """一个涌现行为簇。

    属性：
        cluster_id: 簇标号（与 DBSCAN 标号一致）。
        member_trace_ids: 簇内成员的 trace_id 列表。
        centroid: 簇中心特征向量（成员向量的均值）。
        frequency: 簇内成员数量（出现频次）。
        success_rate: 簇内成功比例（0.0 - 1.0）。
        representative_sequence: 最具代表性的工具调用序列。
    """

    cluster_id: int
    member_trace_ids: list[str]
    centroid: dict[str, float]
    frequency: int
    success_rate: float
    representative_sequence: list[str] = field(default_factory=list)


def _average_vector(vectors: list[dict[str, float]]) -> dict[str, float]:
    """对多个稀疏向量求均值（按维度累加再除数量）。"""
    acc: dict[str, float] = {}
    for vec in vectors:
        for key, val in vec.items():
            acc[key] = acc.get(key, 0.0) + val
    n = len(vectors) or 1
    return {k: v / n for k, v in acc.items()}


def _sequence_key(trace: ExecutionTrace) -> tuple[str, ...]:
    """提取工具调用序列作为可哈希键。"""
    return tuple(tc.name for tc in (trace.tool_calls or []))


def _most_common_sequence(traces: list[ExecutionTrace], idxs: list[int]) -> list[str]:
    """在成员中挑选出现次数最多的工具序列作为代表序列。"""
    seqs = [_sequence_key(traces[i]) for i in idxs]
    if not seqs:
        return []
    common = Counter(seqs).most_common(1)
    return list(common[0][0])


class EmergentClusterer:
    """对学习追踪记录做 DBSCAN 聚类，发现重复行为模式。

    Args:
        eps: 传递给 DBSCAN 的邻域半径。
        min_samples: 传递给 DBSCAN 的最小样本数。
        metric: 可注入的距离函数。
        vectorizer: 可注入的向量化器（默认 ``TraceVectorizer``）。
    """

    def __init__(
        self,
        eps: float = 0.5,
        min_samples: int = 2,
        metric: Callable[[Any, Any], float] | None = None,
        vectorizer: TraceVectorizer | None = None,
    ) -> None:
        self.dbscan = DBSCAN(eps=eps, min_samples=min_samples, metric=metric)
        self.vectorizer = vectorizer or TraceVectorizer()

    def fit(self, traces: list[ExecutionTrace]) -> list[BehaviorCluster]:
        """对追踪记录聚类，返回非噪声簇列表（按频次降序）。

        Args:
            traces: 一组 ``ExecutionTrace``。

        Returns:
            ``BehaviorCluster`` 列表（噪声点不计入）。
        """
        vectors = self.vectorizer.vectorize_many(traces)
        result = self.dbscan.fit(vectors)

        groups: dict[int, list[int]] = {}
        for idx, lab in enumerate(result.labels):
            groups.setdefault(lab, []).append(idx)

        clusters: list[BehaviorCluster] = []
        for lab, idxs in groups.items():
            if lab == -1:
                continue  # 噪声点单独处理（此处不产出簇）
            member_ids = [traces[i].trace_id for i in idxs]
            centroid = _average_vector([vectors[i] for i in idxs])
            successes = sum(1 for i in idxs if bool(traces[i].success))
            rep = _most_common_sequence(traces, idxs)
            clusters.append(
                BehaviorCluster(
                    cluster_id=lab,
                    member_trace_ids=member_ids,
                    centroid=centroid,
                    frequency=len(idxs),
                    success_rate=(successes / len(idxs)) if idxs else 0.0,
                    representative_sequence=rep,
                )
            )

        clusters.sort(key=lambda c: (-c.frequency, c.cluster_id))
        return clusters


# ── SkillCandidateExtractor ─────────────────────────────────────────────────


@dataclass
class SkillCandidate:
    """从高频高成功率簇提炼出的技能结晶候选。

    属性：
        name_suggestion: 建议技能名（基于代表序列自动生成）。
        trigger_features: 触发特征（簇中心权重最高的若干特征）。
        step_sequence_summary: 典型步骤序列（代表工具调用序列）。
        success_rate: 来源簇成功率。
        frequency: 来源簇频次。
        description: 候选描述文本。
    """

    name_suggestion: str
    trigger_features: dict[str, float]
    step_sequence_summary: list[str]
    success_rate: float
    frequency: int
    description: str = ""

    def _top_tools(self) -> list[str]:
        """从触发特征中提取工具名（去重，保持顺序）。"""
        tools: list[str] = []
        for key in self.trigger_features:
            if key.startswith("tool:"):
                t = key[len("tool:") :]
                if t and t not in tools:
                    tools.append(t)
        return tools

    def _build_instructions(self) -> str:
        """根据步骤序列生成可读的候选指令文本。"""
        if self.step_sequence_summary:
            steps = "\n".join(
                f"{i + 1}. 调用工具 {t}" for i, t in enumerate(self.step_sequence_summary)
            )
        else:
            steps = "（无明确工具序列）"
        return (
            f"本技能由涌现聚类自动提炼：发现 {self.frequency} 次重复行为，"
            f"历史成功率 {self.success_rate:.0%}。\n\n"
            f"典型步骤序列：\n{steps}"
        )

    def to_crystallizer_input(self) -> dict[str, Any]:
        """转换为 ``Crystallizer.crystallize`` 接受的 reflection 字典。

        字段对齐 ``crystallizer.Crystallizer.crystallize``：
        ``skill_name`` / ``description`` / ``instructions`` /
        ``category`` / ``related_tools``。

        Returns:
            可直接传给 ``Crystallizer.crystallize(reflection, registry)`` 的字典。
        """
        return {
            "skill_name": self.name_suggestion,
            "description": self.description,
            "instructions": self._build_instructions(),
            "category": "emergent",
            "related_tools": self._top_tools(),
        }


class SkillCandidateExtractor:
    """从行为簇提炼"技能结晶候选"。

    仅当簇同时满足最低频次与最低成功率阈值时才提炼，
    以避免把偶发或高失败的模式误当成可复用技能。

    Args:
        min_frequency: 提炼所需的最低簇频次。
        min_success_rate: 提炼所需的最低成功率（0.0 - 1.0）。
        top_features: 触发特征保留的 Top-K 维度。
    """

    def __init__(
        self,
        min_frequency: int = 2,
        min_success_rate: float = 0.6,
        top_features: int = 5,
    ) -> None:
        self.min_frequency = min_frequency
        self.min_success_rate = min_success_rate
        self.top_features = top_features

    def extract(self, clusters: list[BehaviorCluster]) -> list[SkillCandidate]:
        """从簇列表提炼候选。

        Args:
            clusters: ``EmergentClusterer.fit`` 返回的簇列表。

        Returns:
            通过阈值的 ``SkillCandidate`` 列表。
        """
        candidates: list[SkillCandidate] = []
        for c in clusters:
            if c.frequency < self.min_frequency:
                continue
            if c.success_rate < self.min_success_rate:
                continue
            name = self._suggest_name(c)
            trigger = dict(
                sorted(c.centroid.items(), key=lambda kv: kv[1], reverse=True)[: self.top_features]
            )
            desc = f"涌现聚类发现的高频行为模式（频次 {c.frequency}，成功率 {c.success_rate:.0%}）"
            candidates.append(
                SkillCandidate(
                    name_suggestion=name,
                    trigger_features=trigger,
                    step_sequence_summary=list(c.representative_sequence),
                    success_rate=c.success_rate,
                    frequency=c.frequency,
                    description=desc,
                )
            )
        return candidates

    def extract_from_traces(
        self,
        traces: list[ExecutionTrace],
        eps: float = 0.5,
        min_samples: int = 2,
    ) -> list[SkillCandidate]:
        """端到端便捷方法：追踪记录 -> 候选列表。"""
        clusters = EmergentClusterer(eps=eps, min_samples=min_samples).fit(traces)
        return self.extract(clusters)

    @staticmethod
    def _suggest_name(cluster: BehaviorCluster) -> str:
        """基于代表序列首工具 + 簇标号生成建议名。"""
        seq = cluster.representative_sequence
        head = seq[0] if seq else "pattern"
        return f"emergent-{head}-{cluster.cluster_id}"
