"""analytics_orchestrator — 自动选剧本并串起 算子矩阵→验证→叙事→记忆。

Single entry point skill: given a business question and data, it selects the
right analytical playbook (navigator), dispatches to diagnostics or forecasting,
and returns a validated, narratable insight.  Integrates P2 + P3.
"""

from __future__ import annotations

import os
import sys

# Make the local gleanchwah package importable regardless of CWD.
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

skill_meta = {
    "name": "analytics_orchestrator",
    "description": (
        "根据业务问题自动选择分析剧本，串起算子矩阵→验证层→叙事→记忆，"
        "输出可复核的结构化洞察。适用于：异常诊断、根因定位、预测复核。"
    ),
    "category": "analytics",
    "version": "1.0.0",
}


def _load_values(args: dict) -> list[float] | None:
    if "values" in args:
        return [float(x) for x in args["values"]]
    if "csv" in args:
        import pandas as pd

        df = pd.read_csv(args["csv"])
        col = args.get("value_col", df.columns[-1])
        return df[col].astype(float).tolist()
    return None


async def execute(args: dict, context: dict | None = None) -> str:
    context = context or {}
    question = args.get("question", "")
    memory: object | None = context.get("memory")

    from gleanchwah.engine import navigator
    from gleanchwah.engine.anomaly import AnomalyDetector
    from gleanchwah.engine.narrator import assemble_from_diagnosis

    pb = navigator.select_playbook(question)
    if pb is None:
        return f"未找到匹配剧本（问题：{question!r}）。可用剧本：{navigator.list_playbooks()}"

    values = _load_values(args)
    if values is None:
        return "缺少分析数据：请提供 values（数值序列）或 csv 路径。"

    detector = AnomalyDetector()
    diag = detector.diagnose(values, period=int(args.get("period", 12)))
    insight = assemble_from_diagnosis(diag, title=f"[{pb.name}] {question}")

    if memory is not None:
        try:
            from gleanchwah.engine.memory import promote_insight

            thread = getattr(memory, "current_thread", None)
            tid = getattr(thread, "id", None)
            promote_insight(memory, insight, key=f"{pb.id}:{insight.id}", thread_id=tid)
        except Exception:
            pass

    return (
        f"已选用剧本：{pb.name}（{pb.id}）\n\n"
        + insight.to_narrative()
        + "\n\n--- 原始验证 ---\n"
        + str(diag["validation"])
    )
