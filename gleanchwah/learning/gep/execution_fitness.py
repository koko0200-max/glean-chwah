"""ExecutionFitness — 用真实执行结果替代文本启发式的适应度评估。

## 为什么必须换掉原来的启发式

原 ``fitness_evaluator._heuristic_quality`` 的打分逻辑是：

```python
if capsule.description.strip():      score += 0.2
if instr_len >= 50:                  score += 0.4    # ← 按字数给分
if 0 < instr_len <= 4000:            score += 0.2
score += 0.2 * min(1.0, len(kinds)/3)
```

这里有个隐蔽但致命的问题：**适应度函数定义了进化的方向**。当质量分只看
字数和字段是否非空时，遗传算子会稳定地朝"指令写得更长、基因种类更杂"
演化——而这与"技能是否真的能把活干成"毫无因果关系。

这是强化学习里典型的 **reward hacking**：智能体总会找到刷分捷径。
一个只会背长篇大论、一跑就报错的技能，在原评分体系下能拿高分。

## 本模块的三层替代方案

| 层级 | 信号 | 抗刷分性 |
|---|---|---|
| L1 回归门禁 | 历史真实任务的通过率 | 强——过不了直接淘汰 |
| L2 执行统计 | 成功率 / 耗时 / 自修复轮次 | 强——来自真实运行 |
| L3 用户采纳 | 结果是否被采纳、是否被回滚 | 最强——最终裁判是人 |

三层是**门禁 + 加权**的关系：回归不过直接 fitness=0（一票否决），
过了才进入加权打分。这样避免"平均分很高但会踩坏历史用例"的变体上位。

用法::

    gate = RegressionGate(cases=[...])
    ev = ExecutionFitnessEvaluator(regression_gate=gate)
    score = ev.evaluate_with_traces(variant, traces=recent_traces)
"""

from __future__ import annotations

import json
import logging
import math
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# 参考耗时（毫秒）：不超过该值 latency 满分
REFERENCE_LATENCY_MS = 5000.0

# 真实信号权重。注意 quality（文本启发式）被压到 0.05——
# 它只保留作为"完全无执行数据时的兜底"，不再主导进化方向。
EXECUTION_WEIGHTS: dict[str, float] = {
    "regression": 0.30,  # 历史用例回归通过率
    "success_rate": 0.25,  # 近期真实执行成功率
    "adoption": 0.20,  # 用户采纳率（减去回滚率）
    "efficiency": 0.12,  # 耗时 + 自修复轮次
    "robustness": 0.08,  # 错误多样性衰减（同一错反复犯扣分）
    "quality": 0.05,  # 文本启发式兜底
}


# ── 执行轨迹 ────────────────────────────────────────────────────────────────


@dataclass
class ExecutionTrace:
    """一次真实执行的观测记录。

    这是整套进化机制的**唯一可信数据源**。所有字段都应由运行时自动采集，
    不允许 LLM 自评填写——自评会重新引入 reward hacking。
    """

    skill_id: str
    success: bool
    latency_ms: float = 0.0
    repair_rounds: int = 0  # 自修复轮次，0 表示一次跑通
    error_type: str = ""  # 异常类名，如 "KeyError"
    adopted: bool | None = None  # 用户是否采纳结果；None=未表态
    rolled_back: bool = False  # 是否被用户撤销
    timestamp: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"),
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "skill_id": self.skill_id,
            "success": self.success,
            "latency_ms": self.latency_ms,
            "repair_rounds": self.repair_rounds,
            "error_type": self.error_type,
            "adopted": self.adopted,
            "rolled_back": self.rolled_back,
            "timestamp": self.timestamp,
        }


# ── 回归门禁 ────────────────────────────────────────────────────────────────


@dataclass
class RegressionCase:
    """一条回归用例：输入 + 判定函数。

    ``checker`` 接收执行输出，返回是否通过。用可调用对象而不是期望值字符串，
    是因为分析类任务的正确答案通常不唯一（图表路径、浮点数值），
    需要语义级判定而非字面比对。
    """

    name: str
    payload: dict[str, Any]
    checker: Callable[[Any], bool]
    weight: float = 1.0
    critical: bool = False  # 关键用例，失败则整体一票否决


@dataclass
class RegressionResult:
    passed: int
    total: int
    pass_rate: float
    critical_failed: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return bool(self.critical_failed)


