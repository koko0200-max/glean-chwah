"""FTS5 Chinese tokenizer — jieba (primary) + cjkchar (fallback).

Provides tokenization functions that pre-process Chinese text for FTS5:

1. ``tokenize(text)`` → space-separated tokens for FTS5 indexing
2. When jieba is installed, uses ``jieba.cut_for_search``
3. When jieba is unavailable, falls back to **cjkchar** tokenizer that
   inserts spaces between every CJK character — this makes the unicode61
   FTS5 tokenizer work correctly with Chinese text.

Without tokenization, SQLite FTS5 with ``tokenize='unicode61'`` cannot
index CJK characters at all (unicode61 only tokenizes ASCII alphanumeric
by default).
"""

from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]+")

_jieba: object | None = None
_available: bool | None = None


def reset() -> None:
    """Reset cached state (for testing / DI scenarios)."""
    global _jieba, _available
    _jieba = None
    _available = None


def _load_jieba() -> Any | None:
    global _jieba, _available
    if _available is None:
        try:
            import jieba as _j

            _jieba = _j
            _available = True
            logger.debug("jieba loaded — Chinese word-segmentation enabled")
        except ImportError:
            _jieba = None
            _available = False
            logger.debug("jieba not installed — CJK character-level fallback active")
    return _jieba


def jieba_available() -> bool:
    """Return True if jieba is installed and will be used for tokenization."""
    _load_jieba()
    return _available is True


def _cjkchar_tokenize(text: str) -> str:
    """Simple CJK character-level tokenizer.

    Splits each CJK character with a space so that FTS5 unicode61 can
    index them individually.  Non-CJK runs are kept intact.
    """
    result = []
    for ch in text:
        if _CJK_RE.match(ch):
            result.append(f" {ch} ")
        else:
            result.append(ch)
    joined = "".join(result)
    return re.sub(r"\s+", " ", joined).strip()


def tokenize(text: str) -> str:
    """Tokenize *text* for FTS5 indexing.

    Returns space-delimited tokens suitable for FTS5 content and MATCH.
    """
    if not text:
        return ""

    jieba = _load_jieba()
    if jieba is not None:
        words = jieba.cut_for_search(text)
        tokens = [w.strip() for w in words if w.strip()]
        return " ".join(tokens)

    # Fallback: CJK character-level (works with unicode61)
    return _cjkchar_tokenize(text)
