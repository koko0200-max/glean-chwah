"""Regression tests for lazy engine package imports (§5.1 lazy import).

Importing ``gleanchwah.engine`` must not eagerly pull pandas-heavy modules
such as ``aggregator``.  Only the specific submodule accessed should load.

These run in a *subprocess* so the package is imported for the first time
inside that process — an in-process test would be polluted by other test
modules that already imported ``aggregator``.
"""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _run(code: str) -> str:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    ).stdout


def test_engine_lazy_import_isolated():
    code = (
        "import sys; import gleanchwah.engine as eng; "
        "print('AGG', 'gleanchwah.engine.olap.aggregator' in sys.modules); "
        "SQLGen = eng.SQLGenerator; "
        "print('SQL', 'gleanchwah.engine.sql_gen' in sys.modules); "
        "print('AGG2', 'gleanchwah.engine.olap.aggregator' in sys.modules)"
    )
    lines = _run(code).strip().splitlines()
    assert lines[0] == "AGG False", "importing engine pulled in aggregator eagerly"
    assert lines[1] == "SQL True", "accessing SQLGenerator did not load sql_gen"
    assert lines[2] == "AGG2 False", "accessing SQLGenerator pulled in aggregator"


def test_unknown_attribute_raises():
    import pytest

    import gleanchwah.engine as eng

    with pytest.raises(AttributeError):
        _ = eng.DoesNotExist
