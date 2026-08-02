"""真实指标测量器：实际运行技能，测出 success_rate / latency / feedback。

与 SelfTuner 配合，把「自我调教」从用固定默认指标升级为用真实运行数据驱动，
让适应度评估能区分变异效果，从而产生有意义的进化方向。

原理：
- 从技能的 file_path 动态导入 ``execute`` 协程。
- 用一组探测用例（probe cases）实际调用，统计成功率与平均耗时。
- feedback 用「输出质量启发分」近似（无 error 关键字 + 输出非空 + 长度合理）。
- 技能无法导入/执行时优雅降级，返回 None 让调用方回退默认指标。
"""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class RealMetrics:
    """一次真实运行的测量结果。"""

    success_rate: float  # 0~1，成功用例占比
    latency_ms: float  # 平均单次耗时（毫秒）
    feedback: float  # 0~1，输出质量启发分
    cases_run: int  # 实际执行的用例数
    real: bool = True  # 是否真实测量（False 表示降级）


# 各技能的探测用例（arg 构造 + 期望非 error）。按技能类别给默认用例。
_DEFAULT_PROBES: dict[str, list[dict[str, Any]]] = {
    "calculator": [
        {"expr": "1 + 2 * 3"},
        {"expr": "sqrt(144) + 2 * pi"},
        {"expr": "(10 - 4) / 3"},
        {"expr": "max(3, 7, 5)"},
        {"expr": "2 ** 8"},
    ],
}


def _probes_for(skill_name: str, category: str = "") -> list[dict[str, Any]]:
    """返回某技能的探测用例；无定制则用通用占位（可能失败，用于测鲁棒性）。"""
    if skill_name in _DEFAULT_PROBES:
        return _DEFAULT_PROBES[skill_name]
    # 通用探测：多数技能接受 query/input/text 之一
    return [
        {"query": "hello"},
        {"input": "test"},
    ]


def _import_execute(file_path: str) -> Any | None:
    """从技能文件导入 execute 协程。"""
    if not file_path:
        return None
    p = Path(file_path)
    if not p.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location(p.stem, str(p))
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        fn = getattr(mod, "execute", None)
        return fn if callable(fn) else None
    except Exception as _exc:
        return None


def _judge_output(out: Any) -> tuple[bool, float]:
    """判断单次输出：返回 (是否成功, 质量分 0~1)。"""
    text = "" if out is None else str(out)
    low = text.lower()
    failed = ("error" in low) or ("traceback" in low) or text.strip() == ""
    if failed:
        return False, 0.1
    # 质量启发：非 error + 有内容 + 长度适中得分高
    length_score = min(1.0, len(text) / 30.0)
    return True, round(0.5 + 0.5 * length_score, 3)


async def _run_async(execute: Any, probes: list[dict[str, Any]]) -> RealMetrics:
    successes = 0
    quality_sum = 0.0
    latencies: list[float] = []
    ran = 0
    for args in probes:
        ran += 1
        t0 = time.perf_counter()
        try:
            out = await execute(args, {})
            ok, q = _judge_output(out)
        except Exception as _exc:
            logger.debug("Probe execution failed", exc_info=True)
            ok, q = False, 0.0
        latencies.append((time.perf_counter() - t0) * 1000.0)
        if ok:
            successes += 1
        quality_sum += q

    n = max(1, ran)
    return RealMetrics(
        success_rate=round(successes / n, 3),
        latency_ms=round(sum(latencies) / n, 2),
        feedback=round(quality_sum / n, 3),
        cases_run=ran,
        real=True,
    )


def measure_skill(skill: Any, probes: list[dict[str, Any]] | None = None) -> RealMetrics | None:
    """实际运行技能，返回真实指标；无法执行时返回 None。

    Args:
        skill: 含 file_path/name/category 的技能对象。
        probes: 可选自定义探测用例；缺省按技能自动选择。
    """
    execute = _import_execute(getattr(skill, "file_path", ""))
    if execute is None:
        return None
    cases = (
        probes
        if probes is not None
        else _probes_for(
            getattr(skill, "name", ""),
            getattr(skill, "category", ""),
        )
    )
    try:
        return asyncio.run(_run_async(execute, cases))
    except Exception as _exc:
        return None
