"""
Build pipeline integration — embed React UI build artifacts into Python package.

Workflow:
    1. ``npm run build`` in desktop/ui/ → produces ui/dist/
    2. This module copies ui/dist/ into the installed Python package
    3. Desktop server serves the embedded UI via FastAPI static files

Usage:
    npm run build:ui   # Build React app
    python -m gleanchwah.scripts.embed_ui   # Copy dist into package
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DESKTOP_UI = PROJECT_ROOT / "desktop" / "ui"
DIST_SRC = DESKTOP_UI / "dist"
DIST_DST = PROJECT_ROOT / "gleanchwah" / "ui_dist"


def embed() -> None:
    """Copy ui/dist/ into gleanchwah/ui_dist/ for packaging."""
    if not DIST_SRC.is_dir():
        logger.warning(
            "UI dist not found at %s — run 'npm run build' in desktop/ui/ first", DIST_SRC
        )
        return

    if DIST_DST.exists():
        shutil.rmtree(DIST_DST)

    shutil.copytree(DIST_SRC, DIST_DST)
    logger.debug("Embedded UI build: %d files → %s", len(list(DIST_DST.rglob("*"))), DIST_DST)

    # Touch __init__.py so it's importable
    (DIST_DST / "__init__.py").touch()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    embed()
