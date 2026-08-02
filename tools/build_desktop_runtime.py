"""Build a self-contained GleanChwah desktop API server executable with PyInstaller.

The resulting artifact (``desktop/dist_runtime/gleanchwah-server[.exe]``) is
packaged into the Electron installer via ``electron-builder.yml`` extraResources,
so end users never need to install Python themselves.

Optimizations over the original:
    - Hidden imports are auto-discovered from installed packages (not hardcoded)
    - UPX compression is supported (``--upx``) for smaller artifacts
    - Build exclusions are more comprehensive (tests, docs, dev tools)
    - A build summary is printed after completion

Usage:
    python tools/build_desktop_runtime.py                # onefile (default)
    python tools/build_desktop_runtime.py --onedir        # folder build
    python tools/build_desktop_runtime.py --upx /path/to/upx  # UPX compression
    python tools/build_desktop_runtime.py --no-upx        # disable UPX (if on PATH)
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BOOT = REPO_ROOT / "tools" / "freeze_boot.py"
DIST_DIR = REPO_ROOT / "desktop" / "dist_runtime"
WORK_DIR = REPO_ROOT / "desktop" / "build_runtime"

# ── Hidden imports ──────────────────────────────────────────────────────────
# Core modules that may only be reached via dynamic import.
# These are always included; additional ones are auto-discovered below.
_BASE_HIDDEN_IMPORTS = [
    "fastapi", "uvicorn", "starlette", "pydantic", "pydantic_settings",
    "sqlalchemy", "aiosqlite", "jinja2", "dotenv", "cryptography",
    "jieba", "jose", "multipart", "sse_starlette", "tenacity",
    "structlog", "rich", "websockets", "yaml", "dateutil",
    "prometheus_client", "opentelemetry",
]

# ── Auto-discovery ──────────────────────────────────────────────────────────

def _discover_hidden_imports() -> list[str]:
    """Auto-discover additional hidden imports from installed packages.

    Scans the project's own ``gleanchwah`` package for submodule names
    that might be dynamically imported, and checks for common optional
    dependencies that are frequently loaded via ``importlib.import_module``.
    """
    discovered: list[str] = []

    # 1. Scan gleanchwah subpackages for modules reachable via dynamic import
    import importlib
    import pkgutil

    try:
        import gleanchwah
        for _importer, modname, _ispkg in pkgutil.walk_packages(
            gleanchwah.__path__, prefix="gleanchwah.",
        ):
            # Skip tests and private modules
            if "tests" in modname or "._" in modname:
                continue
            discovered.append(modname)
    except ImportError:
        pass

    # 2. Check for common optional dependencies
    optional_deps = [
        "matplotlib", "pandas", "numpy", "PIL", "Pillow",
        "openpyxl", "python-docx", "python-pptx",
        "bs4", "beautifulsoup4", "requests", "httpx",
        "chromadb", "sentence_transformers",
    ]
    for dep in optional_deps:
        try:
            importlib.import_module(dep.replace("-", "_").split(".")[0])
            discovered.append(dep.replace("-", "_").split(".")[0])
        except ImportError:
            pass

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for mod in discovered:
        if mod not in seen:
            seen.add(mod)
            unique.append(mod)

    return unique


# ── Exclusions ──────────────────────────────────────────────────────────────

_EXCLUDE_MODULES = [
    # Test suites must never ship in production
    "gleanchwah.tests",
    "pytest", "unittest",
    # Development tools
    "mypy", "ruff", "black", "isort", "flake8",
    # Documentation tools
    "sphinx", "mkdocs",
    # IDE-specific
    "IPython", "jupyter", "notebook",
    # Heavy scientific/ML libs not needed for desktop API server.
    # NOTE: numpy and pandas are NOT in this list — they are hard
    # dependencies of gleanchwah.engine.anomaly. Earlier versions of this
    # list excluded them, which made the frozen runtime crash on startup
    # with `ModuleNotFoundError: No module named 'numpy'`.
    "sklearn", "scipy", "matplotlib",
    "plotly", "skimage", "PIL", "Pillow", "torch", "tensorflow",
    "chromadb", "sentence_transformers", "tiktoken",
    "statsmodels", "patsy", "narwhals",
]

COLLECT_ALL = []
COLLECT_SUBMODULES = ["gleanchwah", "desktop"]
COLLECT_DATA = ["jieba"]


# ── Build ───────────────────────────────────────────────────────────────────

def build(
    onefile: bool = True,
    upx_dir: str | None = None,
    no_upx: bool = False,
) -> int:
    """Build the self-contained desktop runtime.

    Args:
        onefile: If True, produce a single-file executable.  If False,
            produce a folder build (faster cold start, larger artifact).
        upx_dir: Path to the UPX directory.  If provided, UPX compression
            is enabled with binaries from this path.
        no_upx: If True, explicitly disable UPX even if available on PATH.
    """
    import PyInstaller.__main__ as pyi

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    # Combine base + auto-discovered hidden imports
    discovered = _discover_hidden_imports()
    hidden_imports = list(dict.fromkeys(_BASE_HIDDEN_IMPORTS + discovered))  # dedup, preserve order

    args = [
        str(BOOT),
        "--name", "gleanchwah-server",
        "--paths", str(REPO_ROOT),
        "--noconfirm",
        "--clean",
        "--log-level", "INFO",
        "--distpath", str(DIST_DIR),
        "--workpath", str(WORK_DIR),
    ]

    for mod in hidden_imports:
        args += ["--hidden-import", mod]
    for pkg in COLLECT_ALL:
        args += ["--collect-all", pkg]
    for pkg in COLLECT_SUBMODULES:
        args += ["--collect-submodules", pkg]
    for pkg in COLLECT_DATA:
        args += ["--collect-data", pkg]

    for mod in _EXCLUDE_MODULES:
        args += ["--exclude-module", mod]

    # ── Bundle the built frontend UI ────────────────────────────────────────
    # PyInstaller's --onefile runtime needs explicit --add-data to ship the
    # compiled UI (desktop/ui/dist/ → gleanchwah/ui_dist inside the bundle).
    # Without this, api.py cannot find _UI_DIR and the Electron window loads
    # FastAPI's default 404 JSON instead of the React UI (see also
    # docs/FROZEN_RUNTIME.md).
    _sep = os.pathsep  # ';' on Windows, ':' on macOS/Linux
    _ui_dist_candidates = [
        REPO_ROOT / "desktop" / "ui" / "dist",
        REPO_ROOT / "gleanchwah" / "ui_dist",
    ]
    _ui_added = False
    for _ui_src in _ui_dist_candidates:
        if _ui_src.is_dir() and (_ui_src / "index.html").exists():
            args += ["--add-data", f"{_ui_src}{_sep}gleanchwah/ui_dist"]
            print(f"  [+] Bundling UI from {_ui_src} → gleanchwah/ui_dist")
            _ui_added = True
            break
    if not _ui_added:
        print(
            "  [!] No built UI found at desktop/ui/dist or gleanchwah/ui_dist.\n"
            "      Run `cd desktop/ui && npm run build` first, or the desktop\n"
            "      app will show FastAPI's default 404 JSON page."
        )

    # Hide the console window on Windows/macOS — Electron captures logs via stdio pipe.
    args += ["--noconsole"]
    args += ["--onefile"] if onefile else ["--onedir"]

    # UPX compression
    if no_upx:
        args += ["--noupx"]
    elif upx_dir:
        args += ["--upx-dir", upx_dir]

    # ── Print build configuration ─────────────────────────────────────
    print("=" * 60)
    print("[build_desktop_runtime] Configuration")
    print(f"  Mode:        {'onefile' if onefile else 'onedir'}")
    print(f"  UPX:         {'disabled' if no_upx else (upx_dir or 'auto')}")
    print(f"  Hidden imports: {len(hidden_imports)} ({len(discovered)} auto-discovered)")
    print(f"  Excluded:    {len(_EXCLUDE_MODULES)} modules")
    print(f"  Output:      {DIST_DIR}")
    print("=" * 60)

    pyi.run(args)

    # ── Print build summary ───────────────────────────────────────────
    print()
    print("=" * 60)
    print("[build_desktop_runtime] Build Summary")
    print(f"  Output directory: {DIST_DIR}")

    # List output artifacts
    if DIST_DIR.exists():
        for item in sorted(DIST_DIR.iterdir()):
            size = item.stat().st_size if item.is_file() else 0
            if size > 0:
                size_str = _format_size(size)
                print(f"  - {item.name} ({size_str})")
            else:
                print(f"  - {item.name}/ (directory)")
    print("=" * 60)

    return 0


def _format_size(size_bytes: int) -> str:
    """Format byte size as human-readable string."""
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Build self-contained GleanChwah desktop runtime",
    )
    ap.add_argument(
        "--onedir",
        action="store_true",
        help="Folder build instead of single-file (faster cold start, larger artifact)",
    )
    ap.add_argument(
        "--upx",
        metavar="DIR",
        default=None,
        help="Path to UPX directory for binary compression",
    )
    ap.add_argument(
        "--no-upx",
        action="store_true",
        help="Disable UPX compression even if available on PATH",
    )
    ns = ap.parse_args()
    sys.exit(
        build(
            onefile=not ns.onedir,
            upx_dir=ns.upx,
            no_upx=ns.no_upx,
        )
    )
