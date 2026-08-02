"""Catch hardcoded version strings that drift away from ``gleanchwah.__version__``.

Whenever the package version is bumped, leftover ``0.9.x`` literals in code or
docstrings cause misleading output, failing tests, and release gate confusion.
This test scans the source tree for stale literals.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from gleanchwah import __version__

# Make the project importable when pytest is invoked from the project root.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


# Files where hardcoded version literals are expected/acceptable.
_ALLOWLIST: set[str] = {
    # The single source of truth.
    "gleanchwah/__init__.py",
    # Changelog/roadmap contain historical version headings.
    "CHANGELOG.md",
    "ROADMAP.md",
    # Release gate comments describe v0.9.0 -> v0.9.1 real evaluation.
    "scripts/release_gate.py",
    # Docs and generated assets are allowed to mention specific versions.
    "docs/openapi.json",
    "docs/api.md",
    "docs/INTERNAL_TESTING.md",
    "docs-site/index.md",
    "docs-site/guide/desktop-ui.md",
    "docs-site/community/contributor-growth.md",
    "mkdocs.yml",
    # Jupyter notebooks are excluded from lint and not runtime code.
    # Frozen skill descriptions are historical artifacts.
    "gleanchwah/skills/crystallized/forage_20260727T005120Z/forage-wechat-openai-symphony-24-000-star-ai.md",
    "gleanchwah/learning/forage/README.md",
}


def _source_files() -> list[Path]:
    """Collect Python source files under gleanchwah/ and desktop/server/."""
    files: list[Path] = []
    for base in ("gleanchwah", "desktop/server"):
        for fp in (_PROJECT_ROOT / base).rglob("*.py"):
            if "__pycache__" in fp.parts:
                continue
            rel = fp.relative_to(_PROJECT_ROOT).as_posix()
            if rel in _ALLOWLIST or rel == "gleanchwah/tests/test_version_no_drift.py":
                continue
            files.append(fp)
    return files


# Match package-version literals in the 0.9.x line (e.g. "0.9.1", '0.9.2').
# Skill/plugin versions like "0.1.0" are intentionally ignored.
_PACKAGE_VERSION_RE = re.compile(r"['\"](0\.9\.\d+)['\"]")


def test_no_stale_version_literals():
    """Source files must not contain hardcoded literals of an *older* package version."""
    stale: list[tuple[str, int, str]] = []
    for fp in _source_files():
        text = fp.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in _PACKAGE_VERSION_RE.finditer(line):
                literal = match.group(1)
                if literal != __version__:
                    stale.append((fp.relative_to(_PROJECT_ROOT).as_posix(), lineno, line.strip()))
                    break
    assert not stale, "Hardcoded package version literals drifted from __version__:\n" + "\n".join(
        f"  {path}:{lineno}: {line}" for path, lineno, line in stale
    )


def test_api_module_uses_package_version():
    """``gleanchwah/api.py`` must not define its own ``__version__``."""
    api_py = _PROJECT_ROOT / "gleanchwah" / "api.py"
    text = api_py.read_text(encoding="utf-8")
    assert "__version__ = " not in text, "gleanchwah/api.py defines a local __version__"
    assert "from gleanchwah import __version__" in text


def test_desktop_auto_updater_uses_package_version():
    """``AutoUpdater`` default version must come from the package version."""
    updater_py = _PROJECT_ROOT / "gleanchwah" / "desktop" / "auto_updater.py"
    text = updater_py.read_text(encoding="utf-8")
    assert "from gleanchwah import __version__" in text
    assert "current_version: str = __version__" in text


def test_openapi_json_version_matches_package():
    """``docs/openapi.json`` must be regenerated whenever the package version changes."""
    import json

    openapi_path = _PROJECT_ROOT / "docs" / "openapi.json"
    assert openapi_path.exists(), "docs/openapi.json missing"
    data = json.loads(openapi_path.read_text(encoding="utf-8"))
    openapi_version = data.get("info", {}).get("version")
    assert openapi_version == __version__, (
        f"docs/openapi.json version={openapi_version!r} != package={__version__!r}; "
        "regenerate with: python -c 'from desktop.server.api import app; import json; "
        'json.dump(app.openapi(), open("docs/openapi.json", "w"), ensure_ascii=False, indent=2)"\'"'
    )
