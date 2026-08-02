"""Time-series forecasting public API.

The implementation lives in :mod:`gleanchwah.engine.forecasting.trend`. This
package re-exports the stable surface.
"""

from gleanchwah.engine.forecasting.trend import (
    BacktestReport,
    ForecastResult,
    TrendForecaster,
    _normalise_df,
    _residual_ci,
    _resolve_cols,
    _z_score,
)

__all__ = [
    "BacktestReport",
    "ForecastResult",
    "TrendForecaster",
    "_normalise_df",
    "_residual_ci",
    "_resolve_cols",
    "_z_score",
]
