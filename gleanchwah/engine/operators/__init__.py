"""Operator matrix: a unified registry of analytical operators (P2.1).

Importing this package registers every built-in operator.  Dispatch via
:func:`run_operator` or enumerate with :func:`list_operators`.
"""

from . import (
    causal,  # noqa: F401
    decomposition,  # noqa: F401  (registers decomposition ops)
    ml,  # noqa: F401
    selection,  # noqa: F401
    statistical,  # noqa: F401
    timeseries,  # noqa: F401
)
from .base import (
    OPERATORS,
    OperatorKind,
    OperatorResult,
    OperatorSpec,
    get_operator,
    list_operators,
    register_operator,
    run_operator,
)

__all__ = [
    "OPERATORS",
    "OperatorKind",
    "OperatorResult",
    "OperatorSpec",
    "get_operator",
    "list_operators",
    "register_operator",
    "run_operator",
]
