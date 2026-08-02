"""Outer self-evolution loop — L0 read-only foraging package.

This package implements the *outer* loop's lowest-risk stage: foraging
open-source projects for reusable engineering patterns without modifying
the running system. See ``oss_adapter`` and ``runner``.
"""

from gleanchwah.learning.forage.oss_adapter import (
    CANDIDATE_PATTERN_HINTS,
    GiteeAdapter,
    OSSAdapter,
    OSSItem,
)
from gleanchwah.learning.forage.runner import ForageResult, run_forage

__all__ = [
    "CANDIDATE_PATTERN_HINTS",
    "ForageResult",
    "GiteeAdapter",
    "OSSAdapter",
    "OSSItem",
    "run_forage",
]
