"""Evaluator — 自检重试（Evaluator-Optimizer 模式）。

为什么需要它
------------
第四篇（Agentic AI Engineering 教程）总结的六大工程模式里，GleanChwah 已落地五个
（Prompt Chaining、Routing、Orchestrator-Workers、Human-in-the-Loop、以及并发），
唯独缺 **Evaluator-Optimizer**：让 Agent **对自己的产出打分，不达标就带着反馈重做**。
没有它，编排器是「一次性开环」——选能力、执行、返回，好坏全凭运气；有了它才闭环：
执行 → 评估 → （不合格）带反馈重试 → 收敛到达标或用尽预算。

这与 ``feedback_guard`` 的熔断正交：熔断管「重试别失控」，evaluator 管「往哪个方向重试」。

设计取舍
--------
* **评估器可插拔** —— 默认给一个零依赖的 ``HeuristicEvaluator``（长度 / 关键词 / 错误
  标记等确定性规则），保证离线可跑；需要更强判断时挂 ``LLMEvaluator``（用 ``llm_fn``
  让模型打分），接口一致。
* **produce_fn 反馈自适应** —— 生产函数若声明了 ``feedback`` 形参，重试时自动把上一轮
  评语回灌；没有则原样重跑。同步 / 异步都支持。
* **永远返回最好的一次** —— 即使没达标，也返回历史里分数最高的产出 + 完整轨迹，绝不
  因为「没到阈值」就把已有成果丢掉。

用法::

    ev = HeuristicEvaluator(min_len=20, must_include=["结论"], must_exclude=["报错"])
    res = await optimize(
        "写一句话摘要",
        produce_fn=lambda task, feedback=None: model(task, hint=feedback),
        evaluator=ev, max_rounds=3, threshold=0.7,
    )
    print(res.best_output, res.best_score, res.converged)
"""

from __future__ import annotations

import asyncio
import inspect
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class EvalResult:
    """一次评估的结论。``score`` 归一化到 0..1；``passed`` 由阈值判定。"""

    score: float
    passed: bool
    feedback: str = ""
    details: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class Evaluator(Protocol):
    """评估器协议：给定任务与产出，返回 ``EvalResult``。"""

    def evaluate(self, task: str, output: Any) -> EvalResult: ...


class HeuristicEvaluator:
    """零依赖的确定性评估器。

    以一组可解释的规则给产出打分（每条规则等权重，最终归一化）：
      * 非空 / 达到最小长度
      * 必含关键词 ``must_include`` 全部出现
      * 必不含 ``must_exclude`` / 错误标记（报错、traceback、exception…）全部缺席
    分数 = 通过的检查数 / 总检查数；>= ``threshold`` 记为 passed。
    """

    _ERROR_MARKERS = ("traceback", "exception", "报错", "error:", "fatal", "未定义", "undefined")

    def __init__(
        self,
        min_len: int = 1,
        must_include: list[str] | tuple[str, ...] = (),
        must_exclude: list[str] | tuple[str, ...] = (),
        threshold: float = 0.6,
        check_error_markers: bool = True,
    ) -> None:
        self.min_len = int(min_len)
        self.must_include = tuple(must_include)
        self.must_exclude = tuple(must_exclude)
        self.threshold = float(threshold)
        self.check_error_markers = check_error_markers

    def evaluate(self, task: str, output: Any) -> EvalResult:
        text = "" if output is None else str(output)
        low = text.lower()
        checks: list[tuple[str, bool]] = []

        checks.append(("non_empty", bool(text.strip())))
        checks.append(("min_len", len(text.strip()) >= self.min_len))
        for kw in self.must_include:
            checks.append((f"include:{kw}", kw.lower() in low))
        for kw in self.must_exclude:
            checks.append((f"exclude:{kw}", kw.lower() not in low))
        if self.check_error_markers:
            checks.append(("no_error_marker", not any(m in low for m in self._ERROR_MARKERS)))

        passed_n = sum(1 for _, ok in checks if ok)
        total = len(checks) or 1
        score = passed_n / total
        failed = [name for name, ok in checks if not ok]
        feedback = (
            "全部检查通过"
            if not failed
            else "未通过项：" + "、".join(failed) + "。请针对这些点改进。"
        )
        return EvalResult(
            score=round(score, 4),
            passed=score >= self.threshold,
            feedback=feedback,
            details={"checks": dict(checks), "failed": failed},
        )


