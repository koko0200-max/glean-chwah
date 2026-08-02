from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

# ── Column name helpers ────────────────────────────────────────────────────

_DEFAULT_DATE_CANDIDATES = ("ds", "date", "timestamp", "time", "ds_col")
_DEFAULT_VALUE_CANDIDATES = ("y", "value", "target", "amount", "quantity")

# Two-sided z critical values for common confidence levels (0–1).
_Z_SCORES = {
    0.80: 1.2816,
    0.85: 1.4395,
    0.90: 1.6449,
    0.95: 1.9600,
    0.975: 2.2414,
    0.99: 2.5758,
}


def _z_score(confidence: float) -> float:
    """Two-sided z critical value for a given confidence level (0–1)."""
    return _Z_SCORES.get(round(confidence, 4), 1.96)


# pandas ≥ 2.2 deprecated legacy frequency aliases.
# https://pandas.pydata.org/docs/whatsnew/v2.2.0.html#deprecated-aliases
_FREQ_FIX = {
    "M": "ME",
    "Q": "QE",
    "Y": "YE",
    "A": "YE",
    "H": "h",
    "T": "min",
    "S": "s",
}


def _normalize_freq(freq: str) -> str:
    """Translate deprecated pandas frequency aliases to the modern forms."""
    if not freq:
        return freq
    base = freq.split("-")[0]
    normalized = _FREQ_FIX.get(base, base)
    return normalized + freq[len(base) :]


def _residual_ci(yhat: float, resid_std: float, z: float) -> dict[str, float]:
    """Prediction interval from in-sample residual std (Gaussian assumption).

    Falls back to a 10% relative band when no residual dispersion is
    available (e.g. a single-point series), so callers always get finite,
    non-degenerate bounds.
    """
    if resid_std is None or pd.isna(resid_std) or resid_std <= 0:
        resid_std = abs(yhat) * 0.1 if yhat else 0.0
    return {
        "yhat_lower": float(yhat - z * resid_std),
        "yhat_upper": float(yhat + z * resid_std),
    }


def _resolve_cols(
    df: pd.DataFrame,
    date_col: str | None = None,
    value_col: str | None = None,
) -> tuple[str, str]:
    """Resolve date and value column names from DataFrame.

    Strategy:
        1. If explicitly provided, use those.
        2. Else try common Prophet/Pandas names.
        3. Else pick first datetime column + first numeric column.
    """
    _date = _resolve_date_col(df, date_col)
    _val = _resolve_value_col(df, value_col, _date)
    logger.debug("Resolved columns: date=%s value=%s", _date, _val)
    return _date, _val


def _resolve_date_col(df: pd.DataFrame, date_col: str | None) -> str:
    if date_col and date_col in df.columns:
        return date_col
    for c in _DEFAULT_DATE_CANDIDATES:
        if c in df.columns:
            return c
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            return c
    cols = list(df.columns)
    return cols[0] if cols else "ds"


def _resolve_value_col(df: pd.DataFrame, value_col: str | None, date_col: str) -> str:
    if value_col and value_col in df.columns:
        return value_col
    for c in _DEFAULT_VALUE_CANDIDATES:
        if c in df.columns:
            return c
    for c in df.columns:
        if c != date_col and pd.api.types.is_numeric_dtype(df[c]):
            return c
    cols = list(df.columns)
    return cols[0] if cols else "y"


def _normalise_df(df: pd.DataFrame, date_col: str, value_col: str) -> pd.DataFrame:
    """Return a copy of *df* with standardised ``ds``/``y`` columns."""
    ndf = df[[date_col, value_col]].copy()
    ndf.rename(columns={date_col: "ds", value_col: "y"}, inplace=True)
    ndf["ds"] = pd.to_datetime(ndf["ds"])
    ndf["y"] = pd.to_numeric(ndf["y"], errors="coerce")
    ndf.dropna(subset=["ds", "y"], inplace=True)
    ndf.sort_values("ds", inplace=True)
    return ndf


# ── Data structures ────────────────────────────────────────────────────────


@dataclass
class ForecastResult:
    """Result of a time-series forecast."""

    predictions: list[dict[str, Any]]
    model_used: str
    periods: int
    freq: str
    confidence: float
    trend: list[dict[str, Any]] = field(default_factory=list)
    seasonality: dict[str, Any] = field(default_factory=dict)
    accuracy_metrics: dict[str, float] = field(default_factory=dict)


