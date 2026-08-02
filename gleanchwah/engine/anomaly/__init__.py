"""AnomalyDetector — multi-method anomaly detection engine.

Supports statistical (Z-score), machine learning (Isolation Forest),
and business rule-based detection with severity scoring.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional  # noqa: F401

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class AnomalyResult:
    """A single detected anomaly."""

    metric: str
    value: float
    expected: float
    deviation: float
    severity: str  # "critical" | "high" | "medium" | "low"
    method: str  # "zscore" | "isolation_forest" | "rule" | "trend"
    dimension: str = ""
    date: str = ""
    rule_name: str = ""
    detail: str = ""


@dataclass
class AnomalyReport:
    """Report of all detected anomalies."""

    anomalies: list[AnomalyResult] = field(default_factory=list)
    total_count: int = 0
    critical_count: int = 0
    high_count: int = 0
    medium_count: int = 0
    methods_used: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "total": self.total_count,
            "critical": self.critical_count,
            "high": self.high_count,
            "medium": self.medium_count,
            "methods": self.methods_used,
        }


class AnomalyDetector:
    """Multi-method anomaly detection engine.

    Typical usage::

        detector = AnomalyDetector()
        detector.add_rule("high_shortage", "shortage_rate > 30", "critical")

        report = detector.detect(df, methods=["zscore", "rules"])
        for a in report.anomalies:
            logger.info(f"{a.severity}: {a.metric} = {a.value} (expected {a.expected})")
    """

    def __init__(self) -> None:
        self._rules: list[dict[str, Any]] = []

    def add_rule(
        self,
        name: str,
        condition: str,
        severity: str = "warning",
    ) -> None:
        """Add a business rule for anomaly detection.

        Args:
            name: Rule identifier.
            condition: Expression like ``"shortage_rate > 30"`` or
                ``"freight_growth > 50"``.
            severity: ``critical``, ``high``, ``medium``, ``low``.
        """
        self._rules.append(
            {
                "name": name,
                "condition": condition,
                "severity": severity,
            }
        )
        logger.info("Added rule '%s': %s (severity=%s)", name, condition, severity)

    def detect(
        self,
        df: pd.DataFrame,
        methods: list[str] | None = None,
    ) -> AnomalyReport:
        """Run anomaly detection using specified methods.

        Args:
            df: DataFrame with numeric columns to check.
            methods: Detection methods. Defaults to all available.

        Returns:
            An ``AnomalyReport`` with all detected anomalies.
        """
        if methods is None:
            methods = ["zscore", "rules"]

        report = AnomalyReport(methods_used=methods)

        if "zscore" in methods:
            results = self._detect_zscore(df)
            report.anomalies.extend(results)

        if "isolation_forest" in methods:
            results = self._detect_isolation_forest(df)
            report.anomalies.extend(results)

        if "rules" in methods:
            results = self._detect_rules(df)
            report.anomalies.extend(results)

        # Deduplicate by (metric, dimension, date)
        seen: set[tuple[str, str, str]] = set()
        unique: list[AnomalyResult] = []
        for a in sorted(report.anomalies, key=lambda x: abs(x.deviation), reverse=True):
            key = (a.metric, a.dimension, a.date)
            if key not in seen:
                seen.add(key)
                unique.append(a)

        report.anomalies = unique[:50]  # cap at 50
        report.total_count = len(report.anomalies)
        report.critical_count = sum(1 for a in report.anomalies if a.severity == "critical")
        report.high_count = sum(1 for a in report.anomalies if a.severity == "high")
        report.medium_count = sum(1 for a in report.anomalies if a.severity == "medium")

        return report

    def diagnose(
        self,
        values: Any,
        period: int = 12,
        alpha: float = 0.05,
        methods: list[str] | None = None,
    ) -> dict[str, Any]:
        """Multi-method anomaly diagnosis via the operator matrix + validator.

        Runs ``threshold_rule`` and ``sh_esd`` (and optionally ``changepoint``),
        fuses their flags with an ensemble vote, then ``cross_check`` agreement.
        Returns raw findings, the consensus flags, and a validation report —
        the operator-matrix (P2.1) + validation-layer (P2.2) integration point.
        """

        from ..validator import cross_check

        vals = np.asarray(values, dtype=float).ravel()
        methods = methods or ["threshold_rule", "sh_esd", "changepoint"]

        resid = self._diagnose_detrend(vals, period)
        findings = self._diagnose_run_methods(vals, resid, methods, period, alpha)
        consensus = self._diagnose_ensemble(findings, vals)
        cc = cross_check(
            {k: [{"index": f["index"]} for f in v] for k, v in findings.items()},
            key="index",
        )
        total_flagged = sum(len(v) for v in findings.values())
        verdict, score = self._diagnose_verdict(total_flagged, consensus, cc)
        validation = self._diagnose_validation(verdict, score, cc, consensus, total_flagged)
        return {
            "findings": findings,
            "consensus": consensus,
            "validation": validation,
        }

    @staticmethod
    def _diagnose_detrend(vals: np.ndarray, period: int) -> np.ndarray:
        """STL detrend: extract stationary residuals from trend + seasonality."""
        from ..operators import run_operator

        try:
            decomp = run_operator("stl", values=vals.tolist(), period=period)
            t = decomp.meta.get("trend")
            s = decomp.meta.get("seasonal")
            if t is not None and s is not None:
                return vals - np.asarray(t, dtype=float) - np.asarray(s, dtype=float)
        except Exception as _exc:
            pass
        return vals

    @staticmethod
    def _diagnose_run_methods(
        vals: np.ndarray,
        resid: np.ndarray,
        methods: list[str],
        period: int,
        alpha: float,
    ) -> dict[str, list[dict]]:
        """Run each configured detection method and collect findings."""
        from ..operators import run_operator

        findings: dict[str, list[dict]] = {}
        if "threshold_rule" in methods:
            tr_up = run_operator("threshold_rule", values=resid, mode="above", k=3.5)
            tr_dn = run_operator("threshold_rule", values=resid, mode="below", k=3.5)
            findings["threshold_rule"] = tr_up.findings + tr_dn.findings
        if "sh_esd" in methods:
            try:
                se = run_operator("sh_esd", values=vals, period=period, alpha=alpha)
                findings["sh_esd"] = se.findings
            except Exception as _exc:
                findings["sh_esd"] = []
        if "changepoint" in methods:
            try:
                cp = run_operator("changepoint", values=vals, max_cps=3)
                findings["changepoint"] = cp.findings
            except Exception as _exc:
                findings["changepoint"] = []
        return findings

    @staticmethod
    def _diagnose_ensemble(findings: dict[str, list[dict]], vals: np.ndarray) -> list[dict]:
        """Fuse per-method flags into a consensus via ensemble vote."""
        from ..operators import run_operator

        votes = []
        for _name, fr in findings.items():
            arr = np.zeros(len(vals), dtype=int)
            for f in fr:
                idx = f.get("index")
                if idx is not None and 0 <= int(idx) < len(vals):
                    arr[int(idx)] = 1
            if arr.sum() > 0:
                votes.append(arr)
        if len(votes) >= 2:
            ev = run_operator("ensemble_vote", votes=votes, threshold=0.5)
            return ev.findings
        return []

    @staticmethod
    def _diagnose_verdict(
        total_flagged: int,
        consensus: list[dict],
        cc: Any,
    ) -> tuple[str, float]:
        """Compute verdict and score from flags, consensus, and cross-check.

        Semantics: no flag => trustworthy (clean); consensus => real anomaly;
        methods flag but disagree => needs review.
        """
        if total_flagged == 0:
            return "pass", 0.8
        if consensus:
            verdict = "pass" if cc.score >= 0.5 else "review"
            return verdict, max(0.5, float(cc.score))
        return "review", 0.3

    @staticmethod
    def _diagnose_validation(
        verdict: str,
        score: float,
        cc: Any,
        consensus: list[dict],
        total_flagged: int,
    ) -> dict[str, Any]:
        """Build the validation report dict."""
        return {
            "name": "diagnose",
            "verdict": verdict,
            "score": round(score, 4),
            "detail": {
                "cross_check": cc.detail,
                "n_consensus": len(consensus),
                "total_flagged": total_flagged,
            },
            "notes": [f"verdict derived from {total_flagged} flags / {len(consensus)} consensus"],
        }

    def _detect_zscore(self, df: pd.DataFrame) -> list[AnomalyResult]:
        """Z-Score based anomaly detection (>3 std from mean)."""
        results: list[AnomalyResult] = []
        numeric_cols = df.select_dtypes(include=[np.number]).columns

        for col in numeric_cols:
            col_data = df[col].dropna()
            if len(col_data) < 4:
                continue

            mean = col_data.mean()
            std = col_data.std()
            if std == 0:
                continue

            z_scores = np.abs((col_data - mean) / std)
            outliers = col_data[z_scores > 3]

            for idx, val in outliers.items():
                z = z_scores[idx]
                results.append(
                    AnomalyResult(
                        metric=col,
                        value=float(val),
                        expected=float(mean),
                        deviation=float(z),
                        severity="critical" if z > 5 else "high" if z > 4 else "medium",
                        method="zscore",
                        dimension=str(df.loc[idx].get("base", "")),
                        date=str(df.loc[idx].get("date", df.loc[idx].get("month", ""))),
                    )
                )

        return results

    def _detect_isolation_forest(self, df: pd.DataFrame) -> list[AnomalyResult]:
        """Isolation Forest anomaly detection."""
        from sklearn.ensemble import IsolationForest

        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        if len(numeric_cols) < 1:
            return []

        X = df[numeric_cols].fillna(0)
        model = IsolationForest(contamination=0.05, random_state=42)
        preds = model.fit_predict(X)

        results: list[AnomalyResult] = []
        outlier_indices = np.where(preds == -1)[0]

        for idx in outlier_indices:
            row = df.iloc[idx]
            score = model.score_samples(X.iloc[idx : idx + 1])[0]
            results.append(
                AnomalyResult(
                    metric="ensemble",
                    value=float(score),
                    expected=0.0,
                    deviation=float(abs(score)),
                    severity="medium",
                    method="isolation_forest",
                    dimension=str(row.get("base", "")),
                    date=str(row.get("date", row.get("month", ""))),
                )
            )

        return results

    def _detect_rules(self, df: pd.DataFrame) -> list[AnomalyResult]:
        """Business rule-based anomaly detection."""
        results: list[AnomalyResult] = []

        for rule in self._rules:
            try:
                matches = df.query(rule["condition"])
                for idx, row in matches.iterrows():  # noqa: B007
                    results.append(
                        AnomalyResult(
                            metric=rule["condition"].split()[0],
                            value=float(row.get(rule["condition"].split()[0], 0)),
                            expected=0,
                            deviation=0,
                            severity=rule["severity"],
                            method="rule",
                            rule_name=rule["name"],
                            dimension=str(row.get("base", "")),
                            date=str(row.get("date", row.get("month", ""))),
                            detail=f"Rule '{rule['name']}' triggered: {rule['condition']}",
                        )
                    )
            except Exception as _exc:
                logger.warning("Rule evaluation failed: %s", rule["condition"])

        return results
