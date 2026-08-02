"""Robustness: bootstrap / resampling stability of a finding."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Any

import numpy as np

from .base import ValidationReport, ValidationVerdict, _clamp


def _hashable(key: Any) -> str:
    try:
        s = str(key)
        return hashlib.md5(s.encode(), usedforsecurity=False).hexdigest()[:8]
    except Exception as _exc:
        return "na"


def bootstrap_stability(
    data: Any,
    func: Callable[[Any], Any],
    extract: Callable[[Any], Any],
    n_boot: int = 200,
    seed: int = 0,
    min_stability: float = 0.7,
) -> ValidationReport:
    """Resample ``data`` with replacement, rerun ``func``, compare ``extract``.

    ``extract`` returns the key finding (e.g. top candidate) from each result.
    The stability score is the fraction of bootstrap replicates whose top
    finding matches the full-sample top finding.
    """
    rng = np.random.default_rng(seed)
    arr = np.asarray(data, dtype=object) if not isinstance(data, np.ndarray) else data
    base = func(data)
    base_key = _hashable(extract(base))
    hits = 0
    total = 0
    if arr.ndim == 1:
        np.arange(len(arr))
        for _ in range(n_boot):
            samp = arr[rng.integers(0, len(arr), len(arr))]
            try:
                res = func(samp.tolist() if hasattr(data, "tolist") else samp)
                if _hashable(extract(res)) == base_key:
                    hits += 1
            except Exception as _exc:
                pass
            total += 1
    else:
        for _ in range(n_boot):
            samp = arr[rng.integers(0, len(arr), len(arr))]
            try:
                res = func(samp)
                if _hashable(extract(res)) == base_key:
                    hits += 1
            except Exception as _exc:
                pass
            total += 1
    stability = hits / total if total else 0.0
    score = _clamp(stability)
    verdict = (
        ValidationVerdict.PASS
        if stability >= min_stability
        else ValidationVerdict.REVIEW
        if stability >= 0.4
        else ValidationVerdict.REJECT
    )
    return ValidationReport(
        name="robustness",
        verdict=verdict,
        score=score,
        detail={"stability": round(stability, 3), "n_boot": n_boot, "base_finding": str(base_key)},
        notes=[f"top finding reproduced in {hits}/{total} bootstrap samples"],
    )