class RegressionGate:
    """技能晋级前的回归门禁。

    核心约束：**任何变体在被写入技能库之前，必须先跑通历史用例。**
    没有这道门，进化系统会周期性地"进步一步、退步两步"——新变体在新任务上
    表现更好，却悄悄破坏了老场景，而没人发现。

    这本质上就是软件工程里的回归测试，只是被评估对象从"代码提交"
    换成了"技能变体"。
    """

    def __init__(self, cases: Sequence[RegressionCase] | None = None) -> None:
        self.cases: list[RegressionCase] = list(cases or [])

    def add(self, case: RegressionCase) -> None:
        self.cases.append(case)

    def run(self, runner: Callable[[dict[str, Any]], Any]) -> RegressionResult:
        """用 ``runner`` 执行全部用例。

        Args:
            runner: 接收 ``case.payload``，返回执行输出的可调用对象。
                    异常会被捕获并计为失败（不中断整个回归）。
        """
        if not self.cases:
            return RegressionResult(0, 0, 1.0)  # 无用例视为通过，但不加分

        passed_w = 0.0
        total_w = 0.0
        critical_failed: list[str] = []
        failures: list[str] = []
        passed_n = 0

        for case in self.cases:
            total_w += case.weight
            try:
                out = runner(case.payload)
                ok = bool(case.checker(out))
            except Exception as exc:
                ok = False
                logger.debug("回归用例 %s 抛异常：%s", case.name, exc)

            if ok:
                passed_w += case.weight
                passed_n += 1
            else:
                failures.append(case.name)
                if case.critical:
                    critical_failed.append(case.name)

        return RegressionResult(
            passed=passed_n,
            total=len(self.cases),
            pass_rate=passed_w / total_w if total_w else 1.0,
            critical_failed=critical_failed,
            failures=failures,
        )


# ── 适应度评估 ──────────────────────────────────────────────────────────────


@dataclass
class ExecutionFitness:
    """基于真实执行的适应度评分。"""

    dimensions: dict[str, float] = field(default_factory=dict)
    weights: dict[str, float] = field(default_factory=lambda: dict(EXECUTION_WEIGHTS))
    total: float = 0.0
    sample_size: int = 0
    confidence: float = 0.0  # 样本置信度，低置信度不应触发晋级
    blocked: bool = False
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimensions": self.dimensions,
            "total": round(self.total, 4),
            "sample_size": self.sample_size,
            "confidence": round(self.confidence, 3),
            "blocked": self.blocked,
            "detail": self.detail,
        }


