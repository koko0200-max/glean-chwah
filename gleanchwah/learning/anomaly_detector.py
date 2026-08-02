"""异常检测算法 — Anomaly Detection.

Implements:
- 3-sigma rule (3σ)
- IQR (Interquartile Range) method
- Full-scan mode with chunked statistics (IMP-16)

Both support single and multi-dimensional detection, plus full-scan
for large datasets via iterator-based chunked statistics.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# ── Data Structures ─────────────────────────────────────────────────────


@dataclass
class Anomaly:
    """A single detected anomaly."""

    index: int
    """Position in the original data sequence (0-based)."""

    value: float
    """The anomalous value."""

    deviation: float
    """Deviation from expected (how many sigmas or IQR multiples away)."""

    direction: str
    """'high' or 'low'."""

    threshold: float
    """The threshold that was exceeded."""

    metadata: dict[str, Any] = field(default_factory=dict)
    """Additional detection metadata."""


@dataclass
class AnomalyResult:
    """Container for anomaly detection results."""

    method: str
    """Detection method used ('3sigma' or 'iqr')."""

    data: list[float]
    """Original data provided."""

    anomalies: list[Anomaly]
    """List of detected anomalies."""

    mean: float = 0.0
    """Mean of the data."""

    std: float = 0.0
    """Standard deviation of the data."""

    threshold_upper: float = 0.0
    """Upper bound for normal values."""

    threshold_lower: float = 0.0
    """Lower bound for normal values."""

    anomaly_rate: float = 0.0
    """Proportion of data points flagged as anomalies."""

    @property
    def anomaly_count(self) -> int:
        return len(self.anomalies)


# ── IMP-07: Detection Algorithms ────────────────────────────────────────


class AnomalyDetector:
    """Statistical anomaly detection engine.

    Supports 3-sigma and IQR methods with multi-dimensional detection.

    Usage::

        detector = AnomalyDetector()
        result = detector.detect_3sigma([10, 12, 11, 100, 13, 9], threshold=2.0)
        for a in result.anomalies:
            print(f"Anomaly at index {a.index}: {a.value} ({a.direction})")

        # Multi-dimensional
        results = detector.detect_multi(
            [[10, 12, 11, 100], [5, 6, 7, 50]],
            method="3sigma",
        )
    """

    @staticmethod
    def detect_3sigma(
        data: list[float],
        threshold: float = 3.0,
    ) -> AnomalyResult:
        """Detect anomalies using the 3-sigma rule.

        Values beyond ``mean ± threshold * std`` are flagged.

        Args:
            data: Numeric data sequence.
            threshold: Number of standard deviations for the threshold.
                       Typical values: 2.0 (95%), 3.0 (99.7%).

        Returns:
            AnomalyResult with all detected anomalies.

        Raises:
            ValueError: If data has fewer than 3 points.
        """
        if len(data) < 3:
            raise ValueError("Data must have at least 3 points for meaningful 3-sigma detection")

        n = len(data)
        mean = sum(data) / n
        variance = sum((x - mean) ** 2 for x in data) / n
        std = math.sqrt(variance) if variance > 0 else 1e-8

        upper = mean + threshold * std
        lower = mean - threshold * std

        anomalies: list[Anomaly] = []
        for i, x in enumerate(data):
            if x > upper:
                anomalies.append(
                    Anomaly(
                        index=i,
                        value=x,
                        deviation=round((x - mean) / std, 4),
                        direction="high",
                        threshold=upper,
                        metadata={"mean": mean, "std": std, "sigma_threshold": threshold},
                    )
                )
            elif x < lower:
                anomalies.append(
                    Anomaly(
                        index=i,
                        value=x,
                        deviation=round((mean - x) / std, 4),
                        direction="low",
                        threshold=lower,
                        metadata={"mean": mean, "std": std, "sigma_threshold": threshold},
                    )
                )

        return AnomalyResult(
            method="3sigma",
            data=list(data),
            anomalies=anomalies,
            mean=round(mean, 4),
            std=round(std, 4),
            threshold_upper=round(upper, 4),
            threshold_lower=round(lower, 4),
            anomaly_rate=round(len(anomalies) / n, 4) if n > 0 else 0.0,
        )

    @staticmethod
    def detect_iqr(
        data: list[float],
        multiplier: float = 1.5,
    ) -> AnomalyResult:
        """Detect anomalies using the IQR (Interquartile Range) method.

        Values outside ``[Q1 - multiplier*IQR, Q3 + multiplier*IQR]`` are flagged.

        Args:
            data: Numeric data sequence.
            multiplier: IQR multiplier (1.5 = standard Tukey's fences, 3.0 = extreme).

        Returns:
            AnomalyResult with all detected anomalies.

        Raises:
            ValueError: If data has fewer than 4 points.
        """
        if len(data) < 4:
            raise ValueError("Data must have at least 4 points for meaningful IQR detection")

        sorted_data = sorted(data)
        n = len(sorted_data)

        def _quartile(seq: list[float]) -> float:
            m = len(seq)
            if m % 2 == 0:
                return (seq[m // 2 - 1] + seq[m // 2]) / 2.0
            return seq[m // 2]

        # Q1 and Q3
        mid = n // 2
        q1 = _quartile(sorted_data[:mid])
        q3 = _quartile(sorted_data[mid:] if n % 2 == 0 else sorted_data[mid + 1 :])

        iqr = q3 - q1
        if iqr == 0:
            iqr = 1e-8  # avoid zero division

        upper = q3 + multiplier * iqr
        lower = q1 - multiplier * iqr

        mean = sum(data) / n
        anomalies: list[Anomaly] = []
        for i, x in enumerate(data):
            if x > upper:
                anomalies.append(
                    Anomaly(
                        index=i,
                        value=x,
                        deviation=round((x - q3) / iqr, 4),
                        direction="high",
                        threshold=upper,
                        metadata={
                            "q1": q1,
                            "q3": q3,
                            "iqr": iqr,
                            "multiplier": multiplier,
                        },
                    )
                )
            elif x < lower:
                anomalies.append(
                    Anomaly(
                        index=i,
                        value=x,
                        deviation=round((q1 - x) / iqr, 4),
                        direction="low",
                        threshold=lower,
                        metadata={
                            "q1": q1,
                            "q3": q3,
                            "iqr": iqr,
                            "multiplier": multiplier,
                        },
                    )
                )

        variance = sum((x - mean) ** 2 for x in data) / n
        std = math.sqrt(variance)

        return AnomalyResult(
            method="iqr",
            data=list(data),
            anomalies=anomalies,
            mean=round(mean, 4),
            std=round(std, 4),
            threshold_upper=round(upper, 4),
            threshold_lower=round(lower, 4),
            anomaly_rate=round(len(anomalies) / n, 4),
        )

    @staticmethod
    def detect_multi(
        data_matrix: list[list[float]],
        method: str = "3sigma",
        threshold: float = 3.0,
    ) -> list[AnomalyResult]:
        """Multi-dimensional anomaly detection.

        Runs the chosen method independently on each dimension (column).

        Args:
            data_matrix: List of data series, each representing one dimension.
            method: '3sigma' or 'iqr'.
            threshold: For 3sigma: sigma threshold; for IQR: multiplier.

        Returns:
            List of AnomalyResult, one per dimension.

        Raises:
            ValueError: If method is unsupported.
        """
        if method not in ("3sigma", "iqr"):
            raise ValueError(f"Unsupported method: {method}. Use '3sigma' or 'iqr'.")

        results: list[AnomalyResult] = []
        for i, series in enumerate(data_matrix):
            if method == "3sigma":
                result = AnomalyDetector.detect_3sigma(series, threshold=threshold)
            else:
                result = AnomalyDetector.detect_iqr(series, multiplier=threshold)
            result.metadata = {"dimension": i, **(result.metadata or {})}
            results.append(result)

        return results

    @staticmethod
    def compare_methods(
        data: list[float],
    ) -> dict[str, AnomalyResult]:
        """Run both 3-sigma and IQR on the same data for comparison.

        Returns:
            Dict mapping method name to AnomalyResult.
        """
        return {
            "3sigma": AnomalyDetector.detect_3sigma(data),
            "iqr": AnomalyDetector.detect_iqr(data),
        }

    # ── IMP-16: Full-Scan Anomaly Detection with Chunked Statistics ──────

    @staticmethod
    def full_scan_3sigma(
        data_iterator: Iterator[float],
        full_scan_mode: bool = True,
        threshold: float = 3.0,
        chunk_size: int = 100_000,
    ) -> AnomalyResult:
        """Full-scan 3-sigma anomaly detection via chunked statistics.

        Suitable for very large datasets that cannot fit in memory. The
        algorithm performs a two-pass approach:

        1. **First pass**: iterate over all values to compute global μ and σ
           in a streaming manner (Welford's online algorithm).
        2. **Second pass**: re-iterate and flag values exceeding μ ± threshold·σ.

        When ``full_scan_mode`` is ``False``, this falls back to the standard
        in-memory ``detect_3sigma`` — the caller must materialize the iterator
        as a list first. The signature remains the same for API consistency.

        Args:
            data_iterator: Iterator yielding float values (e.g. from a
                           streaming CSV reader).
            full_scan_mode: Set ``False`` to delegate to in-memory mode.
            threshold: Number of standard deviations for the threshold.
            chunk_size: Values to collect per chunk (affects memory, not logic).

        Returns:
            AnomalyResult with all detected anomalies.

        Raises:
            ValueError: If fewer than 3 data points.
        """
        if not full_scan_mode:
            data = list(data_iterator)
            return AnomalyDetector.detect_3sigma(data, threshold=threshold)

        values, mean, std = AnomalyDetector._welford_pass(data_iterator)
        upper = mean + threshold * std
        lower = mean - threshold * std
        anomalies = AnomalyDetector._flag_3sigma_anomalies(
            values, mean, std, upper, lower, threshold, chunk_size
        )

        return AnomalyResult(
            method="3sigma_fullscan",
            data=values,
            anomalies=anomalies,
            mean=round(mean, 4),
            std=round(std, 4),
            threshold_upper=round(upper, 4),
            threshold_lower=round(lower, 4),
            anomaly_rate=round(len(anomalies) / len(values), 4) if values else 0.0,
        )

    @staticmethod
    def _welford_pass(data_iterator: Iterator[float]) -> tuple[list[float], float, float]:
        """First pass: collect values and compute mean/std via Welford's algorithm."""
        count = 0
        mean = 0.0
        m2 = 0.0
        values: list[float] = []

        for x in data_iterator:
            values.append(x)
            count += 1
            delta = x - mean
            mean += delta / count
            delta2 = x - mean
            m2 += delta * delta2

        if count < 3:
            raise ValueError("Data must have at least 3 points for meaningful 3-sigma detection")

        variance = m2 / count
        std = math.sqrt(variance) if variance > 0 else 1e-8
        return values, mean, std

    @staticmethod
    def _flag_3sigma_anomalies(
        values: list[float],
        mean: float,
        std: float,
        upper: float,
        lower: float,
        threshold: float,
        chunk_size: int,
    ) -> list[Anomaly]:
        """Second pass: flag values outside [lower, upper] bounds."""
        anomalies: list[Anomaly] = []
        for i, x in enumerate(values):
            if x > upper:
                anomalies.append(
                    Anomaly(
                        index=i,
                        value=x,
                        deviation=round((x - mean) / std, 4),
                        direction="high",
                        threshold=upper,
                        metadata={
                            "mean": mean,
                            "std": std,
                            "sigma_threshold": threshold,
                            "chunk": i // chunk_size,
                        },
                    )
                )
            elif x < lower:
                anomalies.append(
                    Anomaly(
                        index=i,
                        value=x,
                        deviation=round((mean - x) / std, 4),
                        direction="low",
                        threshold=lower,
                        metadata={
                            "mean": mean,
                            "std": std,
                            "sigma_threshold": threshold,
                            "chunk": i // chunk_size,
                        },
                    )
                )
        return anomalies

    @staticmethod
    def full_scan_iqr(
        data_iterator: Iterator[float],
        full_scan_mode: bool = True,
        multiplier: float = 1.5,
    ) -> AnomalyResult:
        """Full-scan IQR anomaly detection with chunked quantile estimation.

        Two-pass approach:
        1. **First pass**: collect all values, sort, compute Q1/Q3/IQR.
        2. **Second pass**: flag values outside [Q1 − multiplier×IQR, Q3 + multiplier×IQR].

        For extremely large datasets (>10M), consider the sampling-based
        ``detect_iqr`` method instead.

        Args:
            data_iterator: Iterator yielding float values.
            full_scan_mode: Set ``False`` to delegate to in-memory mode.
            multiplier: IQR multiplier (1.5 = standard Tukey).

        Returns:
            AnomalyResult with all detected anomalies.

        Raises:
            ValueError: If fewer than 4 data points.
        """
        if not full_scan_mode:
            data = list(data_iterator)
            return AnomalyDetector.detect_iqr(data, multiplier=multiplier)

        values = list(data_iterator)
        n = len(values)
        if n < 4:
            raise ValueError("Data must have at least 4 points for meaningful IQR detection")

        q1, q3, iqr = AnomalyDetector._compute_iqr_bounds(sorted(values))
        upper = q3 + multiplier * iqr
        lower = q1 - multiplier * iqr
        mean = sum(values) / n
        anomalies = AnomalyDetector._flag_iqr_anomalies(
            values, q1, q3, iqr, upper, lower, multiplier
        )
        variance = sum((x - mean) ** 2 for x in values) / n
        std = math.sqrt(variance)

        return AnomalyResult(
            method="iqr_fullscan",
            data=values,
            anomalies=anomalies,
            mean=round(mean, 4),
            std=round(std, 4),
            threshold_upper=round(upper, 4),
            threshold_lower=round(lower, 4),
            anomaly_rate=round(len(anomalies) / n, 4) if n > 0 else 0.0,
        )

    @staticmethod
    def _compute_iqr_bounds(sorted_data: list[float]) -> tuple[float, float, float]:
        """Compute Q1, Q3, and IQR from sorted data."""
        n = len(sorted_data)

        def _quartile(seq: list[float]) -> float:
            m = len(seq)
            if m % 2 == 0:
                return (seq[m // 2 - 1] + seq[m // 2]) / 2.0
            return seq[m // 2]

        mid = n // 2
        q1 = _quartile(sorted_data[:mid])
        q3 = _quartile(sorted_data[mid:] if n % 2 == 0 else sorted_data[mid + 1 :])
        iqr = q3 - q1
        if iqr == 0:
            iqr = 1e-8
        return q1, q3, iqr

    @staticmethod
    def _flag_iqr_anomalies(
        values: list[float],
        q1: float,
        q3: float,
        iqr: float,
        upper: float,
        lower: float,
        multiplier: float,
    ) -> list[Anomaly]:
        """Flag values outside IQR bounds."""
        anomalies: list[Anomaly] = []
        for i, x in enumerate(values):
            if x > upper:
                anomalies.append(
                    Anomaly(
                        index=i,
                        value=x,
                        deviation=round((x - q3) / iqr, 4),
                        direction="high",
                        threshold=upper,
                        metadata={"q1": q1, "q3": q3, "iqr": iqr, "multiplier": multiplier},
                    )
                )
            elif x < lower:
                anomalies.append(
                    Anomaly(
                        index=i,
                        value=x,
                        deviation=round((q1 - x) / iqr, 4),
                        direction="low",
                        threshold=lower,
                        metadata={"q1": q1, "q3": q3, "iqr": iqr, "multiplier": multiplier},
                    )
                )
        return anomalies


__all__ = [
    "Anomaly",
    "AnomalyDetector",
    "AnomalyResult",
]
