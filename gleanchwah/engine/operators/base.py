"""Operator matrix — unified protocol for analytical operators.

Every diagnostic (anomaly detection, forecasting, contribution analysis, …)
is expressed as an *operator*: a pure function that consumes a DataFrame (or
numpy arrays) plus parameters and returns a structured :class:`OperatorResult`.

Operators are registered in a central :data:`OPERATORS` registry so the
validator layer and the navigator can discover, dispatch, and cross-check them
without hard-coded imports.  This is the spine of P2 (算子矩阵).
"""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

__all__ = [
    "OperatorKind",
    "OperatorSpec",
    "OperatorResult",
    "register_operator",
    "get_operator",
    "list_operators",
    "run_operator",
    "OPERATORS",
]


class OperatorKind(StrEnum):
    """Taxonomy of analytical operators (mirrors the masterplan §11.2)."""

    DECOMPOSITION = "decomposition"
    TIME_SERIES = "time_series"
    STATISTICAL = "statistical"
    ML = "ml"
    CAUSAL = "causal"
    SELECTION = "selection"


@dataclass
class OperatorSpec:
    """Metadata describing an operator's contract."""

    name: str
    kind: OperatorKind
    description: str
    inputs: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    optional_deps: list[str] = field(default_factory=list)
    deterministic: bool = True


@dataclass
class OperatorResult:
    """Structured output of an operator run.

    ``findings`` is a list of records (one per detected candidate / effect),
    ``metrics`` holds scalar diagnostics, and ``meta`` carries provenance such
    as the confidence level or the model used.
    """

    operator: str
    kind: str
    findings: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "operator": self.operator,
            "kind": self.kind,
            "findings": self.findings,
            "metrics": self.metrics,
            "meta": self.meta,
            "warnings": self.warnings,
        }


# name -> (spec, callable)
OPERATORS: dict[str, tuple[OperatorSpec, Callable[..., OperatorResult]]] = {}


def register_operator(
    name: str,
    kind: OperatorKind,
    description: str,
    *,
    inputs: list[str] | None = None,
    params: dict[str, Any] | None = None,
    optional_deps: list[str] | None = None,
    deterministic: bool = True,
) -> Callable[[Callable[..., OperatorResult]], Callable[..., OperatorResult]]:
    """Decorator registering an operator under ``name``."""

    def deco(fn: Callable[..., OperatorResult]) -> Callable[..., OperatorResult]:
        sig = inspect.signature(fn)
        if "df" in sig.parameters:
            effective_inputs = inputs or ["df"]
        else:
            effective_inputs = inputs or list(sig.parameters)
        OPERATORS[name] = (
            OperatorSpec(
                name=name,
                kind=kind,
                description=description,
                inputs=effective_inputs,
                params=params or {},
                optional_deps=optional_deps or [],
                deterministic=deterministic,
            ),
            fn,
        )
        return fn

    return deco


def get_operator(name: str) -> tuple[OperatorSpec, Callable[..., OperatorResult]]:
    if name not in OPERATORS:
        raise KeyError(f"Unknown operator: {name!r}. Known: {sorted(OPERATORS)}")
    return OPERATORS[name]


def list_operators(kind: OperatorKind | None = None) -> list[str]:
    """Return operator names, optionally filtered by :class:`OperatorKind`."""
    if kind is None:
        return sorted(OPERATORS)
    return sorted(n for n, (s, _) in OPERATORS.items() if s.kind == kind)


@functools.cache
def _check_dep(dep: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(dep) is not None


def _ensure_deps(spec: OperatorSpec) -> None:
    missing = [d for d in spec.optional_deps if not _check_dep(d)]
    if missing:
        raise ImportError(f"Operator {spec.name!r} requires optional dependencies: {missing}")


def run_operator(name: str, **kwargs: Any) -> OperatorResult:
    """Dispatch ``name`` with ``kwargs`` and return its :class:`OperatorResult`."""
    spec, fn = get_operator(name)
    _ensure_deps(spec)
    return fn(**kwargs)