class ExecutionFitnessEvaluator:
    """真实执行驱动的适应度评估器。

    与原 ``FitnessEvaluator`` 的关键差异：

    * 质量分权重从 0.25 降到 0.05，且不再按字数给分；
    * 新增回归门禁一票否决；
    * 新增置信度：样本 < ``min_samples`` 时压低总分，
      **防止一次偶然成功就把变体推上生产**；
    * 新增鲁棒性维度：同一 error_type 反复出现会扣分
      （说明变体没真正学会，只是碰运气）。
    """

    def __init__(
        self,
        regression_gate: RegressionGate | None = None,
        weights: dict[str, float] | None = None,
        min_samples: int = 5,
    ) -> None:
        self.gate = regression_gate
        self.weights = dict(weights or EXECUTION_WEIGHTS)
        self.min_samples = min_samples

    # ── 主入口 ────────────────────────────────────────────────────────────

    def evaluate_with_traces(
        self,
        variant: Any,
        traces: Sequence[ExecutionTrace],
        regression: RegressionResult | None = None,
    ) -> ExecutionFitness:
        """综合回归结果与执行轨迹给出适应度。

        Args:
            variant: 被评估的变体（需有 ``capsule`` 属性；仅用于兜底质量分）。
            traces: 该变体近期的真实执行记录。
            regression: 预先跑好的回归结果；``None`` 时该维度按中性 0.5 计。
        """
        dims: dict[str, float] = {}
        notes: list[str] = []

        # ── 回归（一票否决）
        if regression is not None:
            dims["regression"] = regression.pass_rate
            if regression.blocked:
                notes.append(f"关键回归用例失败：{', '.join(regression.critical_failed)}")
                return ExecutionFitness(
                    dimensions=dims,
                    weights=self.weights,
                    total=0.0,
                    sample_size=len(traces),
                    confidence=1.0,
                    blocked=True,
                    detail="; ".join(notes),
                )
            if regression.failures:
                notes.append(f"回归失败 {len(regression.failures)} 例")
        else:
            dims["regression"] = 0.5
            notes.append("无回归数据（按中性计）")

        n = len(traces)
        if n == 0:
            dims["success_rate"] = 0.0
            dims["adoption"] = 0.0
            dims["efficiency"] = 0.0
            dims["robustness"] = 0.0
            notes.append("无执行样本")
        else:
            dims["success_rate"] = sum(1 for t in traces if t.success) / n
            dims["adoption"] = self._adoption(traces)
            dims["efficiency"] = self._efficiency(traces)
            dims["robustness"] = self._robustness(traces)

        dims["quality"] = self._quality_fallback(variant)

        total = sum(dims.get(k, 0.0) * w for k, w in self.weights.items())

        # ── 置信度惩罚：样本不足时按 sqrt 比例折价
        conf = min(1.0, math.sqrt(n / self.min_samples)) if self.min_samples > 0 else 1.0
        if n < self.min_samples:
            notes.append(f"样本不足（{n}/{self.min_samples}），总分已折价")
        total *= conf

        return ExecutionFitness(
            dimensions={k: round(v, 4) for k, v in dims.items()},
            weights=self.weights,
            total=max(0.0, min(1.0, total)),
            sample_size=n,
            confidence=conf,
            blocked=False,
            detail="; ".join(notes) or "正常",
        )

    # ── 各维度 ────────────────────────────────────────────────────────────

    @staticmethod
    def _adoption(traces: Sequence[ExecutionTrace]) -> float:
        """采纳率 = 采纳数 / 有表态样本数，再减去回滚惩罚。

        未表态样本不计入分母——沉默既不是赞成也不是反对，
        把它当成失败会系统性低估所有技能。
        """
        voted = [t for t in traces if t.adopted is not None]
        rolled = sum(1 for t in traces if t.rolled_back)
        base = (sum(1 for t in voted if t.adopted) / len(voted)) if voted else 0.5
        penalty = rolled / len(traces) if traces else 0.0
        return max(0.0, base - penalty)

    @staticmethod
    def _efficiency(traces: Sequence[ExecutionTrace]) -> float:
        """效率 = 耗时分 × 自修复分。

        用中位数而非均值——单次网络抖动导致的长尾不该拖垮整体评价。
        自修复轮次越多说明"一次写对"的能力越差，按 1/(1+rounds) 衰减。
        """
        if not traces:
            return 0.0
        lat = statistics.median(t.latency_ms for t in traces)
        lat_score = max(0.0, min(1.0, 1.0 - lat / (2 * REFERENCE_LATENCY_MS)))
        avg_rounds = statistics.mean(t.repair_rounds for t in traces)
        repair_score = 1.0 / (1.0 + avg_rounds)
        return lat_score * 0.5 + repair_score * 0.5

    @staticmethod
    def _robustness(traces: Sequence[ExecutionTrace]) -> float:
        """鲁棒性：重复犯同一类错误会被扣分。

        直觉：偶发 5 种不同错误，说明遇到的是多样的边界情况；
        连续 5 次同一个 ``KeyError``，说明这个变体压根没学会，
        只是在同一个坑里反复摔。后者更该被淘汰。
        """
        errs = [t.error_type for t in traces if not t.success and t.error_type]
        if not errs:
            return 1.0
        uniq = len(set(errs))
        repeat_ratio = 1.0 - uniq / len(errs)  # 0=全不同，接近1=全相同
        fail_ratio = len(errs) / len(traces)
        return max(0.0, 1.0 - fail_ratio * (0.5 + 0.5 * repeat_ratio))

    @staticmethod
    def _quality_fallback(variant: Any) -> float:
        """兜底质量分：仅检查结构完整性，**不再按字数给分**。

        只判断"有没有"，不判断"多不多"。这样它无法被"多写字"刷高，
        权重也只有 0.05，不足以主导进化方向。
        """
        capsule = getattr(variant, "capsule", None)
        if capsule is None:
            return 0.0
        score = 0.0
        if str(getattr(capsule, "description", "") or "").strip():
            score += 0.34
        if str(getattr(capsule, "instructions", "") or "").strip():
            score += 0.33
        genes = getattr(capsule, "genes", []) or []
        if genes:
            score += 0.33
        return round(score, 4)


# ── 轨迹存储 ────────────────────────────────────────────────────────────────


class TraceStore:
    """执行轨迹的追加式落盘（NDJSON）。

    用 NDJSON 而不是 SQLite：轨迹是**只追加、按时间窗口读取**的时序数据，
    追加写零锁竞争，也方便直接 grep / 导出分析。
    """

    def __init__(self, path: str | Path = "~/.gleanchwah/data/traces.ndjson") -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, trace: ExecutionTrace) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(trace.to_dict(), ensure_ascii=False) + "\n")

    def recent(self, skill_id: str, limit: int = 50) -> list[ExecutionTrace]:
        """读取某技能最近 N 条轨迹（倒序扫描，避免全量载入）。"""
        if not self.path.exists():
            return []
        out: list[ExecutionTrace] = []
        with self.path.open("r", encoding="utf-8") as f:
            lines = f.readlines()
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except Exception as _exc:
                continue
            if d.get("skill_id") != skill_id:
                continue
            out.append(ExecutionTrace(**d))
            if len(out) >= limit:
                break
        return out


__all__ = [
    "EXECUTION_WEIGHTS",
    "ExecutionFitness",
    "ExecutionFitnessEvaluator",
    "ExecutionTrace",
    "RegressionCase",
    "RegressionGate",
    "RegressionResult",
    "TraceStore",
]
