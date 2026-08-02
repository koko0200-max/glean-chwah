"""BusinessRulesEngine — configurable business rule engine.

Evaluates user-defined rules against data and generates alerts
or actions when conditions are met.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class Rule:
    """A single business rule with condition and action."""

    name: str
    description: str = ""
    condition: str = ""  # pandas query expression
    severity: str = "warning"
    action: str = "alert"  # alert | flag | block
    enabled: bool = True
    category: str = "general"


class BusinessRulesEngine:
    """Configurable business rule engine for data quality and monitoring.

    Supports both pandas query expressions and custom Python callables.
    """

    def __init__(self) -> None:
        self._rules: dict[str, Rule] = {}
        self._callbacks: dict[str, list[Callable]] = {}

    def add_rule(self, rule: Rule) -> None:
        self._rules[rule.name] = rule
        logger.debug("Rule added: %s (%s)", rule.name, rule.severity)

    def add_callback(self, rule_name: str, callback: Callable) -> None:
        self._callbacks.setdefault(rule_name, []).append(callback)

    def evaluate(self, df: pd.DataFrame) -> list[dict[str, Any]]:
        """Evaluate all enabled rules against a DataFrame."""
        results = []
        for rule in self._rules.values():
            if not rule.enabled or not rule.condition:
                continue
            try:
                matches = df.query(rule.condition)
                if len(matches) > 0:
                    alert = {
                        "rule": rule.name,
                        "severity": rule.severity,
                        "matched_rows": len(matches),
                        "condition": rule.condition,
                    }
                    results.append(alert)
                    for cb in self._callbacks.get(rule.name, []):
                        cb(alert)
            except Exception as e:
                logger.warning("Rule '%s' evaluation failed: %s", rule.name, e)
        return results
