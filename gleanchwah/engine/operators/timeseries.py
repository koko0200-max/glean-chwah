"""Time-series operators: change-point detection, decomposition, outlier ESD."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .base import OperatorKind, OperatorResult, register_operator


def _binary_segmentation(y: np.ndarray, max_cps: int, min_size: int) -> list[int]:
    """Recursive variance-reducing binary segmentation for mean shifts."""
    cps: list[int] = []
    segments = [(0, len(y))]
    while len(cps) < max_cps:
        best = None
        for s, e in segments:
            if e - s < 2 * min_size:
                continue
            # try every split inside the segment
            best_local = None
            for m in range(s + min_size, e - min_size + 1):
                left = y[s:m]
                right = y[m:e]
                v = left.var(ddof=0) * len(left) + right.var(ddof=0) * len(right)
                if best_local is None or v < best_local[0]:
                    best_local = (v, m)
            if best_local is None:
                continue
            # compare against homogeneous segment cost
            hom = y[s:e].var(ddof=0) * (e - s)
            if best_local[0] < hom - 1e-9 and (best is None or best_local[0] < best[0]):
                best = (best_local[0], best_local[1])
        if best is None:
            break
        m = best[1]
        cps.append(int(m))
        # split the segment that contained m
        new_segments = []
        for s, e in segments:
            if s < m < e:
                new_segments.append((s, m))
                new_segments.append((m, e))
            else:
                new_segments.append((s, e))
        segments = new_segments
    return sorted(cps)


@register_operator(
    "changepoint",
    OperatorKind.TIME_SERIES,
    "Binary-segmentation change-point detection on a 1-D series.",
    inputs=["values", "max_cps", "min_size"],
)
def changepoint(
    values: Any,
    max_cps: int = 3,
    min_size: int = 5,
) -> OperatorResult:
    """Detect mean-shift change points; returns indices and segment means."""
    y = np.asarray(values, dtype=float)
    cps = _binary_segmentation(y, max_cps=max_cps, min_size=min_size)
    bounds = [0] + cps + [len(y)]
    seg_stats = []
    for i in range(len(bounds) - 1):
        s, e = bounds[i], bounds[i + 1]
        seg_stats.append({"start": s, "end": e, "mean": float(y[s:e].mean()), "size": e - s})
    findings = [
        {
            "index": cp,
            "before_mean": float(y[:cp].mean()) if cp > 0 else None,
            "after_mean": float(y[cp:].mean()),
            "jump": float(y[cp:].mean() - y[:cp].mean()),
        }
        for cp in cps
    ]
    return OperatorResult(
        operator="changepoint",
        kind=OperatorKind.TIME_SERIES.value,
        findings=findings,
        metrics={"n_changepoints": len(cps)},
        meta={"segments": seg_stats},
    )


@register_operator(
    "stl",
    OperatorKind.TIME_SERIES,
    "STL seasonal-trend decomposition (statsmodels).",
    inputs=["values", "period"],
    optional_deps=["statsmodels"],
)
def stl(values: Any, period: int = 12) -> OperatorResult:
    """Decompose a series into trend / seasonal / residual components."""
    from statsmodels.tsa.seasonal import STL

    y = pd.Series(np.asarray(values, dtype=float))
    res = STL(y, period=period).fit()
    resid = res.resid.to_numpy()
    findings = [
        {
            "trend_range": [float(res.trend.min()), float(res.trend.max())],
            "seasonal_amp": float(np.abs(res.seasonal).max()),
            "resid_std": float(resid.std()),
        }
    ]
    return OperatorResult(
        operator="stl",
        kind=OperatorKind.TIME_SERIES.value,
        findings=findings,
        metrics={
            "trend_std": float(res.trend.std()),
            "seasonal_std": float(res.seasonal.std()),
            "resid_std": float(resid.std()),
            "period": period,
        },
        meta={
            "strength_trend": float(max(0.0, 1 - 3 * resid.std() / (res.trend.std() + 1e-12))),
            "strength_seasonal": float(
                max(0.0, 1 - 3 * resid.std() / (res.seasonal.std() + 1e-12))
            ),
            "resid": [float(x) for x in resid.tolist()],
            "trend": [float(x) for x in res.trend.tolist()],
            "seasonal": [float(x) for x in res.seasonal.tolist()],
        },
    )


@register_operator(
    "sh_esd",
    OperatorKind.TIME_SERIES,
    "Seasonal Hybrid ESD outlier detection on STL residuals.",
    inputs=["values", "period", "alpha", "max_outliers"],
    optional_deps=["statsmodels", "scipy"],
)
def sh_esd(
    values: Any,
    period: int = 12,
    alpha: float = 0.05,
    max_outliers: int = 10,
) -> OperatorResult:
    """Detect outliers via generalized ESD test on STL residuals."""
    from scipy import stats as sp_stats

    y = np.asarray(values, dtype=float)
    from statsmodels.tsa.seasonal import STL

    r = STL(pd.Series(y), period=period).fit().resid.to_numpy()
    n = len(r)
    findings = []
    # generalized ESD test (Rosner)
    remaining = list(range(n))
    for _ in range(max_outliers):
        if len(remaining) < 3:
            break
        sub = r[remaining]
        mean = sub.mean()
        sd = sub.std(ddof=0)
        if sd == 0:
            break
        stat = np.abs(sub - mean) / sd
        i = int(np.argmax(stat))
        Ri = stat[i]
        m = len(sub)
        p = 1 - alpha
        tbd = sp_stats.t.ppf(p + (1 - p) / 2, m - 2)
        lambda_val = ((m - 1) * tbd) / np.sqrt((m - 2 + tbd**2) * m)
        if Ri > lambda_val and Ri > 3.0:
            idx = remaining[i]
            findings.append({"index": int(idx), "residual": float(r[idx]), "score": float(Ri)})
            remaining.pop(i)
        else:
            break
    return OperatorResult(
        operator="sh_esd",
        kind=OperatorKind.TIME_SERIES.value,
        findings=findings,
        metrics={"n_outliers": len(findings)},
        meta={"period": period, "alpha": alpha},
    )
