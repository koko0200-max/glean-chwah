"""LedgerFeedbackBridge — 把运行账本(run_ledger)的真实执行结果接成 GEP 学习信号。

为什么需要它
------------
GEP 的 ``execution_fitness`` 已经能用「真实执行轨迹(ExecutionTrace)」给技能变体打分，
``run_ledger`` 也已忠实记录了每次运行的相位(COMPLETED/FAILED/CANCELLED)与时间戳。
但两者之间一直缺一根接线：没人把账本里的运行「翻译」成 ``ExecutionTrace`` 喂给评估器。
结果是系统一直在**记录**执行，却从不从执行中**学习**。本模块补上这根接线，让
「执行 → 账本 → 适应度 → 进化」闭合成环——这正是四篇 Agentic-UX 文章反复强调的
「持续学习系统」在 GleanChwah 的落地缺口。

设计取舍
--------
* **零侵入、只读**：只消费账本，不改写；bridge 失效不影响任何业务运行。
* **按技能归集**：以运行事件 payload 里的 ``skill`` 键(默认)把运行归到技能名下——
  这正是 ``Orchestrator`` 打点时写入的键（``TOOL_CALLING``/``COMPLETED`` 事件带 ``skill=能力名``）。
* **CANCELLED 不算失败**：用户主动叫停的运行默认排除在轨迹外——它既非成功、也非技能之过，
  计入会系统性拉低 ``success_rate``/``robustness``、污染进化方向（与 execution_fitness
  的反 reward-hacking 立场一致）。需要时可 ``include_cancelled=True`` 显式纳入。

用法::

    bridge = LedgerFeedbackBridge(ledger)
    fitness = bridge.evaluate_skill("sql_gen")          # 直接得到适应度
    stats   = bridge.summary()                          # 或先看各技能执行统计
"""

from __future__ import annotations

from typing import Any

from ..sandbox.run_ledger import RunLedger, RunPhase
from .gep.execution_fitness import (
    ExecutionFitness,
    ExecutionFitnessEvaluator,
    ExecutionTrace,
    RegressionResult,
)