class LLMEvaluator:
    """用 ``llm_fn`` 让模型给产出打分（0..1）并给出改进建议。

    约定 llm_fn 返回文本，本类从中抽取形如 ``score: 0.82`` 的分数；抽不到则按是否
    含负面词保守估计，绝不因解析失败而崩溃。
    """

    _SCORE_RE = re.compile(r"score\s*[:：=]\s*([01](?:\.\d+)?)", re.IGNORECASE)

    def __init__(
        self,
        llm_fn: Callable[[str], Any],
        threshold: float = 0.7,
        rubric: str = "准确、完整、可执行、无幻觉",
    ) -> None:
        self.llm_fn = llm_fn
        self.threshold = float(threshold)
        self.rubric = rubric

    def _build_prompt(self, task: str, output: Any) -> str:
        return (
            "你是严格的质检员。按评分标准给下面的产出打分（0 到 1 的小数），"
            "并用一句话说明如何改进。\n"
            f"评分标准：{self.rubric}\n"
            f"# 任务\n{task}\n\n# 产出\n{output}\n\n"
            "只需输出：`score: <0..1>` 换行后跟改进建议。"
        )

    def evaluate(self, task: str, output: Any) -> EvalResult:
        try:
            raw = self.llm_fn(self._build_prompt(task, output))
            if asyncio.iscoroutine(
                raw
            ):  # LLMEvaluator 用于同步 evaluate；异步 llm_fn 请用 aevaluate
                raw.close()
                raise RuntimeError("LLMEvaluator.evaluate 需同步 llm_fn；异步请用 aevaluate")
            text = str(raw)
        except Exception as exc:
            return EvalResult(0.0, False, f"评估调用失败：{exc}", {"error": str(exc)})
        return self._parse(text)

    async def aevaluate(self, task: str, output: Any) -> EvalResult:
        try:
            raw = self.llm_fn(self._build_prompt(task, output))
            if asyncio.iscoroutine(raw):
                raw = await raw
            text = str(raw)
        except Exception as exc:
            return EvalResult(0.0, False, f"评估调用失败：{exc}", {"error": str(exc)})
        return self._parse(text)

    def _parse(self, text: str) -> EvalResult:
        m = self._SCORE_RE.search(text)
        if m:
            score = max(0.0, min(1.0, float(m.group(1))))
        else:  # 解析不到分数：保守按负面词估计
            low = text.lower()
            neg = any(w in low for w in ("差", "错误", "不完整", "poor", "wrong", "incomplete"))
            score = 0.3 if neg else 0.6
        return EvalResult(
            score=round(score, 4),
            passed=score >= self.threshold,
            feedback=text.strip(),
            details={"raw": text},
        )


@dataclass
class OptimizeRound:
    index: int
    output: Any
    result: EvalResult


@dataclass
class OptimizeResult:
    """自检重试的最终结论。"""

    best_output: Any
    best_score: float
    converged: bool
    rounds: int
    history: list[OptimizeRound] = field(default_factory=list)

    @property
    def best_result(self) -> EvalResult | None:
        best = None
        for r in self.history:
            if best is None or r.result.score > best.result.score:
                best = r
        return best.result if best else None


async def _call_produce(
    produce_fn: Callable[..., Any], task: str, feedback: str | None, accepts_feedback: bool
) -> Any:
    out = produce_fn(task, feedback=feedback) if accepts_feedback else produce_fn(task)
    if asyncio.iscoroutine(out):
        out = await out
    return out


async def _call_evaluate(evaluator: Any, task: str, output: Any) -> EvalResult:
    # 优先异步评估（LLMEvaluator.aevaluate），否则同步
    if hasattr(evaluator, "aevaluate"):
        res = evaluator.aevaluate(task, output)
        if asyncio.iscoroutine(res):
            return await res
        return res
    res = evaluator.evaluate(task, output)
    if asyncio.iscoroutine(res):
        return await res
    return res


async def optimize(
    task: str,
    produce_fn: Callable[..., Any],
    evaluator: Evaluator | Any,
    *,
    max_rounds: int = 3,
    threshold: float | None = None,
    on_round: Callable[[OptimizeRound], Any] | None = None,
) -> OptimizeResult:
    """执行「生产 → 评估 →（不达标）带反馈重试」闭环。

    Args:
        task: 任务描述。
        produce_fn: 生产函数 ``(task) -> output`` 或 ``(task, feedback=None) -> output``；
            声明了 ``feedback`` 形参时，重试自动回灌上一轮评语。可同步 / 异步。
        evaluator: 评估器（``HeuristicEvaluator`` / ``LLMEvaluator`` / 任意实现 evaluate 的对象）。
        max_rounds: 最多尝试轮数（>=1）。
        threshold: 达标阈值；缺省则用评估器自身的 ``passed`` 判定。
        on_round: 每轮结束回调（拿到 ``OptimizeRound``），用于打点 / 事件流。

    Returns:
        ``OptimizeResult``：始终携带历史里分数最高的产出，即便未达标。
    """
    max_rounds = max(1, int(max_rounds))
    try:
        sig = inspect.signature(produce_fn)
        accepts_feedback = "feedback" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
    except (TypeError, ValueError):
        accepts_feedback = False

    history: list[OptimizeRound] = []
    feedback: str | None = None
    best_round: OptimizeRound | None = None
    converged = False

    for i in range(max_rounds):
        try:
            output = await _call_produce(produce_fn, task, feedback, accepts_feedback)
        except Exception as exc:  # 生产失败也当一轮低分，带错误反馈重试
            output = None
            res = EvalResult(0.0, False, f"生产失败：{exc}", {"error": str(exc)})
        else:
            res = await _call_evaluate(evaluator, task, output)

        rnd = OptimizeRound(index=i, output=output, result=res)
        history.append(rnd)
        if best_round is None or res.score > best_round.result.score:
            best_round = rnd
        if on_round is not None:
            try:
                out = on_round(rnd)
                if asyncio.iscoroutine(out):
                    await out
            except Exception as _exc:
                pass

        ok = res.score >= threshold if threshold is not None else res.passed
        if ok:
            converged = True
            break
        feedback = res.feedback  # 回灌给下一轮

    assert best_round is not None
    return OptimizeResult(
        best_output=best_round.output,
        best_score=best_round.result.score,
        converged=converged,
        rounds=len(history),
        history=history,
    )


__all__ = [
    "EvalResult",
    "Evaluator",
    "HeuristicEvaluator",
    "LLMEvaluator",
    "OptimizeRound",
    "OptimizeResult",
    "optimize",
]
