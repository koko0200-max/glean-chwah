"""Cross-check: agreement between independent methods on the same finding."""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

import numpy as np

from .base import ValidationReport, ValidationVerdict, _clamp


def _keys(findings: list[dict[str, Any]], key: str | None) -> set[Hashable]:
    out: set[Hashable] = set()
    for f in findings:
        if key is not None:
            if key in f:
                out.add(f[key])
        else:
            out.add(tuple(sorted((k, str(v)) for k, v in f.items())))
    return out


def cross_check(
    methods: dict[str, list[dict[str, Any]]],
    key: str | None = None,
    min_agreement: float = 0.5,
) -> ValidationReport:
    """Measure how consistently multiple methods flag the same candidates.

    ``methods`` maps method_name -> list of finding dicts.  Pairwise Jaccard
    agreement is averaged; the verdict passes when the consensus candidate set
    is agreed upon by a fraction >= ``min_agreement`` of the methods.
    """
    names = list(methods)
    sets = [_keys(methods[n], key) for n in names]
    total = len(names)
    pairwise = []
    for i in range(total):
        for j in range(i + 1, total):
            a, b = sets[i], sets[j]
            union = len(a | b)
            jac = len(a & b) / union if union else 1.0
            pairwise.append(jac)
    mean_agree = float(np.mean(pairwise)) if pairwise else 1.0

    # consensus set: candidates appearing in >= ceil(min_agreement * total) methods
    from collections import Counter

    counter: Counter = Counter()
    for s in sets:
        for item in s:
            counter[item] += 1
    need = max(1, int(np.ceil(min_agreement * total)))
    consensus = {k for k, v in counter.items() if v >= need}

    score = _clamp(mean_agree)
    verdict = (
        ValidationVerdict.PASS
        if mean_agree >= min_agreement and consensus
        else ValidationVerdict.REVIEW
        if mean_agree >= 0.3
        else ValidationVerdict.REJECT
    )
    return ValidationReport(
        name="cross_check",
        verdict=verdict,
        score=score,
        detail={
            "mean_agreement": round(mean_agree, 3),
            "consensus_size": len(consensus),
            "consensus": [str(c) for c in consensus],
            "n_methods": total,
        },
        notes=[f"mean pairwise agreement {mean_agree:.2f} across {total} methods"],
    )
