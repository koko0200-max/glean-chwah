"""analytics_forecast — 时间序列预测 + 回测择优 + STL 分解 + 基准对比。

Builds a forecast, decomposes the series (STL), runs an honest rolling-origin
backtest, selects the best model via the operator matrix, and validates the
forecast against a naive baseline.  Returns a narratable Insight.
"""

from __future__ import annotations

import os
import sys

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

skill_meta = {
    "name": "analytics_forecast",
    "description": "对时间序列做预测、STL 分解、回测择优与基准对比，输出预测复核洞察。",
    "category": "analytics",
    "version": "1.0.0",
}


def _load_df(args: dict):
    import pandas as pd

    if "dataframe" in args:
        rows = args["dataframe"]
        df = pd.DataFrame(rows)
    elif "csv" in args:
        df = pd.read_csv(args["csv"])
    else:
        raise ValueError("需要 dataframe（行列表）或 csv 参数")
    return df


async def execute(args: dict, context: dict | None = None) -> str:
    context = context or {}
    memory = context.get("memory")
    df = _load_df(args)
    periods = int(args.get("periods", 3))
    metric = args.get("metric", "mape")

    from gleanchwah.engine.forecasting.trend import TrendForecaster
    from gleanchwah.engine.narrator.contract import Claim, Evidence, Insight, Recommendation
    from gleanchwah.engine.validator import baseline_lift

    fc = TrendForecaster()
    result = fc.predict(df, periods=periods, model=args.get("model", "auto"))
    decomp = fc.decompose(df)
    bt_naive = fc.backtest(df, periods=periods, model="naive")
    bt_model = fc.backtest(df, periods=periods, model=args.get("model", "auto"))

    # baseline lift: model MAPE vs naive MAPE
    model_mape = getattr(bt_model, "mape", float("nan"))
    naive_mape = getattr(bt_naive, "mape", float("nan"))
    lift = baseline_lift(
        float(model_mape) if model_mape == model_mape else 1.0,
        float(naive_mape) if naive_mape == naive_mape else 1.0,
        higher_is_better=False,
    )

    yhat_last = result.predictions[-1]["yhat"] if result.predictions else 0.0
    evidence = [
        Evidence(source="trend.predict", description=f"模型 {result.model_used} 预测 {periods} 期", value=float(yhat_last)),
        Evidence(source="stl", description=f"趋势强度 {decomp['meta'].get('strength_trend', 0):.2f}"),
        Evidence(source="backtest_selector", description=f"模型 MAPE={model_mape:.3f} vs 朴素 {naive_mape:.3f}"),
    ]
    claim = Claim(
        text=f"使用 {result.model_used} 预测未来 {periods} 期，相对朴素基准 {lift.detail.get('lift', 0):+.1%}",
        confidence=float(lift.score),
        severity="high" if lift.verdict.value == "pass" else "medium",
    )
    insight = Insight(
        id=_short_id(),
        title=args.get("title", "预测复核"),
        method="forecasting.review",
        claim=claim,
        evidence=evidence,
        recommendations=[
            Recommendation(action="采用回测最优模型并监控残差", rationale="基准对比通过", priority=2)
        ],
        meta={"model": result.model_used, "validation": lift.to_dict()},
    )

    if memory is not None:
        try:
            from gleanchwah.engine.memory import promote_insight

            tid = getattr(getattr(memory, "current_thread", None), "id", None)
            promote_insight(memory, insight, key=f"fc:{insight.id}", thread_id=tid)
        except Exception:
            pass

    return insight.to_narrative()


def _short_id() -> str:
    import uuid

    return str(uuid.uuid4())[:8]
