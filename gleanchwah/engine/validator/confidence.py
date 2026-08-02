"""Confidence aggregation: combine multiple validation reports into one score."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .base import ValidationReport, ValidationVerdict, _clamp

_WEIGHTS = {
    ValidationVerdict.PASS: 1.0,
    ValidationVerdict.REVIEW: 0.5,
    ValidationVerdict.REJECT: 0.0,
}


def aggregate_reports(
    reports: Sequence[ValidationReport],
    weights: dict[str, float] | None = None,
) -> ValidationReport:
    """Fuse several validation reports into a single confidence assessment.

    The aggregated score is the weighted mean of per-report scores where the
    weight is the report's verdict weight (or ``weights`` overrides by name).
    The final verdict is REJECT if any report rejects and the score is low,
    REVIEW if mixed, otherwise PASS.
    """
    reports = list(reports)
    if not reports:
        return ValidationReport(
            name="confidence",
            verdict=ValidationVerdict.REJECT,
            score=0.0,
            detail={"n": 0},
            notes=["no reports to aggregate"],
        )
    scores = []
    wsum = 0.0
    any_reject = False
    any_pass = False
    for r in reports:
        w = (weights or {}).get(r.name, _WEIGHTS[r.verdict])
        scores.append(r.score * w)
        wsum += w
        if r.verdict == ValidationVerdict.REJECT:
            any_reject = True
        if r.verdict == ValidationVerdict.PASS:
            any_pass = True
    agg = float(np.sum(scores) / wsum) if wsum else 0.0
    agg = _clamp(agg)
    if any_reject and agg < 0.5:
        verdict = ValidationVerdict.REJECT
    elif any_pass and agg >= 0.6:
        verdict = ValidationVerdict.PASS
    else:
        verdict = ValidationVerdict.REVIEW
    return ValidationReport(
        name="confidence",
        verdict=verdict,
        score=agg,
        detail={"per_report": {r.name: round(r.score, 3) for r in reports}, "n": len(reports)},
        notes=[f"aggregated {len(reports)} checks; mean confidence {agg:.2f}"],
    )
