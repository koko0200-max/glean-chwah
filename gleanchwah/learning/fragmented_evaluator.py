"""FragmentedEvaluator — D5 碎片化评估。

借鉴 D3D-VLP §3.5 的 fragmentary evaluation：
将评估拆分为多个独立碎片化指标，聚合后得到综合评分。
每个指标可独立计算、缓存、复用。
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class FragmentMetric:
    """一个碎片化评估指标。"""

    name: str
    weight: float = 1.0
    score: float = 0.0
    detail: dict[str, Any] = field(default_factory=dict)
    cached: bool = False


class FragmentedEvaluator:
    """碎片化评估器：多指标独立评估 + 加权聚合。

    Usage::

        evaluator = FragmentedEvaluator()
        evaluator.register("accuracy", weight=0.5, fn=lambda r: r["correct"] / r["total"])
        evaluator.register("latency", weight=0.3, fn=lambda r: max(0, 1 - r["ms"] / 1000))
        result = evaluator.evaluate({"correct": 8, "total": 10, "ms": 200})
        print(result.score)  # 加权综合评分
    """

    def __init__(self, cache_enabled: bool = True) -> None:
        self._metrics: dict[str, tuple[float, Callable[[dict[str, Any]], float]]] = {}
        self._cache: dict[str, float] = {}
        self._cache_enabled = cache_enabled

    def register(
        self,
        name: str,
        weight: float = 1.0,
        fn: Callable[[dict[str, Any]], float] | None = None,
    ) -> None:
        """注册一个评估指标。"""
        if fn is None:
            fn = lambda _r: 0.0  # noqa: E731
        self._metrics[name] = (weight, fn)

    def unregister(self, name: str) -> None:
        """注销一个评估指标。"""
        self._metrics.pop(name, None)
        self._cache.pop(name, None)

    def evaluate(
        self,
        result: dict[str, Any],
        cache_key: str | None = None,
    ) -> FragmentMetric:
        """评估所有指标并聚合。"""
        total_weight = 0.0
        weighted_sum = 0.0
        details: list[FragmentMetric] = []

        for name, (weight, fn) in self._metrics.items():
            cache_lookup = f"{cache_key}:{name}" if cache_key else None
            if self._cache_enabled and cache_lookup and cache_lookup in self._cache:
                score = self._cache[cache_lookup]
                cached = True
            else:
                try:
                    score = float(fn(result))
                    score = max(0.0, min(1.0, score))
                except Exception as e:
                    logger.warning("Metric %s failed: %s", name, e)
                    score = 0.0
                if self._cache_enabled and cache_lookup:
                    self._cache[cache_lookup] = score
                cached = False

            metric = FragmentMetric(
                name=name,
                weight=weight,
                score=score,
                cached=cached,
            )
            details.append(metric)
            weighted_sum += weight * score
            total_weight += weight

        aggregate = weighted_sum / total_weight if total_weight > 0 else 0.0
        return FragmentMetric(
            name="_aggregate",
            score=aggregate,
            detail={"metrics": [m.__dict__ for m in details]},
        )

    def evaluate_single(
        self,
        name: str,
        result: dict[str, Any],
    ) -> FragmentMetric:
        """评估单个指标。"""
        if name not in self._metrics:
            return FragmentMetric(name=name, score=0.0)
        weight, fn = self._metrics[name]
        try:
            score = max(0.0, min(1.0, float(fn(result))))
        except Exception as e:
            logger.warning("Metric %s failed: %s", name, e)
            score = 0.0
        return FragmentMetric(name=name, weight=weight, score=score)

    @property
    def metric_names(self) -> list[str]:
        return list(self._metrics.keys())

    def clear_cache(self) -> None:
        self._cache.clear()


__all__ = ["FragmentMetric", "FragmentedEvaluator"]
