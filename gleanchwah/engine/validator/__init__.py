"""Validation layer (P2.2): turn raw operator outputs into trustworthy verdicts."""

from .base import ValidationReport, ValidationVerdict
from .baseline import baseline_lift
from .bh_fdr import bh_fdr
from .confidence import aggregate_reports
from .cross_check import cross_check
from .robustness import bootstrap_stability

__all__ = [
    "ValidationReport",
    "ValidationVerdict",
    "bh_fdr",
    "cross_check",
    "bootstrap_stability",
    "baseline_lift",
    "aggregate_reports",
]
