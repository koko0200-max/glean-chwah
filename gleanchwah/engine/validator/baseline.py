"""Baseline comparison: does the method beat a naive benchmark meaningfully?"""

from __future__ import annotations

from .base import ValidationReport, ValidationVerdict, _clamp


def baseline_lift(
    method_score: float,
    baseline_score: float,
    higher_is_better: bool = True,
    min_lift: float = 0.05,
) -> ValidationReport:
    """Compare a candidate method against a naive baseline.

    ``score`` is an error metric (lower-is-better) or accuracy (higher-is-better).
    Lift is relative improvement; verdict passes when lift >= ``min_lift`` and
    the baseline is actually beaten.
    """
    if baseline_score == 0:
        beats = method_score != 0
        lift = 1.0 if beats else 0.0
    elif higher_is_better:
        lift = (method_score - baseline_score) / abs(baseline_score)
        beats = method_score > baseline_score
    else:
        lift = (baseline_score - method_score) / abs(baseline_score)
        beats = method_score < baseline_score

    score = _clamp(abs(lift) * 5) if beats else 0.1
    verdict = (
        ValidationVerdict.PASS
        if beats and lift >= min_lift
        else ValidationVerdict.REVIEW
        if beats
        else ValidationVerdict.REJECT
    )
    return ValidationReport(
        name="baseline_lift",
        verdict=verdict,
        score=score,
        detail={
            "method_score": method_score,
            "baseline_score": baseline_score,
            "lift": round(float(lift), 4),
            "beats_baseline": bool(beats),
        },
        notes=[f"relative lift {lift:+.2%} vs baseline"],
    )
