"""Matplotlib CJK font auto-configuration.

Called once at module import to register the best available Chinese
font on the current platform.  Eliminates the 68 ``UserWarning:
Glyph missing from current font`` warnings in pytest.

Priority order (first found wins):

    Windows:   Microsoft YaHei → SimHei → Microsoft JhengHei → KaiTi → SimSun
    macOS:     PingFang SC → Heiti SC → Apple LiGothic → Songti SC
    Linux:     Noto Sans CJK SC → WenQuanYi Micro Hei → Source Han Sans SC
"""

from __future__ import annotations

import logging
import platform

import matplotlib
import matplotlib.font_manager as _fm
import matplotlib.pyplot as plt

logger = logging.getLogger(__name__)

matplotlib.use("Agg")  # must be before pyplot

_SYSTEM = platform.system()

# ── Font priority per platform ─────────────────────────────────────────────

_FONT_CANDIDATES: dict[str, list[str]] = {
    "Windows": [
        "Microsoft YaHei",
        "SimHei",
        "Microsoft JhengHei",
        "KaiTi",
        "SimSun",
        "FangSong",
        "STXihei",
        "Source Han Serif SC",
    ],
    "Darwin": [
        "PingFang SC",
        "Heiti SC",
        "Apple LiGothic",
        "Songti SC",
        "STHeiti",
        "Source Han Sans SC",
    ],
    "Linux": [
        "Noto Sans CJK SC",
        "WenQuanYi Micro Hei",
        "WenQuanYi Zen Hei",
        "Source Han Sans SC",
        "Noto Sans SC",
        "HarmonyHeiTi",  # HarmonyOS
    ],
}


def reset() -> None:
    """Re-detect font (for testing after font installation)."""
    global _FONT
    _FONT = _detect_font()


def _detect_font() -> str | None:
    """Return the first installed CJK font name, or None."""
    installed = {f.name for f in _fm.fontManager.ttflist}
    candidates = _FONT_CANDIDATES.get(_SYSTEM, [])
    for name in candidates:
        if name in installed:
            return name
    return None


# ── Apply ──────────────────────────────────────────────────────────────────

_FONT = _detect_font()

if _FONT:
    plt.rcParams["font.family"] = ["sans-serif"]
    plt.rcParams["font.sans-serif"] = [_FONT] + plt.rcParams.get("font.sans-serif", [])
    plt.rcParams["axes.unicode_minus"] = False
    logger.debug("CJK font: %s", _FONT)
else:
    logger.debug("No CJK font detected — charts with Chinese text may render as tofu")
