"""PyInstaller entry point for the self-contained GleanChwah desktop API server.

Bundled by ``tools/build_desktop_runtime.py`` into a single executable so the
desktop app ships without requiring an external Python interpreter on the user's
machine. It imports the FastAPI app factory and launches uvicorn on the port
supplied via the ``GLEANCHWAH_API_PORT`` environment variable (with fallback to
``API_PORT`` for backward compatibility).
"""
from __future__ import annotations

import os

from desktop.server.api import run


def _env(name: str, default: str) -> str:
    """Read env var, preferring ``GLEANCHWAH_*`` and falling back to the short name."""
    val = os.environ.get(name)
    if val is None and name.startswith("GLEANCHWAH_"):
        val = os.environ.get(name[11:])
    return val if val is not None else default


def main() -> None:
    host = _env("GLEANCHWAH_API_HOST", "127.0.0.1")
    port = int(_env("GLEANCHWAH_API_PORT", "8765"))
    run(host=host, port=port)


if __name__ == "__main__":
    main()
