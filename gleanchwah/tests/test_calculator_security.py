"""Regression tests for the calculator skill's safe-eval sandbox.

The calculator evaluates user-supplied math via an AST allow-list. A prior
bug let `().__class__.__bases__[0].__subclasses__()` escape the sandbox to
RCE because attribute access was never rejected. These tests lock that down.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

_CALC = Path(__file__).resolve().parents[1] / "skills" / "builtin" / "calculator.py"


def _load():
    spec = importlib.util.spec_from_file_location("calc_security_probe", _CALC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_legit_math_still_works():
    calc = _load()
    assert calc._safe_eval("sqrt(144) + 2*pi").startswith("18.28")


def test_dunder_attribute_chain_is_rejected():
    calc = _load()
    dangerous = "().__class__.__bases__[0].__subclasses__()"
    try:
        calc._safe_eval(dangerous)
    except ValueError:
        return
    raise AssertionError("dunder-attribute RCE chain was NOT rejected")


def test_arbitrary_attribute_access_is_rejected():
    calc = _load()
    try:
        calc._safe_eval("open('/etc/passwd').read()")
    except ValueError:
        return
    raise AssertionError("attribute access was NOT rejected")


def test_unknown_name_is_rejected():
    calc = _load()
    try:
        calc._safe_eval("__import__('os')")
    except ValueError:
        return
    raise AssertionError("unknown/dunder name was NOT rejected")
