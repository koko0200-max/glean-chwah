"""Narrator: convert engine outputs into validated, narratable insights (P3.2)."""

from .assembler import assemble_from_contribution, assemble_from_diagnosis
from .contract import Claim, Evidence, Insight, Recommendation
from .parser import insights_to_report, narrate_insight, parse_plan

__all__ = [
    "Insight",
    "Claim",
    "Evidence",
    "Recommendation",
    "assemble_from_diagnosis",
    "assemble_from_contribution",
    "parse_plan",
    "narrate_insight",
    "insights_to_report",
]
