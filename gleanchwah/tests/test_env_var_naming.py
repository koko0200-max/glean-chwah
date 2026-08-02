"""Regression tests for environment variable naming consistency.

All GleanChwah-specific environment variables should use the ``GLEANCHWAH_``
prefix in production code. The ``_env_get`` helper in ``gleanchwah.config``
provides fallback to the old short names for backward compatibility, so callers
should never read the short names directly.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from gleanchwah.config import _env_get

_DEPRECATED_NAMES = {
    # ports / hosts
    "API_PORT",
    "API_HOST",
    # LLM keys (legacy)
    "LLM_API_KEY",
    "LLM_PROVIDER",
    "LLM_MODEL",
    "LLM_BASE_URL",
    "DEEPSEEK_API_KEY",
    "DEEPSEEK_MODEL",
    "DEEPSEEK_BASE_URL",
    # MinerU
    "MINERU_MODE",
    "MINERU_ENDPOINT",
    "MINERU_BIN",
    # Observability
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "LANGFUSE_HOST",
    "PHOENIX_COLLECTOR_ENDPOINT",
    # Chaos / misc
    "CHAOS_MODE",
    # Old brand names
    "ZHIZHOU_LLM_PROVIDER",
    "ZHIZHOU_LLM_MODEL",
}

# Match direct reads of a deprecated env var name.
# os.environ[...] assignments are excluded with a negative lookahead so that
# code exporting/shadowing an old name is not flagged as a read.
_READ_PATTERNS = [
    pat
    for name in _DEPRECATED_NAMES
    for pat in (
        rf'os\.environ\.get\(["\']{re.escape(name)}["\']',
        rf'os\.getenv\(["\']{re.escape(name)}["\']',
        rf'os\.environ\[["\']{re.escape(name)}["\']\](?!\s*=)',
    )
]
_COMBINED_RE = re.compile("|".join(_READ_PATTERNS))


def _source_dirs() -> list[Path]:
    root = Path(__file__).resolve().parent.parent.parent
    return [
        root / "gleanchwah",
        root / "desktop" / "server",
        root / "tools",
        root / "scripts",
    ]


def test_no_direct_reads_of_deprecated_env_vars():
    """Production code must not read deprecated env var names directly."""
    violations: list[tuple[str, int, str]] = []
    for base in _source_dirs():
        if not base.exists():
            continue
        for fp in base.rglob("*.py"):
            if "__pycache__" in fp.parts:
                continue
            if fp.name == "test_env_var_naming.py":
                continue
            text = fp.read_text(encoding="utf-8", errors="replace")
            for m in _COMBINED_RE.finditer(text):
                line_num = text[: m.start()].count("\n") + 1
                line = text.splitlines()[line_num - 1].strip()
                violations.append((str(fp.relative_to(fp.parent.parent.parent)), line_num, line))

    if violations:
        msg = "Deprecated env vars read directly in source code:\n"
        for rel, line, content in violations:
            msg += f"  {rel}:{line}: {content}\n"
        pytest.fail(msg)


def test_env_get_prefers_prefixed_name():
    os.environ["GLEANCHWAH_TEST_X"] = "prefixed"
    os.environ["TEST_X"] = "short"
    try:
        assert _env_get("GLEANCHWAH_TEST_X", "default") == "prefixed"
    finally:
        os.environ.pop("GLEANCHWAH_TEST_X", None)
        os.environ.pop("TEST_X", None)


def test_env_get_falls_back_to_short_name():
    os.environ.pop("GLEANCHWAH_TEST_Y", None)
    os.environ["TEST_Y"] = "short"
    try:
        assert _env_get("GLEANCHWAH_TEST_Y", "default") == "short"
    finally:
        os.environ.pop("TEST_Y", None)


def test_env_get_returns_default_when_missing():
    os.environ.pop("GLEANCHWAH_TEST_Z", None)
    os.environ.pop("TEST_Z", None)
    assert _env_get("GLEANCHWAH_TEST_Z", "default") == "default"
