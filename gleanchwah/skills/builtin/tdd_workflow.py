"""tdd_workflow - Test-Driven Development workflow skill.

Ported and adapted from obra/superpowers (TDD core skill).

Provides structured TDD workflow: write failing test → implement →
refactor → verify, with test scaffolding generation and cycle tracking.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "tdd_workflow",
    "description": "Test-Driven Development workflow: red-green-refactor cycle with test scaffolding",
    "category": "development",
    "version": "1.0.0",
    "source": "adapted from obra/superpowers TDD skill",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Execute a TDD workflow step.

    Args:
      - action (str): "scaffold" | "red" | "green" | "refactor" | "cycle" | "template" (required)
      - module_path (str): Path to the module being tested
      - test_path (str): Path to write test file
      - function_name (str): Target function to test
      - class_name (str): Target class to test
      - test_cases (list[dict]): Test cases: [{"name": "...", "inputs": [...], "expected": ...}]
      - code (str): Implementation code for "green" phase

    Returns:
        TDD workflow guidance or generated test code.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: scaffold | red | green | refactor | cycle | template"

    logger = context.get("logger")
    if logger:
        logger.info("tdd_workflow: action=%s", action)

    if action == "scaffold":
        return _scaffold_tests(args)
    elif action == "red":
        return _red_phase(args)
    elif action == "green":
        return _green_phase(args)
    elif action == "refactor":
        return _refactor_phase(args)
    elif action == "cycle":
        return _full_cycle(args)
    elif action == "template":
        return _get_template(args)
    else:
        return f"❌ Unknown action: {action}"


def _scaffold_tests(args: dict) -> str:
    """Generate test scaffolding from module analysis."""
    module_path = args.get("module_path", "").strip()
    if not module_path:
        return "❌ module_path is required for scaffolding."

    path = Path(module_path)
    if not path.exists():
        return f"❌ Module not found: {module_path}"

    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except Exception as e:
        return f"❌ Could not parse module: {e}"

    functions: list[dict[str, Any]] = []
    classes: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            params = [arg.arg for arg in node.args.args if arg.arg != "self"]
            functions.append({"name": node.name, "params": params, "line": node.lineno})
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            methods = []
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and not item.name.startswith("_"):
                    params = [arg.arg for arg in item.args.args if arg.arg != "self"]
                    methods.append({"name": item.name, "params": params})
            classes.append({"name": node.name, "methods": methods})

    # Generate test code
    module_name = path.stem
    lines = [
        f'"""Tests for {module_name}."""',
        "",
        "import pytest",
        f"from {module_name} import *",
        "",
    ]

    for func in functions:
        lines.append(f"# ── Tests for {func['name']}() ──")
        lines.append("")
        lines.append(f"def test_{func['name']}_basic():")
        lines.append(f'    """Test basic functionality of {func["name"]}."""')
        param_str = ", ".join("None" for _ in func["params"])
        lines.append(f"    # result = {func['name']}({param_str})")
        lines.append("    # assert result is not None")
        lines.append("    pytest.skip('Not implemented yet — RED phase')")
        lines.append("")

        lines.append(f"def test_{func['name']}_edge_case():")
        lines.append(f'    """Test edge cases for {func["name"]}."""')
        lines.append("    pytest.skip('Not implemented yet — RED phase')")
        lines.append("")

    for cls in classes:
        lines.append(f"# ── Tests for {cls['name']} ──")
        lines.append("")
        lines.append(f"class Test{cls['name']}:")
        lines.append(f'    """Test suite for {cls["name"]}."""')
        lines.append("")
        lines.append("    def setup_method(self):")
        lines.append('        """Setup test fixture."""')
        lines.append(f"        # self.instance = {cls['name']}()")
        lines.append("        pass")
        lines.append("")

        for method in cls["methods"]:
            lines.append(f"    def test_{method['name']}(self):")
            param_str = ", ".join("None" for _ in method["params"])
            lines.append(f"        # result = self.instance.{method['name']}({param_str})")
            lines.append("        # assert result is not None")
            lines.append("        pytest.skip('Not implemented yet — RED phase')")
            lines.append("")

    lines.append(
        f"# Total: {len(functions)} function tests + {sum(len(c['methods']) for c in classes)} method tests"
    )

    return "\n".join(lines)


def _red_phase(args: dict) -> str:
    """Guide writing failing tests (RED phase)."""
    function_name = args.get("function_name", "")
    test_cases = args.get("test_cases", [])

    lines = [
        "# 🔴 RED Phase — Write Failing Tests",
        "",
        "## Goal",
        f"Write tests for `{function_name}` that **will fail** because the function isn't implemented yet.",
        "",
        "## Test Cases",
        "",
    ]

    if test_cases:
        for i, tc in enumerate(test_cases, 1):
            name = tc.get("name", f"case_{i}")
            inputs = tc.get("inputs", [])
            expected = tc.get("expected", "")
            lines.append(f"### Case {i}: {name}")
            lines.append("```python")
            lines.append(f"def test_{function_name}_{name}():")
            if isinstance(inputs, list) and inputs:
                input_str = ", ".join(repr(v) for v in inputs)
                lines.append(f"    result = {function_name}({input_str})")
            else:
                lines.append(f"    result = {function_name}()")
            lines.append(f"    assert result == {repr(expected)}")
            lines.append("```")
            lines.append("")
    else:
        lines.extend(
            [
                "No test cases provided. Write tests following this pattern:",
                "",
                "```python",
                f"def test_{function_name}_happy_path():",
                "    # Arrange — set up test data",
                "    # Act — call the function",
                f"    result = {function_name}(input_data)",
                "    # Assert — verify the result",
                "    assert result == expected_value",
                "",
                f"def test_{function_name}_edge_case():",
                "    # Test with empty/None/negative inputs",
                f"    result = {function_name}(None)",
                "    assert result is not None  # or raises expected exception",
                "",
                f"def test_{function_name}_error_handling():",
                "    with pytest.raises(ValueError):",
                f"        {function_name}(invalid_input)",
                "```",
                "",
            ]
        )

    lines.extend(
        [
            "## Checklist",
            "- [ ] Tests are written before implementation",
            "- [ ] All tests FAIL (function not yet implemented)",
            "- [ ] Test names are descriptive",
            "- [ ] Edge cases are covered",
            "",
            "→ Next: Use `action=green` to write the minimal implementation.",
        ]
    )
    return "\n".join(lines)


def _green_phase(args: dict) -> str:
    """Guide minimal implementation (GREEN phase)."""
    function_name = args.get("function_name", "")
    code = args.get("code", "")

    lines = [
        "# 🟢 GREEN Phase — Minimal Implementation",
        "",
        "## Goal",
        f"Write the **simplest code** that makes all tests for `{function_name}` pass.",
        "",
        "## Principles",
        "- Write only enough code to pass the tests",
        "- Don't add features not tested for",
        "- Hardcode values if needed — optimize later",
        "",
    ]

    if code:
        lines.extend(["## Your Implementation", "", "```python", code, "```", ""])

    lines.extend(
        [
            "## Checklist",
            "- [ ] All previously failing tests now PASS",
            "- [ ] No new tests are broken",
            "- [ ] Code is minimal — no premature optimization",
            "",
            "→ Next: Use `action=refactor` to improve code quality.",
        ]
    )
    return "\n".join(lines)


def _refactor_phase(args: dict) -> str:
    """Guide refactoring (REFACTOR phase)."""
    code = args.get("code", "")

    lines = [
        "# 🔵 REFACTOR Phase — Improve Without Breaking",
        "",
        "## Goal",
        "Improve code structure and readability while keeping all tests green.",
        "",
        "## Common Refactoring Patterns",
        "",
        "| Pattern | When to Use |",
        "|---------|-------------|",
        "| Extract Function | Function too long, repeated logic |",
        "| Rename Variable | Names don't express intent |",
        "| Simplify Conditional | Nested if/else chains |",
        "| Replace Magic Number | Hardcoded values |",
        "| Extract Class | Class doing too many things |",
        "| Remove Dead Code | Unused variables/functions |",
        "",
        "## Checklist",
        "- [ ] Tests still pass after each change",
        "- [ ] No new functionality added",
        "- [ ] Code is more readable than before",
        "- [ ] No duplication introduced",
        "",
        "⚠️ **Run tests after EVERY small change.** If a test fails, undo and try again.",
        "",
        "→ Next: Use `action=red` to start the next TDD cycle for a new feature.",
    ]

    if code:
        lines.extend(["", "## Code to Refactor", "", "```python", code, "```"])

    return "\n".join(lines)


def _full_cycle(args: dict) -> str:
    """Guide a complete TDD cycle."""
    function_name = args.get("function_name", "target_function")
    test_cases = args.get("test_cases", [])

    lines = [
        "# 🔄 Full TDD Cycle",
        "",
        f"## Target: `{function_name}`",
        "",
        "```",
        "  ┌─────────────────────────────────────────┐",
        "  │                                         │",
        "  │  1. 🔴 RED    ──→  Write failing test    │",
        "  │       ↓                                 │",
        "  │  2. 🟢 GREEN  ──→  Make it pass          │",
        "  │       ↓                                 │",
        "  │  3. 🔵 REFACTOR ──→  Improve the code    │",
        "  │       ↓                                 │",
        "  │  4. 🔁 REPEAT ──→  Next test/feature     │",
        "  │                                         │",
        "  └─────────────────────────────────────────┘",
        "```",
        "",
    ]

    # Inline the red phase
    red_guide = _red_phase({"function_name": function_name, "test_cases": test_cases})
    lines.append(red_guide)
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## Phase Summary")
    lines.append("")
    lines.append("| Phase | Action | Status |")
    lines.append("|-------|--------|--------|")
    lines.append(f"| 🔴 RED | Write failing test for `{function_name}` | ⏳ Pending |")
    lines.append(f"| 🟢 GREEN | Implement `{function_name}` to pass test | ⏳ Pending |")
    lines.append(f"| 🔵 REFACTOR | Clean up `{function_name}` implementation | ⏳ Pending |")
    lines.append("| 🔁 REPEAT | Move to next function | ⏳ Pending |")

    return "\n".join(lines)


def _get_template(args: dict) -> str:
    """Return a TDD test template."""
    template_type = args.get("template_type", "function")

    if template_type == "class":
        return '''"""Test suite template for a class."""
import pytest
from target_module import TargetClass


class TestTargetClass:
    """Tests for TargetClass."""

    @pytest.fixture
    def instance(self):
        """Create a fresh instance for each test."""
        return TargetClass()

    def test_init(self, instance):
        """Test initialization."""
        assert instance is not None

    def test_method_happy_path(self, instance):
        """Test normal operation."""
        result = instance.method(valid_input)
        assert result == expected_output

    def test_method_edge_case(self, instance):
        """Test edge cases."""
        result = instance.method(edge_input)
        assert result is not None

    def test_method_raises_on_invalid(self, instance):
        """Test error handling."""
        with pytest.raises(ValueError):
            instance.method(invalid_input)
'''

    return '''"""Test template for a function."""
import pytest
from target_module import target_function


def test_target_function_happy_path():
    """Test normal operation."""
    result = target_function(valid_input)
    assert result == expected_output


def test_target_function_empty_input():
    """Test with empty input."""
    result = target_function("")
    assert result is not None


def test_target_function_none_input():
    """Test with None input."""
    with pytest.raises((TypeError, ValueError)):
        target_function(None)


def test_target_function_negative():
    """Test with negative values."""
    result = target_function(-1)
    assert result is not None


@pytest.mark.parametrize("input_val,expected", [
    ("case1", "result1"),
    ("case2", "result2"),
    ("case3", "result3"),
])
def test_target_function_parametrized(input_val, expected):
    """Parametrized test cases."""
    assert target_function(input_val) == expected
'''
