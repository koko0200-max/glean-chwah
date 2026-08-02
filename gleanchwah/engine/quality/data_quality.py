"""DataQualityChecker — automated data quality monitoring.

Checks completeness, consistency, timeliness, and validity of tabular data.
Generates quality scores and reports.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class QualityIssue:
    """A single data quality issue."""

    category: str  # completeness | consistency | timeliness | validity
    description: str
    severity: str  # critical | high | medium | low
    score_impact: int  # points to deduct
    affected_rows: int = 0
    detail: str = ""


@dataclass
class QualityReport:
    """Full data quality assessment report."""

    score: float  # 0–100
    total_issues: int
    issues: list[QualityIssue] = field(default_factory=list)
    checked_at: str = ""
    table_name: str = ""
    row_count: int = 0
    column_count: int = 0


class DataQualityChecker:
    """Automated data quality monitoring.

    Typical usage::

        checker = DataQualityChecker()
        report = checker.run_check(df)
        if report.score < 80:
            send_alert(f"Data quality warning: {report.total_issues} issues")
    """

    def __init__(self, rules: list[dict] | None = None) -> None:
        self._custom_rules = rules or []

    def run_check(
        self,
        df: pd.DataFrame,
        table_name: str = "unknown",
        required_cols: list[str] | None = None,
    ) -> QualityReport:
        """Run all quality checks on a DataFrame.

        Args:
            df: DataFrame to check.
            table_name: Name for the report.
            required_cols: Columns that must exist and be non-null.

        Returns:
            A ``QualityReport`` with score and issues.
        """
        issues: list[QualityIssue] = []
        score = 100

        # 1. Completeness
        comp_issues = self._check_completeness(df, required_cols or [])
        issues.extend(comp_issues)
        score -= len(comp_issues) * 5

        # 2. Consistency
        cons_issues = self._check_consistency(df)
        issues.extend(cons_issues)
        score -= len(cons_issues) * 5

        # 3. Timeliness
        time_issues = self._check_timeliness(df)
        issues.extend(time_issues)
        score -= len(time_issues) * 10

        # 4. Validity
        val_issues = self._check_validity(df)
        issues.extend(val_issues)
        score -= len(val_issues) * 5

        # 5. Custom rules
        for rule in self._custom_rules:
            try:
                col = rule.get("column", "")
                if col in df.columns:
                    violation = df.query(rule["condition"])
                    if len(violation) > 0:
                        issues.append(
                            QualityIssue(
                                category="validity",
                                description=rule.get("description", f"Rule: {rule['condition']}"),
                                severity=rule.get("severity", "medium"),
                                score_impact=rule.get("impact", 5),
                                affected_rows=len(violation),
                            )
                        )
                        score -= rule.get("impact", 5)
            except Exception as _exc:
                logger.warning("Custom rule check failed: %s", rule)

        score = max(score, 0)

        return QualityReport(
            score=score,
            total_issues=len(issues),
            issues=issues,
            checked_at=datetime.now().isoformat(),
            table_name=table_name,
            row_count=len(df),
            column_count=len(df.columns),
        )

    def _check_completeness(
        self,
        df: pd.DataFrame,
        required_cols: list[str],
    ) -> list[QualityIssue]:
        """Check for missing values."""
        issues = []
        for col in required_cols:
            if col not in df.columns:
                issues.append(
                    QualityIssue(
                        category="completeness",
                        description=f"Required column '{col}' is missing",
                        severity="critical",
                        score_impact=15,
                    )
                )
                continue
            null_count = df[col].isna().sum()
            if null_count > 0:
                issues.append(
                    QualityIssue(
                        category="completeness",
                        description=f"Column '{col}' has {null_count} null values",
                        severity="high" if null_count > len(df) * 0.1 else "medium",
                        score_impact=10 if null_count > len(df) * 0.1 else 5,
                        affected_rows=null_count,
                    )
                )

        # General null percentage
        total_cells = len(df) * len(df.columns)
        null_cells = df.isna().sum().sum()
        if total_cells > 0 and null_cells / total_cells > 0.05:
            issues.append(
                QualityIssue(
                    category="completeness",
                    description=f"Overall null rate: {null_cells / total_cells:.1%}",
                    severity="medium",
                    score_impact=5,
                    affected_rows=null_cells,
                )
            )

        return issues

    def _check_consistency(self, df: pd.DataFrame) -> list[QualityIssue]:
        """Check for data consistency issues."""
        issues = []
        dupes = df.duplicated().sum()
        if dupes > 0:
            issues.append(
                QualityIssue(
                    category="consistency",
                    description=f"Found {dupes} duplicate rows",
                    severity="medium",
                    score_impact=5,
                    affected_rows=dupes,
                )
            )

        return issues

    def _check_timeliness(self, df: pd.DataFrame) -> list[QualityIssue]:
        """Check data timeliness."""
        issues = []
        date_cols = [c for c in df.columns if "date" in c.lower() or "time" in c.lower()]

        for col in date_cols[:2]:
            try:
                dates = pd.to_datetime(df[col], errors="coerce")
                max_date = dates.max()
                if pd.isna(max_date):
                    continue
                days_old = (datetime.now() - pd.Timestamp(max_date).to_pydatetime()).days
                if days_old > 7:
                    issues.append(
                        QualityIssue(
                            category="timeliness",
                            description=f"Data is {days_old} days old (max date: {max_date.date()})",
                            severity="critical" if days_old > 30 else "high",
                            score_impact=15 if days_old > 30 else 10,
                        )
                    )
            except Exception as _exc:
                logger.debug("Non-critical error in data_quality", exc_info=True)

        return issues

    def _check_validity(self, df: pd.DataFrame) -> list[QualityIssue]:
        """Check for value validity issues."""
        issues = []
        for col in df.columns:
            if pd.api.types.is_numeric_dtype(df[col]):
                # Negative values when only positive expected
                neg = (df[col] < 0).sum()
                if neg > 0:
                    issues.append(
                        QualityIssue(
                            category="validity",
                            description=f"Column '{col}' has {neg} negative values",
                            severity="medium",
                            score_impact=5,
                            affected_rows=neg,
                        )
                    )
                # Infinity values
                inf = df[col].isin([float("inf"), float("-inf")]).sum()
                if inf > 0:
                    issues.append(
                        QualityIssue(
                            category="validity",
                            description=f"Column '{col}' has {inf} infinity values",
                            severity="high",
                            score_impact=10,
                            affected_rows=inf,
                        )
                    )

        return issues