class LedgerFeedbackBridge:
    """运行账本 → GEP 适应度的只读桥。

    把 ``RunLedger`` 里一条条运行转换成 ``ExecutionTrace``，再交给
    ``ExecutionFitnessEvaluator`` 打分，从而让 GEP 的进化以「真实执行结果」为方向，
    而不是文本启发式（后者会导致 reward hacking）。
    """

    def __init__(self, ledger: RunLedger, skill_key: str = "skill") -> None:
        self.ledger = ledger
        self.skill_key = skill_key

    # -- 内部：相位/技能解析 -------------------------------------------------

    @staticmethod
    def _final_event(events: list) -> Any | None:
        """取「最终事件」：优先最后一个终态事件，否则退回最后一条。"""
        terminal = [e for e in events if e.phase.is_terminal]
        if terminal:
            return terminal[-1]
        return events[-1] if events else None

    def _skill_of(self, events: list) -> str:
        """从事件 payload 里解析技能名（skill_key，回退 skill_id）。"""
        for e in events:
            sid = e.payload.get(self.skill_key) or e.payload.get("skill_id")
            if sid:
                return str(sid)
        return ""

    # -- 单次运行 -> 轨迹 ---------------------------------------------------

    def run_to_trace(self, run_id: str) -> ExecutionTrace | None:
        """把单个运行的账本记录折叠为一条执行轨迹。非终态运行返回 ``None``。"""
        events = list(self.ledger.events(run_id))
        if not events:
            return None
        final = self._final_event(events)
        if final is None or not final.phase.is_terminal:
            return None
        phase = final.phase
        latency_ms = max(0.0, (final.ts - events[0].ts) * 1000.0)
        error_type = ""
        if phase == RunPhase.FAILED:
            raw = str(final.payload.get("error", "")).strip()
            # 取异常类名：形如 "KeyError: ..." 取冒号前，否则整串（截断）
            error_type = (raw.split(":", 1)[0].strip() or "Error")[:64]
        # 注：CANCELLED / BLOCKED 在此返回 success=False 的轨迹；是否纳入学习闭环
        # 由 traces(include_cancelled=...) 控制，summary() 始终将其排除出成功率分母。
        return ExecutionTrace(
            skill_id=self._skill_of(events) or run_id,
            success=(phase == RunPhase.COMPLETED),
            latency_ms=latency_ms,
            error_type=error_type,
        )

    # -- 批量：账本 -> 轨迹集合 ---------------------------------------------

    def traces(
        self,
        skill_id: str | None = None,
        include_cancelled: bool = False,
    ) -> list[ExecutionTrace]:
        """收集全部（或指定技能的）已终态运行的轨迹。

        默认排除 CANCELLED（主动取消非技能质量信号）。仅收敛到终态的运行才计入。
        """
        out: list[ExecutionTrace] = []
        for rid in self.ledger.all_run_ids():
            last = self.ledger.last_phase(rid)
            if last is None or not last.is_terminal:
                continue
            # 主动取消与治理拦截皆非技能质量信号，默认排除出轨迹集合
            if not include_cancelled and last in (RunPhase.CANCELLED, RunPhase.BLOCKED):
                continue
            t = self.run_to_trace(rid)
            if t is None:
                continue
            if skill_id is not None and t.skill_id != skill_id:
                continue
            out.append(t)
        return out

    # -- 便捷：直接评分 -----------------------------------------------------

    def evaluate_skill(
        self,
        skill_id: str,
        evaluator: ExecutionFitnessEvaluator | None = None,
        variant: Any | None = None,
        regression: RegressionResult | None = None,
        include_cancelled: bool = False,
    ) -> ExecutionFitness:
        """从账本拉取该技能的执行轨迹并给出适应度评分（一步到位的闭环入口）。"""
        ev = evaluator or ExecutionFitnessEvaluator()
        traces = self.traces(skill_id, include_cancelled=include_cancelled)
        return ev.evaluate_with_traces(variant, traces, regression)

    # -- 巡检：按技能汇总 ---------------------------------------------------

    def summary(self) -> dict[str, dict[str, Any]]:
        """按技能汇总执行统计（供看板/巡检）。

        成功率分母排除主动取消（CANCELLED）——被人叫停不该拉低技能的成功率。
        """
        agg: dict[str, dict[str, Any]] = {}
        for rid in self.ledger.all_run_ids():
            last = self.ledger.last_phase(rid)
            if last is None or not last.is_terminal:
                continue
            events = list(self.ledger.events(rid))
            skill = self._skill_of(events) or rid
            s = agg.setdefault(
                skill,
                {
                    "runs": 0,
                    "success": 0,
                    "failed": 0,
                    "cancelled": 0,
                    "blocked": 0,
                    "latency_ms": 0.0,
                },
            )
            s["runs"] += 1
            if last == RunPhase.COMPLETED:
                s["success"] += 1
            elif last == RunPhase.CANCELLED:
                s["cancelled"] += 1
            elif last == RunPhase.BLOCKED:
                s["blocked"] += 1  # 治理拦截：非质量信号，排除成功率分母
            else:
                s["failed"] += 1
            final = self._final_event(events)
            if final is not None:
                s["latency_ms"] += max(0.0, (final.ts - events[0].ts) * 1000.0)
        for s in agg.values():
            # 成功率分母排除主动取消与治理拦截（二者皆非技能质量信号）
            effective = s["runs"] - s["cancelled"] - s["blocked"]
            s["success_rate"] = round(s["success"] / effective, 4) if effective else 0.0
            s["avg_latency_ms"] = round(s["latency_ms"] / s["runs"], 1) if s["runs"] else 0.0
        return agg


__all__ = ["LedgerFeedbackBridge"]