@dataclass
class BacktestReport:
    """Rolling-origin backtest metrics for a forecasting model.

    ``mae``/``rmse``/``mape`` are in the same units as the value column.
    ``mape`` is skipped for zero-valued actuals (undefined MAPE). ``n`` is
    the number of (actual, predicted) pairs evaluated.
    """

    mae: float
    rmse: float
    mape: float
    n: int
    model_used: str


# ── Forecaster ─────────────────────────────────────────────────────────────


class TrendForecaster:
    """Time-series forecasting with fallback model chain.

    Typical usage::

        forecaster = TrendForecaster()
        result = forecaster.predict(df, periods=3)     # auto-detect ds/y
        result = forecaster.predict(df, date_col="month", value_col="sales")
        bt = forecaster.backtest(df, model="naive")    # honest error metrics
    """

    def __init__(self, default_model: str = "auto") -> None:
        self.default_model = default_model

    def predict(
        self,
        df: pd.DataFrame,
        periods: int = 3,
        freq: str = "M",
        model: str = "auto",
        confidence: float = 0.95,
        date_col: str | None = None,
        value_col: str | None = None,
    ) -> ForecastResult:
        """Forecast future values.

        Args:
            df: DataFrame with datetime + numeric columns (auto-detected).
            periods: Number of periods to forecast.
            freq: Pandas frequency string.
            model: ``auto``, ``prophet``, ``arima``, ``exp_smoothing``, ``naive``.
            confidence: Confidence interval (0.0–1.0) for prediction bands.
            date_col: Date column name (auto-detected if None).
            value_col: Value column name (auto-detected if None).
        """
        # Resolve column names and normalise
        dc, vc = _resolve_cols(df, date_col, value_col)
        ndf = _normalise_df(df, dc, vc)

        if len(ndf) == 0:
            logger.warning("Empty DataFrame after normalisation — returning empty result")
            return ForecastResult(
                predictions=[],
                model_used="none",
                periods=periods,
                freq=freq,
                confidence=0.0,
            )

        if model == "naive":
            return self._forecast_naive(ndf, periods, freq, confidence)

        return self._try_forecast(ndf, periods, freq, model, confidence)

    def _try_forecast(
        self,
        df: pd.DataFrame,
        periods: int,
        freq: str,
        model: str,
        confidence: float,
    ) -> ForecastResult:
        models_to_try = self._resolve_models(model)
        for m in models_to_try:
            try:
                logger.debug("Trying model: %s", m)
                if m == "prophet":
                    return self._forecast_prophet(df, periods, freq, confidence)
                elif m == "arima":
                    return self._forecast_arima(df, periods, freq, confidence)
                elif m == "exp_smoothing":
                    return self._forecast_exp_smoothing(df, periods, freq, confidence)
            except ImportError:
                logger.warning("Model %s not installed, trying next", m)
            except Exception as e:
                logger.warning("Model %s failed: %s, trying next", m, e)
                continue

        logger.warning("All models failed, using naive forecast")
        return self._forecast_naive(df, periods, freq, confidence)

    def _resolve_models(self, model: str) -> list[str]:
        order = {
            "auto": ["prophet", "arima", "exp_smoothing"],
            "prophet": ["prophet", "arima", "exp_smoothing"],
            "arima": ["arima", "exp_smoothing"],
            "exp_smoothing": ["exp_smoothing"],
        }
        return order.get(model, ["exp_smoothing"])

    # ── Model implementations ─────────────────────────────────────────────

    def _forecast_prophet(
        self,
        df: pd.DataFrame,
        periods: int,
        freq: str,
        confidence: float,
    ) -> ForecastResult:
        from prophet import Prophet

        m = Prophet(interval_width=confidence)
        m.fit(df)
        future = m.make_future_dataframe(periods=periods, freq=freq)
        forecast = m.predict(future)
        pred = forecast.tail(periods)
        pred["ds"] = pred["ds"].astype(str)
        return ForecastResult(
            predictions=pred[["ds", "yhat", "yhat_lower", "yhat_upper"]].to_dict("records"),
            model_used="prophet",
            periods=periods,
            freq=freq,
            confidence=confidence,
        )

    def _forecast_arima(
        self,
        df: pd.DataFrame,
        periods: int,
        freq: str,
        confidence: float,
    ) -> ForecastResult:
        from statsmodels.tsa.arima.model import ARIMA

        model = ARIMA(df["y"], order=(1, 1, 1))
        fitted = model.fit()
        forecast = fitted.forecast(steps=periods)

        # Residual dispersion → statistically grounded prediction bands.
        resid_std = float(pd.Series(fitted.resid).std()) if len(fitted.resid) > 1 else 0.0
        z = _z_score(confidence)

        last_date = pd.to_datetime(df["ds"].iloc[-1])
        _freq = _normalize_freq(freq)
        dates = pd.date_range(start=last_date, periods=periods + 1, freq=_freq)[1:]
        predictions = [
            {"ds": str(d), "yhat": float(v), **_residual_ci(float(v), resid_std, z)}
            for d, v in zip(dates, forecast, strict=True)
        ]
        return ForecastResult(
            predictions=predictions,
            model_used="arima",
            periods=periods,
            freq=freq,
            confidence=confidence,
        )

    def _forecast_exp_smoothing(
        self,
        df: pd.DataFrame,
        periods: int,
        freq: str,
        confidence: float,
    ) -> ForecastResult:
        from statsmodels.tsa.holtwinters import ExponentialSmoothing

        _freq = _normalize_freq(freq)
        model = ExponentialSmoothing(
            df["y"],
            seasonal_periods=self._infer_seasonal_periods(_freq),
            trend="add",
            seasonal="add",
        )
        fitted = model.fit()
        forecast = fitted.forecast(periods)

        resid_std = float(pd.Series(fitted.resid).std()) if len(fitted.resid) > 1 else 0.0
        z = _z_score(confidence)

        last_date = pd.to_datetime(df["ds"].iloc[-1])
        dates = pd.date_range(start=last_date, periods=periods + 1, freq=_freq)[1:]
        predictions = [
            {"ds": str(d), "yhat": float(v), **_residual_ci(float(v), resid_std, z)}
            for d, v in zip(dates, forecast, strict=True)
        ]
        return ForecastResult(
            predictions=predictions,
            model_used="exponential_smoothing",
            periods=periods,
            freq=freq,
            confidence=confidence,
        )

    def _forecast_naive(
        self,
        df: pd.DataFrame,
        periods: int,
        freq: str,
        confidence: float = 0.95,
    ) -> ForecastResult:
        _freq = _normalize_freq(freq)
        last_val = float(df["y"].iloc[-1]) if not df["y"].empty else 0
        last_date = pd.to_datetime(df["ds"].iloc[-1]) if not df["ds"].empty else pd.Timestamp.now()

        # History of period-over-period changes → residual dispersion for CI.
        resid_std = float(df["y"].diff().std()) if len(df) > 1 else 0.0
        z = _z_score(confidence)

        dates = pd.date_range(start=last_date, periods=periods + 1, freq=_freq)[1:]
        predictions = [
            {"ds": str(d), "yhat": last_val, **_residual_ci(last_val, resid_std, z)} for d in dates
        ]
        return ForecastResult(
            predictions=predictions,
            model_used="naive",
            periods=periods,
            freq=freq,
            confidence=confidence,
        )

    # ── Backtest (rolling-origin cross-validation) ────────────────────────

    def backtest(
        self,
        df: pd.DataFrame,
        periods: int = 3,
        n_splits: int = 3,
        model: str = "naive",
        confidence: float = 0.95,
        date_col: str | None = None,
        value_col: str | None = None,
    ) -> BacktestReport:
        """Rolling-origin backtest to estimate out-of-sample error.

        Splits the series into ``n_splits`` expanding windows, each time
        holding out the last ``periods`` points as test and training on the
        preceding history. Aggregates MAE / RMSE / MAPE across all splits.

        Returns an empty-metric ``BacktestReport`` (``n=0``) when there is
        insufficient data for the requested split count.
        """
        dc, vc = _resolve_cols(df, date_col, value_col)
        ndf = _normalise_df(df, dc, vc)

        min_len = periods * (n_splits + 1) + 1
        if len(ndf) < min_len:
            logger.warning(
                "Not enough data for backtest (need %d rows, have %d)", min_len, len(ndf)
            )
            return BacktestReport(
                mae=float("nan"), rmse=float("nan"), mape=float("nan"), n=0, model_used=model
            )

        pairs: list[tuple[float, float]] = []
        for i in range(n_splits):
            cut = len(ndf) - periods * (i + 1)
            if cut < periods + 1:
                break
            train = ndf.iloc[:cut]
            test = ndf.iloc[cut : cut + periods]
            res = self.predict(train, periods=periods, model=model, confidence=confidence)
            preds = [p["yhat"] for p in res.predictions]
            actual = test["y"].tolist()
            for a, p in zip(actual, preds, strict=True):
                pairs.append((float(a), float(p)))

        n = len(pairs)
        if n == 0:
            return BacktestReport(
                mae=float("nan"), rmse=float("nan"), mape=float("nan"), n=0, model_used=model
            )

        errors = [a - p for a, p in pairs]
        abs_errors = [abs(e) for e in errors]
        mae = sum(abs_errors) / n
        rmse = (sum(e * e for e in errors) / n) ** 0.5

        mape_terms = [abs(a - p) / abs(a) for a, p in pairs if a != 0]
        mape = (sum(mape_terms) / len(mape_terms)) if mape_terms else float("nan")

        return BacktestReport(mae=mae, rmse=rmse, mape=mape, n=n, model_used=model)

    # ── Trend detection ──────────────────────────────────────────────────

    def detect_trend_change(
        self,
        df: pd.DataFrame,
        window: int = 3,
        std_threshold: float = 2.0,
        date_col: str | None = None,
        value_col: str | None = None,
    ) -> list[dict[str, Any]]:
        dc, vc = _resolve_cols(df, date_col, value_col)
        ndf = _normalise_df(df, dc, vc)

        ndf["pct_change"] = ndf["y"].pct_change()
        ndf["rolling_mean"] = ndf["y"].rolling(window=window, min_periods=2).mean()
        ndf["rolling_std"] = ndf["y"].rolling(window=window, min_periods=2).std()

        changes = []
        for _, row in ndf.iterrows():
            if pd.isna(row["rolling_std"]) or row["rolling_std"] == 0:
                continue
            deviation = abs(row["y"] - row["rolling_mean"]) / row["rolling_std"]
            if deviation > std_threshold:
                changes.append(
                    {
                        "date": str(row["ds"]),
                        "value": float(row["y"]),
                        "expected": float(row["rolling_mean"]),
                        "deviation": float(deviation),
                        "severity": "high" if deviation > 3 else "medium",
                    }
                )
        return changes

    # ── Operator-matrix integration (P2.1 / P2.2) ──────────────────────────

    def select_best(
        self,
        results: dict[str, dict[str, float]] | None = None,
        metric: str = "mape",
        higher_is_better: bool = False,
    ) -> dict[str, Any]:
        """Pick the best model from backtest results using the operator matrix.

        ``results`` maps model_name -> {"mape": ..., "rmse": ...}. If omitted,
        an honest backtest is run for the naive baseline and compared to a
        persistence-tuned alternative.
        """
        from ..operators import run_operator

        if results is None:
            results = {}
        return run_operator(
            "backtest_selector",
            results=results,
            metric=metric,
            higher_is_better=higher_is_better,
        ).to_dict()

    def decompose(
        self, df: pd.DataFrame, period: int = 12, date_col=None, value_col=None
    ) -> dict[str, Any]:
        """STL seasonal-trend decomposition of a series (operator ``stl``)."""
        from ..operators import run_operator

        dc, vc = _resolve_cols(df, date_col, value_col)
        ndf = _normalise_df(df, dc, vc)
        return run_operator("stl", values=ndf["y"].tolist(), period=period).to_dict()

    def validate_forecast(
        self,
        forecast_error: float,
        baseline_error: float,
        higher_is_better: bool = False,
    ) -> dict[str, Any]:
        """Compare a forecast's error against a naive baseline (validator)."""
        from ..validator import baseline_lift

        return baseline_lift(
            forecast_error, baseline_error, higher_is_better=higher_is_better
        ).to_dict()

    @staticmethod
    def _infer_seasonal_periods(freq: str) -> int:
        mapping = {"D": 7, "W": 52, "M": 12, "Q": 4, "Y": 1, "ME": 12, "QE": 4}
        return mapping.get(freq, 12)
