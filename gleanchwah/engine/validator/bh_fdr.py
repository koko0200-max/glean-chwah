"""Benjamini-Hochberg false-discovery-rate control over many hypotheses."""

from __future__ import annotations

import numpy as np

from .base import ValidationReport, ValidationVerdict, _clamp


def bh_fdr(
    p_values: list[float],
    alpha: float = 0.05,
    labels: list[str] | None = None,
) -> ValidationReport:
    """Apply BH-FDR to a batch of p-values.

    Returns which hypotheses survive at FDR ``alpha`` and a confidence score
    equal to the fraction of rejected (significant) hypotheses that remain
    significant after correction, capped by a monotonicity penalty.
    """
    p = np.asarray(p_values, dtype=float)
    m = len(p)
    order = np.argsort(p)
    ranked = p[order]
    thresholds = np.arange(1, m + 1) / m * alpha
    significant = ranked <= thresholds
    # enforce monotonic step-up
    if significant.any():
        last = np.max(np.where(significant)[0])
        significant[last + 1 :] = False
    else:
        last = -1
    keep = np.zeros(m, dtype=bool)
    keep[order[: last + 1]] = True
    n_sig = int(keep.sum())
    labels = labels or [str(i) for i in range(m)]
    rejected = [labels[i] for i in range(m) if keep[i]]
    # confidence: blend fraction significant with how strongly they beat threshold
    n_sig / m if m else 0.0
    margin = 0.0
    if n_sig:
        margins = ranked[:n_sig] / thresholds[:n_sig]
        margin = float(np.clip(1 - margins.mean(), 0, 1))
    score = _clamp(0.4 + 0.6 * (1 - margin)) if n_sig else 0.1
    verdict = (
        ValidationVerdict.PASS
        if n_sig and margin < 0.5
        else ValidationVerdict.REVIEW
        if n_sig
        else ValidationVerdict.REJECT
    )
    return ValidationReport(
        name="bh_fdr",
        verdict=verdict,
        score=score,
        detail={"n_hypotheses": m, "n_significant": n_sig, "significant": rejected, "alpha": alpha},
        notes=[f"{n_sig}/{m} hypotheses significant at FDR={alpha}"],
    )
