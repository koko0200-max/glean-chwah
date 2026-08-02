"""Fitness Evaluator — 多维度适应度评分器。

对变异体（Variant）做多维度适应度评估：
    - success_rate: 执行成功率（0~1，由外部执行统计注入）；
    - latency:      耗时得分（越快越高，按参考耗时归一化）；
    - quality:      输出质量得分（默认启发式：指令完整度/长度合理性）；
    - feedback:     用户反馈得分（0~1，可选注入）。

输出 FitnessScore：各维度得分 + 加权总分。

预留 LLM 评分后端接口：可注入 openai 兼容 base_url 的评分函数
（callable），或使用内置 ``LLMScorer``（基于标准库 urllib，
不强制依赖 httpx）；不注入时自动退回启发式评分。

用法::

    evaluator = FitnessEvaluator()
    score = evaluator.evaluate(variant, success_rate=0.9, latency_ms=800)
"""

from __future__ import annotations

import json
import logging
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field

from gleanchwah.learning.gep.mutation_engine import Variant

logger = logging.getLogger(__name__)

# 默认各维度权重（总和为 1）
DEFAULT_WEIGHTS: dict[str, float] = {
    "success_rate": 0.40,
    "latency": 0.20,
    "quality": 0.25,
    "feedback": 0.15,
}

# 参考耗时（毫秒）：耗时不超过该值时 latency 维度得满分
_REFERENCE_LATENCY_MS = 5000.0


@dataclass
class FitnessScore:
    """适应度评分：各维度得分与加权总分。

    属性：
        dimensions: 各维度得分（0~1）。
        weights: 各维度权重。
        total: 加权总分（0~1）。
        scorer: 实际使用的质量评分后端（heuristic / llm / injected）。
        detail: 评分说明。
    """

    dimensions: dict[str, float] = field(default_factory=dict)
    weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    total: float = 0.0
    scorer: str = "heuristic"
    detail: str = ""


class LLMScorer:
    """LLM 评分后端（可选）：通过 OpenAI 兼容接口对胶囊质量打分。

    仅使用标准库 urllib，不强制依赖 httpx。任何网络/解析异常
    都会向上抛出，由 FitnessEvaluator 捕获并回退启发式评分。
    """

    def __init__(
        self, base_url: str, api_key: str = "", model: str = "auto", timeout: float = 90.0
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    def score(self, text: str) -> float:
        """调用 chat/completions 接口为文本质量打分（0~1）。"""
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": "你是技能质量评审员，只输出 0 到 1 之间的小数。"},
                {"role": "user", "content": f"为以下技能指令的质量打分（0~1）：\n{text[:2000]}"},
            ],
            "temperature": 0,
        }
        req = urllib.request.Request(
            f"{self._base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        # nosec B310 — configured LLM API endpoint (self._api_key / self._base_url), not user file:// input
        with urllib.request.urlopen(req, timeout=self._timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"].strip()
        value = float(content)
        return max(0.0, min(1.0, value))


class FitnessEvaluator:
    """适应度评分器：多维度加权评估变异体。

    参数：
        weights: 各维度权重（默认 DEFAULT_WEIGHTS，自动归一化）。
        quality_scorer: 可选的质量评分后端（LLMScorer 或
                        任何 ``callable(text) -> float``）。
    """

    def __init__(
        self,
        weights: dict[str, float] | None = None,
        quality_scorer: Callable[[str], float] | LLMScorer | None = None,
    ) -> None:
        raw = dict(weights or DEFAULT_WEIGHTS)
        total_w = sum(raw.values()) or 1.0
        self._weights = {k: v / total_w for k, v in raw.items()}
        if hasattr(quality_scorer, "score"):
            self._quality_scorer: Callable[[str], float] | None = quality_scorer.score  # type: ignore[union-attr]
            self._scorer_name = "llm"
        elif callable(quality_scorer):
            self._quality_scorer = quality_scorer
            self._scorer_name = "injected"
        else:
            self._quality_scorer = None
            self._scorer_name = "heuristic"

    def evaluate(
        self,
        variant: Variant,
        success_rate: float = 0.0,
        latency_ms: float | None = None,
        feedback: float | None = None,
    ) -> FitnessScore:
        """评估变异体适应度。

        参数：
            variant: 待评估的变异体。
            success_rate: 执行成功率（0~1，外部执行统计）。
            latency_ms: 平均执行耗时（毫秒；None 时按参考值的一半计）。
            feedback: 用户反馈分（0~1；None 时按 0.5 中性分计）。

        返回：
            FitnessScore（各维度 + 加权总分）。
        """
        capsule = variant.capsule

        latency_score = self._latency_score(latency_ms)
        quality_score, scorer_used, quality_detail = self._quality_score(variant)
        feedback_score = 0.5 if feedback is None else self._clamp(feedback)

        dimensions = {
            "success_rate": self._clamp(success_rate),
            "latency": latency_score,
            "quality": quality_score,
            "feedback": feedback_score,
        }
        total = sum(dimensions[k] * self._weights.get(k, 0.0) for k in dimensions)

        score = FitnessScore(
            dimensions=dimensions,
            weights=dict(self._weights),
            total=round(total, 6),
            scorer=scorer_used,
            detail=(
                f"variant={variant.variant_id[:32]} skill={capsule.skill_name} "
                f"gen={capsule.generation} {quality_detail}"
            ),
        )
        logger.debug(
            "Fitness %s: total=%.3f dims=%s", variant.variant_id[:32], score.total, dimensions
        )
        return score

    # ── 内部 ─────────────────────────────────────────────────────────────

    @staticmethod
    def _clamp(value: float) -> float:
        return max(0.0, min(1.0, float(value)))

    @staticmethod
    def _latency_score(latency_ms: float | None) -> float:
        """耗时越短得分越高；超过参考耗时 2 倍记 0 分。"""
        ms = _REFERENCE_LATENCY_MS / 2 if latency_ms is None else max(0.0, latency_ms)
        return max(0.0, min(1.0, 1.0 - ms / (2 * _REFERENCE_LATENCY_MS)))

    def _quality_score(self, variant: Variant) -> tuple[float, str, str]:
        """质量评分：优先用注入的评分后端，失败/未注入时用启发式。"""
        text = f"{variant.capsule.description}\n{variant.capsule.instructions}"
        if self._quality_scorer is not None:
            try:
                return self._clamp(self._quality_scorer(text)), self._scorer_name, "llm-scored"
            except Exception as exc:
                logger.warning("LLM quality scorer failed, fallback to heuristic: %s", exc)
        return self._heuristic_quality(variant), "heuristic", "heuristic-fallback"

    @staticmethod
    def _heuristic_quality(variant: Variant) -> float:
        """启发式质量分：指令完整度 + 长度合理性 + 基因多样性。"""
        capsule = variant.capsule
        score = 0.0
        if capsule.description.strip():
            score += 0.2
        instr_len = len(capsule.instructions)
        if instr_len >= 50:
            score += 0.4
        elif instr_len > 0:
            score += 0.4 * (instr_len / 50)
        if 0 < instr_len <= 4000:
            score += 0.2
        kinds = {g.kind for g in capsule.genes}
        score += 0.2 * min(1.0, len(kinds) / 3)
        return min(1.0, score)
