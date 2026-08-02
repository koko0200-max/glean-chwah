"""趋势预测模型 — Time Series Forecasting.

Supports:
- Moving average (简单移动平均)
- Linear regression (线性回归)
- Exponential smoothing (指数平滑)

All algorithms accept a numeric sequence and return predictions with confidence intervals.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# ── Data Structures ─────────────────────────────────────────────────────


@dataclass
class ForecastResult:
    """Container for forecast output."""

    method: str
    """Forecasting method used."""

    history: list[float]
    """Input historical data."""

    predictions: list[float]
    """Predicted future values."""

    confidence_interval: tuple[float, float] | None = None
    """(lower, upper) 95% confidence interval for the prediction."""

    trend: str = "unknown"
    """Trend direction: 'upward', 'downward', 'stable'."""

    trend_slope: float = 0.0
    """Slope of the trend line (positive = upward)."""

    r_squared: float = 0.0
    """R-squared of the trend fit (0.0-1.0)."""

    metadata: dict[str, Any] = field(default_factory=dict)
    """Additional method-specific metadata."""


# ── Utility Functions ───────────────────────────────────────────────────


def _detect_trend(data: list[float]) -> tuple[str, float, float]:
    """Detect trend direction using simple linear regression.

    Args:
        data: Numeric time series.

    Returns:
        Tuple of (trend_label, slope, r_squared).
    """
    n = len(data)
    if n < 2:
        return ("stable", 0.0, 0.0)

    x_mean = (n - 1) / 2.0
    y_mean = sum(data) / n

    numerator = 0.0
    denominator = 0.0
    for i, y in enumerate(data):
        numerator += (i - x_mean) * (y - y_mean)
        denominator += (i - x_mean) ** 2

    if denominator == 0:
        return ("stable", 0.0, 0.0)

    slope = numerator / denominator
    intercept = y_mean - slope * x_mean

    # R-squared
    ss_res = 0.0
    ss_tot = 0.0
    for i, y in enumerate(data):
        y_pred = slope * i + intercept
        ss_res += (y - y_pred) ** 2
        ss_tot += (y - y_mean) ** 2

    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot != 0 else 0.0

    # Trend classification
    if abs(slope) < abs(y_mean) * 0.01:
        trend = "stable"
    elif slope > 0:
        trend = "upward"
    else:
        trend = "downward"

    return trend, slope, r_squared


def _confidence_interval(
    predictions: list[float],
    residuals: list[float],
) -> tuple[float, float]:
    """Calculate 95% confidence interval for mean prediction.

    Uses t-distribution with 1.96 approximation for large samples.
    """
    if len(residuals) < 2:
        return (predictions[0], predictions[0]) if predictions else (0.0, 0.0)

    mean_pred = sum(predictions) / len(predictions)
    residual_std = (
        sum((r - sum(residuals) / len(residuals)) ** 2 for r in residuals) / (len(residuals) - 1)
    ) ** 0.5

    margin = 1.96 * residual_std
    return (mean_pred - margin, mean_pred + margin)


# ── IMP-05: Forecasting Algorithms ──────────────────────────────────────


class Forecaster:
    """Simple time series forecasting engine.

    Supports moving average, linear regression, and exponential smoothing.

    Usage::

        f = Forecaster()
        result = f.moving_average([100, 110, 105, 120, 125], window=3, steps=2)
        print(result.predictions)  # [116.67, 117.22]
        print(result.trend)       # 'upward'
    """

    @staticmethod
    def moving_average(
        data: list[float],
        window: int = 3,
        steps: int = 1,
    ) -> ForecastResult:
        """Simple moving average forecast.

        Args:
            data: Historical numeric sequence (at least window size).
            window: Number of recent data points to average.
            steps: Number of future steps to predict.

        Returns:
            ForecastResult with predictions and trend analysis.

        Raises:
            ValueError: If data is empty or window > len(data).
        """
        if not data:
            raise ValueError("data must not be empty")
        if window > len(data):
            raise ValueError(f"window ({window}) must be <= data length ({len(data)})")

        trend, slope, r2 = _detect_trend(data)

        predictions: list[float] = []
        recent_window = list(data[-window:])

        for _ in range(steps):
            next_val = sum(recent_window) / len(recent_window)
            predictions.append(round(next_val, 4))
            recent_window.pop(0)
            recent_window.append(next_val)

        # Residuals for CI
        residuals: list[float] = []
        for i in range(window, len(data)):
            ma = sum(data[i - window : i]) / window
            residuals.append(data[i] - ma)

        ci = _confidence_interval(predictions, residuals) if residuals else None

        return ForecastResult(
            method="moving_average",
            history=list(data),
            predictions=predictions,
            confidence_interval=ci,
            trend=trend,
            trend_slope=round(slope, 6),
            r_squared=round(r2, 4),
            metadata={"window": window, "steps": steps},
        )

    @staticmethod
    def linear_regression(
        data: list[float],
        steps: int = 1,
    ) -> ForecastResult:
        """Linear regression forecast (simple OLS fit).

        Args:
            data: Historical numeric sequence.
            steps: Number of future steps to predict.

        Returns:
            ForecastResult with predictions and model diagnostics.
        """
        if not data:
            raise ValueError("data must not be empty")

        n = len(data)
        x_mean = (n - 1) / 2.0
        y_mean = sum(data) / n

        numerator = 0.0
        denominator = 0.0
        for i, y in enumerate(data):
            numerator += (i - x_mean) * (y - y_mean)
            denominator += (i - x_mean) ** 2

        slope = 0.0 if denominator == 0 else numerator / denominator

        intercept = y_mean - slope * x_mean

        # Predictions
        predictions: list[float] = []
        for step in range(1, steps + 1):
            x_future = n - 1 + step
            pred = slope * x_future + intercept
            predictions.append(round(pred, 4))

        # R-squared
        ss_res = 0.0
        ss_tot = 0.0
        for i, y in enumerate(data):
            y_pred = slope * i + intercept
            ss_res += (y - y_pred) ** 2
            ss_tot += (y - y_mean) ** 2

        r_squared = 1.0 - (ss_res / ss_tot) if ss_tot != 0 else 0.0

        # Residuals
        residuals = [data[i] - (slope * i + intercept) for i in range(n)]
        ci = _confidence_interval(predictions, residuals) if residuals else None

        trend, _, _ = _detect_trend(data)

        return ForecastResult(
            method="linear_regression",
            history=list(data),
            predictions=predictions,
            confidence_interval=ci,
            trend=trend,
            trend_slope=round(slope, 6),
            r_squared=round(r_squared, 4),
            metadata={
                "slope": round(slope, 6),
                "intercept": round(intercept, 4),
                "steps": steps,
            },
        )

    @staticmethod
    def exponential_smoothing(
        data: list[float],
        alpha: float = 0.3,
        steps: int = 1,
    ) -> ForecastResult:
        """Simple exponential smoothing forecast.

        Args:
            data: Historical numeric sequence.
            alpha: Smoothing factor (0 < alpha < 1). Higher = more responsive.
            steps: Number of future steps to predict.

        Returns:
            ForecastResult with predictions.

        Raises:
            ValueError: If alpha not in (0,1) or data is empty.
        """
        if not data:
            raise ValueError("data must not be empty")
        if not (0 < alpha < 1):
            raise ValueError(f"alpha must be in (0, 1), got {alpha}")

        # Calculate smoothed values
        smoothed = data[0]
        fitted: list[float] = [data[0]]

        for y in data[1:]:
            smoothed = alpha * y + (1 - alpha) * smoothed
            fitted.append(smoothed)

        # Forecast = last smoothed value
        predictions = [round(smoothed, 4) for _ in range(steps)]

        # Residuals
        residuals = [data[i] - fitted[i] for i in range(len(data))]
        ci = _confidence_interval(predictions, residuals) if residuals else None

        trend, slope, r2 = _detect_trend(data)

        return ForecastResult(
            method="exponential_smoothing",
            history=list(data),
            predictions=predictions,
            confidence_interval=ci,
            trend=trend,
            trend_slope=round(slope, 6),
            r_squared=round(r2, 4),
            metadata={
                "alpha": alpha,
                "steps": steps,
                "last_smoothed": round(smoothed, 4),
            },
        )

    @staticmethod
    def auto_forecast(
        data: list[float],
        steps: int = 1,
    ) -> list[ForecastResult]:
        """Run all available forecasting methods and return results.

        Args:
            data: Historical numeric sequence.
            steps: Number of future steps.

        Returns:
            List of ForecastResult from each method.
        """
        results: list[ForecastResult] = []

        # Moving average (window = min(3, len(data)//3))
        ma_window = max(2, min(3, len(data) // 3))
        results.append(Forecaster.moving_average(data, window=ma_window, steps=steps))

        results.append(Forecaster.linear_regression(data, steps=steps))
        results.append(Forecaster.exponential_smoothing(data, steps=steps))

        return results


__all__ = [
    "ForecastResult",
    "Forecaster",
]
