
"""A sample module."""

import os
from pathlib import Path


class Calculator:
    """Simple calculator."""

    def add(self, a: int, b: int) -> int:
        return a + b

    def sum_list(self, items: list[int]) -> int:
        total = 0
        for item in items:
            total = self.add(total, item)
        return total


def main() -> None:
    calc = Calculator()
    result = calc.sum_list([1, 2, 3])
    print(result)
