"""Enterprise analysis engine — OLAP, forecasting, anomaly detection, data quality.

Imports are lazy so that lightweight consumers (e.g. ``SQLGenerator``) do
not pay the cost of heavy dependencies such as pandas/matplotlib unless the
specific submodule is actually used.  Previously the package imported
``aggregator`` / ``forecasting`` / ``anomaly`` at module load, dragging
pandas into any ``import gleanchwah.engine`` call.
"""

from __future__ import annotations

import importlib
from typing import Any

# name -> module that defines it (loaded on first attribute access)
_LAZY_IMPORTS: dict[str, str] = {
    "DataCube": "gleanchwah.engine.olap",
    "Aggregator": "gleanchwah.engine.olap.aggregator",
    "TrendForecaster": "gleanchwah.engine.forecasting",
    "SeasonalityAnalyzer": "gleanchwah.engine.forecasting.seasonality",
    "AnomalyDetector": "gleanchwah.engine.anomaly",
    "BusinessRulesEngine": "gleanchwah.engine.anomaly.rules",
    "DataQualityChecker": "gleanchwah.engine.quality.data_quality",
    "format_quality_report": "gleanchwah.engine.quality.report",
    "SQLGenerator": "gleanchwah.engine.sql_gen",
    "ReportGenerator": "gleanchwah.engine.report_generator",
    # P2.1 operator matrix
    "run_operator": "gleanchwah.engine.operators",
    "list_operators": "gleanchwah.engine.operators",
    "get_operator": "gleanchwah.engine.operators",
    "OPERATORS": "gleanchwah.engine.operators",
    # P2.2 validation layer
    "bh_fdr": "gleanchwah.engine.validator",
    "cross_check": "gleanchwah.engine.validator",
    "bootstrap_stability": "gleanchwah.engine.validator",
    "baseline_lift": "gleanchwah.engine.validator",
    "aggregate_reports": "gleanchwah.engine.validator",
    "ValidationReport": "gleanchwah.engine.validator",
    "ValidationVerdict": "gleanchwah.engine.validator",
    # P3.1 navigator
    "select_playbook": "gleanchwah.engine.navigator",
    "get_playbook": "gleanchwah.engine.navigator",
    "list_playbooks": "gleanchwah.engine.navigator",
    "Playbook": "gleanchwah.engine.navigator",
    "TodoGraph": "gleanchwah.engine.navigator",
    # P3.2 narrator
    "Insight": "gleanchwah.engine.narrator",
    "Claim": "gleanchwah.engine.narrator",
    "Evidence": "gleanchwah.engine.narrator",
    "Recommendation": "gleanchwah.engine.narrator",
    "assemble_from_diagnosis": "gleanchwah.engine.narrator",
    "assemble_from_contribution": "gleanchwah.engine.narrator",
    "parse_plan": "gleanchwah.engine.narrator",
    # P3.3 memory
    "MemoryStore": "gleanchwah.engine.memory",
    "AnalysisThread": "gleanchwah.engine.memory",
    "promote_insight": "gleanchwah.engine.memory",
    "summarize_learnings": "gleanchwah.engine.memory",
}

__all__ = list(_LAZY_IMPORTS) + ["ChartGenerator"]


def __getattr__(name: str) -> Any:
    if name in _LAZY_IMPORTS:
        module = importlib.import_module(_LAZY_IMPORTS[name])
        return getattr(module, name)
    if name == "ChartGenerator":
        # matplotlib is a heavy optional dependency — only import on demand.
        try:
            from gleanchwah.engine.visualization import ChartGenerator

            return ChartGenerator
        except ImportError:
            return None
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(__all__)
