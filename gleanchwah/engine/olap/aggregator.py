"""Aggregator — statistical aggregation engine for OLAP.

Provides time-window, rolling, and comparative aggregation functions
that complement the DataCube's group-by operations.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import pandas as pd

logger = logging.getLogger(__name__)


def _safe_pct(delta: pd.Series, prev: pd.Series) -> pd.Series:
    """Element-wise percentage change that never yields inf/NaN.

    Where the previous value is zero or missing, the result is ``pd.NA``
    instead of +/-inf or NaN, giving downstream consumers a clean null.
    """
    safe_prev = prev.replace(0, pd.NA)
    pct = delta / safe_prev * 100
    return pct.where(prev.notna() & (prev != 0), other=pd.NA)


@dataclass
class AggregationResult:
    """Result of an aggregation operation."""

    data: pd.DataFrame
    operation: str
    window: str | None = None
    measure: str | None = None


class Aggregator:
    """Statistical aggregation engine for time-series and comparative analysis.

    Features:

    - Rolling window aggregations (moving avg, cumulative sum)
    - Period-over-period comparison (MoM, YoY, QoQ)
    - Share/contribution analysis
    - Percentile and distribution statistics
    """

    def __init__(self, df: pd.DataFrame) -> None:
        self._df = df

    def rolling(
        self,
        measure: str,
        window: int = 3,
        agg: str = "mean",
        min_periods: int | None = None,
        group_by: str | None = None,
    ) -> AggregationResult:
        """Rolling window aggregation.

        Args:
            measure: Column to aggregate.
            window: Window size (number of periods).
            agg: ``mean``, ``sum``, ``std``, or ``min``/``max``.
            min_periods: Minimum observations (defaults to window).
            group_by: Optional grouping column.

        Returns:
            An AggregationResult with the rolling values.
        """
        df = self._df.copy()
        mp = min_periods or window

        if group_by and group_by in df.columns:
            result = df.groupby(group_by)[measure].transform(
                lambda s: s.rolling(window=window, min_periods=mp).agg(agg),
            )
        else:
            result = df[measure].rolling(window=window, min_periods=mp).agg(agg)

        out = df.copy()
        out[f"{measure}_rolling_{agg}_{window}"] = result

        return AggregationResult(
            data=out,
            operation=f"rolling_{agg}",
            window=f"{window}",
            measure=measure,
        )

    def cumulative(
        self,
        measure: str,
        group_by: str | None = None,
    ) -> AggregationResult:
        """Cumulative sum of a measure.

        Args:
            measure: Column to accumulate.
            group_by: Optional grouping column.

        Returns:
            An AggregationResult with cumulative values.
        """
        df = self._df.copy()

        if group_by and group_by in df.columns:
            result = df.groupby(group_by)[measure].cumsum()
        else:
            result = df[measure].cumsum()

        out = df.copy()
        out[f"{measure}_cumulative"] = result

        return AggregationResult(
            data=out,
            operation="cumulative",
            measure=measure,
        )

    def period_over_period(
        self,
        measure: str,
        date_col: str = "month",
        periods: int = 1,
    ) -> AggregationResult:
        """Compute period-over-period change (e.g. MoM, YoY).

        Args:
            measure: Column to compare.
            date_col: Date/period column (must be sortable).
            periods: Number of periods back (1=MoM, 12=YoY).

        Returns:
            An AggregationResult with delta and pct_change columns.
        """
        df = self._df.copy()

        if date_col not in df.columns or measure not in df.columns:
            return AggregationResult(
                data=df,
                operation="period_over_period",
                measure=measure,
            )

        df = df.sort_values(date_col).reset_index(drop=True)
        prev = df[measure].shift(periods)
        delta = df[measure] - prev
        df[f"{measure}_prev_{periods}"] = prev
        df[f"{measure}_delta"] = delta
        df[f"{measure}_pct"] = _safe_pct(delta, prev)

        return AggregationResult(
            data=df,
            operation="period_over_period",
            measure=measure,
        )

    def share_of_total(
        self,
        measure: str,
        group_by: str,
    ) -> AggregationResult:
        """Compute each group's share of the total.

        Args:
            measure: Column for the numerator.
            group_by: Column to group by.

        Returns:
            An AggregationResult with share and percentage columns.
        """
        df = self._df.copy()

        if group_by not in df.columns or measure not in df.columns:
            return AggregationResult(
                data=df,
                operation="share_of_total",
                measure=measure,
            )

        total = df[measure].sum()
        grouped = df.groupby(group_by)[measure].sum().reset_index()
        if pd.isna(total) or total == 0:
            grouped["share"] = 0.0
            grouped["pct"] = 0.0
        else:
            grouped["share"] = grouped[measure] / total
            grouped["pct"] = grouped["share"] * 100

        return AggregationResult(
            data=grouped,
            operation="share_of_total",
            measure=measure,
        )
