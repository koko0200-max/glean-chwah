"""analytics_diagnose — 多方法异常诊断 + 交叉验证 + 共识。

Runs the operator matrix (threshold_rule, sh_esd, changepoint) and the
validation layer (ensemble_vote, cross_check) on a numeric series, then wraps
the result in a validated Insight and (optionally) persists it to memory.
"""

from __future__ import annotations

import os
import sys

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

skill_meta = {
    "name": "analytics_diagnose",
    "description": "对数值序列做多方法异常检测、交叉验证与共识投票，输出带置信度的诊断洞察。",
    "category": "analytics",
    "version": "1.0.0",
}


def _load_values(args: dict) -> list[float]:
    if "values" in args:
        return [float(x) for x in args["values"]]
    if "csv" in args:
        import pandas as pd

        df = pd.read_csv(args["csv"])
        col = args.get("value_col", df.columns[-1])
        return df[col].astype(float).tolist()
    raise ValueError("需要 values 或 csv 参数")


async def execute(args: dict, context: dict | None = None) -> str:
    context = context or {}
    memory = context.get("memory")
    values = _load_values(args)
    period = int(args.get("period", 12))

    from gleanchwah.engine.anomaly import AnomalyDetector
    from gleanchwah.engine.narrator import assemble_from_diagnosis

    detector = AnomalyDetector()
    diag = detector.diagnose(values, period=period, methods=args.get("methods"))
    insight = assemble_from_diagnosis(diag, title=args.get("title", "异常诊断"))

    if memory is not None:
        try:
            from gleanchwah.engine.memory import promote_insight

            tid = getattr(getattr(memory, "current_thread", None), "id", None)
            promote_insight(memory, insight, key=f"diag:{insight.id}", thread_id=tid)
        except Exception:
            pass

    return insight.to_narrative()
