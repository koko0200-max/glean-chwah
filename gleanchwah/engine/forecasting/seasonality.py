"""SeasonalityAnalyzer — decomposes time-series into trend, seasonal, and residual components."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class SeasonalityAnalyzer:
    """Decompose time series into trend, seasonal, and residual components."""

    def decompose(
        self,
        df: pd.DataFrame,
        model: str = "additive",
        period: int | None = None,
    ) -> dict[str, Any]:
        """Decompose a time series into components.

        Args:
            df: DataFrame with ``ds`` (date) and ``y`` (value) columns.
            model: ``additive`` or ``multiplicative``.
            period: Seasonal period. Auto-inferred if None.

        Returns:
            Dict with trend, seasonal, residual, and strength metrics.
        """
        from statsmodels.tsa.seasonal import seasonal_decompose

        if period is None:
            period = self._infer_period(df)

        result = seasonal_decompose(
            df["y"].values,
            model=model,
            period=period,
            extrapolate_trend="freq",
        )

        seasonal_strength = max(
            0, 1 - np.var(result.resid) / np.var(result.seasonal + result.resid)
        )

        return {
            "trend": result.trend.tolist(),
            "seasonal": result.seasonal.tolist(),
            "residual": result.resid.tolist(),
            "seasonal_strength": float(seasonal_strength) if not np.isnan(seasonal_strength) else 0,
            "period": period,
            "model": model,
        }

    def detect_seasonality(self, df: pd.DataFrame) -> dict[str, Any]:
        """Detect whether a time series has significant seasonality."""
        from statsmodels.tsa.stattools import acf

        if len(df) < 14:
            return {"has_seasonality": False, "periods": [], "message": "Too few data points"}

        acf_values = acf(df["y"].values, nlags=min(len(df) // 2, 52))
        peaks = []

        for lag in range(2, len(acf_values)):
            is_local_peak = (
                acf_values[lag] > 0.3
                and acf_values[lag] > acf_values[lag - 1]
                and (lag + 1 >= len(acf_values) or acf_values[lag] > acf_values[lag + 1])
            )
            if is_local_peak:
                peaks.append({"lag": lag, "acf": float(acf_values[lag])})

        peaks.sort(key=lambda x: x["acf"], reverse=True)
        return {"has_seasonality": len(peaks) > 0, "periods": peaks[:3]}

    @staticmethod
    def _infer_period(df: pd.DataFrame) -> int:
        """Infer seasonal period from data frequency."""
        if len(df) < 30:
            return 4
        diffs = pd.Series(pd.to_datetime(df["ds"])).diff().dt.days
        median_gap = diffs.median()
        if median_gap <= 1:
            return 7  # daily data → weekly seasonality
        elif median_gap <= 7:
            return 4  # weekly → monthly (4 weeks)
        elif median_gap <= 31:
            return 12  # monthly → yearly
        return 4
