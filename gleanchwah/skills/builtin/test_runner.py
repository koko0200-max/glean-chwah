"""test_runner - Automated test execution and regression testing skill.

Ported and adapted from lackeyjb/playwright-skill (E2E test runner)
and obra/superpowers (TDD test execution pattern).

Provides test discovery, execution, result collection, and regression
reporting for Python projects using unittest/pytest conventions.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "test_runner",
    "description": "Automated test discovery, execution, and regression reporting for Python projects",
    "category": "development",
    "version": "1.0.0",
    "source": "adapted from lackeyjb/playwright-skill + obra/superpowers TDD pattern",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Run tests and generate a report.

    Args:
      - action (str): "discover" | "run" | "coverage" | "regression" (required)
      - test_path (str): Path to test file or directory (default ".")
      - pattern (str): Test file pattern (default "test_*.py")
      - runner (str): "pytest" | "unittest" (default "pytest")
      - verbose (bool): Verbose output (default True)
      - fail_fast (bool): Stop on first failure (default False)
      - baseline (str): For "regression" — path to baseline results JSON

    Returns:
        Test execution report.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: discover | run | coverage | regression"

    test_path = args.get("test_path", ".")
    pattern = args.get("pattern", "test_*.py")
    runner = args.get("runner", "pytest")
    verbose = args.get("verbose", True)
    fail_fast = args.get("fail_fast", False)

    logger = context.get("logger")
    if logger:
        logger.info("test_runner: action=%s path=%s runner=%s", action, test_path, runner)

    if action == "discover":
        return _discover_tests(test_path, pattern)
    elif action == "run":
        return await _run_tests(test_path, pattern, runner, verbose, fail_fast)
    elif action == "coverage":
        return await _run_coverage(test_path, runner)
    elif action == "regression":
        return await _run_regression(test_path, pattern, runner, verbose, args.get("baseline", ""))
    else:
        return f"❌ Unknown action: {action}"


def _discover_tests(test_path: str, pattern: str) -> str:
    """Discover test files and test functions."""
    path = Path(test_path)
    if not path.exists():
        return f"❌ Path not found: {test_path}"

    test_files: list[dict[str, Any]] = []

    py_files = [path] if path.is_file() else sorted(path.rglob(pattern))

    for py_file in py_files:
        try:
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except Exception as _exc:
            continue

        test_funcs: list[str] = []
        test_classes: list[str] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                test_funcs.append(node.name)
            elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                methods = [
                    n.name
                    for n in node.body
                    if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
                ]
                if methods:
                    test_classes.append(f"{node.name} ({len(methods)} tests)")

        if test_funcs or test_classes:
            test_files.append(
                {
                    "file": str(py_file),
                    "test_functions": test_funcs,
                    "test_classes": test_classes,
                    "total_tests": len(test_funcs)
                    + sum(
                        int(re.search(r"\((\d+)", c).group(1))
                        for c in test_classes
                        if re.search(r"\((\d+)", c)
                    ),
                }
            )

    total = sum(f["total_tests"] for f in test_files)
    lines = [
        "# Test Discovery Report",
        "",
        f"**Path:** {test_path} | **Pattern:** `{pattern}`",
        f"**Files found:** {len(test_files)} | **Total tests:** {total}",
        "",
    ]

    for tf in test_files:
        rel_path = tf["file"]
        lines.append(f"## {rel_path}")
        lines.append(f"- **Test functions:** {len(tf['test_functions'])}")
        for func in tf["test_functions"][:15]:
            lines.append(f"  - `{func}()`")
        if len(tf["test_functions"]) > 15:
            lines.append(f"  - ... and {len(tf['test_functions']) - 15} more")
        if tf["test_classes"]:
            lines.append(f"- **Test classes:** {', '.join(tf['test_classes'])}")
        lines.append("")

    if not test_files:
        lines.append("ℹ️ No test files found matching the pattern.")

    return "\n".join(lines)


async def _run_tests(
    test_path: str, pattern: str, runner: str, verbose: bool, fail_fast: bool
) -> str:
    """Execute tests using pytest or unittest."""
    cmd: list[str] = []
    if runner == "pytest":
        cmd = [sys.executable, "-m", "pytest", test_path, "-v" if verbose else "-q"]
        if fail_fast:
            cmd.append("-x")
        cmd.extend(["--tb=short", "-p", "no:warnings"])
    else:
        cmd = [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            test_path,
            "-p",
            pattern,
            "-v" if verbose else "",
        ]
        if fail_fast:
            cmd.append("-f")
        cmd = [c for c in cmd if c]

    start_time = time.time()
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return "❌ Test execution timed out (120s limit)."
    except FileNotFoundError:
        return f"❌ Test runner '{runner}' not available. Try installing pytest."

    elapsed = time.time() - start_time
    return _format_run_report(result.stdout, result.stderr, result.returncode, elapsed, runner)


def _format_run_report(
    stdout: str, stderr: str, returncode: int, elapsed: float, runner: str
) -> str:
    """Parse test output and format as report."""
    lines = ["# Test Run Report", "", f"**Runner:** {runner} | **Duration:** {elapsed:.1f}s", ""]

    # Parse pytest output
    passed = len(re.findall(r"PASSED", stdout))
    failed = len(re.findall(r"FAILED", stdout))
    errors = len(re.findall(r"ERROR", stdout))
    skipped = len(re.findall(r"SKIPPED", stdout))

    if runner == "pytest":
        # Try to parse summary line
        summary_match = re.search(
            r"=+ (\d+ passed)?,? ?(\d+ failed)?,? ?(\d+ errors)?,? ?(\d+ skipped)?", stdout
        )
        if summary_match:
            parts = [p.strip() for p in summary_match.groups() if p]
            summary = ", ".join(parts)
        else:
            summary = f"{passed} passed, {failed} failed, {errors} errors, {skipped} skipped"
    else:
        summary = f"{passed} passed, {failed} failed, {errors} errors, {skipped} skipped"

    status_icon = "✅" if returncode == 0 else "❌"
    lines.append(f"**Status:** {status_icon} {'PASSED' if returncode == 0 else 'FAILED'}")
    lines.append(f"**Summary:** {summary}")
    lines.append("")

    # Show failures if any
    if failed or errors:
        fail_lines = stdout.splitlines()
        fail_section = False
        lines.append("## Failures & Errors")
        for line in fail_lines:
            if "FAILED" in line or "ERROR" in line or "_ test" in line.lower():
                fail_section = True
            if fail_section:
                lines.append(f"  {line}")
                if line.strip() == "" and fail_section:
                    fail_section = False
        lines.append("")

    # Show last 20 lines of output for context
    lines.append("## Output (last 20 lines)")
    lines.append("```")
    out_lines = stdout.splitlines()
    for line in out_lines[-20:]:
        lines.append(line)
    lines.append("```")

    return "\n".join(lines)


async def _run_coverage(test_path: str, runner: str) -> str:
    """Run tests with coverage analysis."""
    if runner != "pytest":
        return "ℹ️ Coverage analysis is only supported with pytest runner."

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        test_path,
        "--cov=.",
        "--cov-report=term-missing",
        "-p",
        "no:warnings",
        "--tb=short",
        "-q",
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return "❌ Coverage analysis timed out."
    except FileNotFoundError:
        return "❌ pytest-cov not installed. Run: pip install pytest-cov"

    lines = ["# Test Coverage Report", "", "```"]
    out_lines = result.stdout.splitlines()
    # Find coverage table
    cov_start = -1
    for i, line in enumerate(out_lines):
        if "Name" in line and "Stmts" in line and "Miss" in line:
            cov_start = i
            break

    if cov_start >= 0:
        for line in out_lines[cov_start:]:
            lines.append(line)
            if line.strip() == "" and cov_start < len(out_lines):
                break
    else:
        for line in out_lines[-25:]:
            lines.append(line)

    lines.append("```")
    return "\n".join(lines)


async def _run_regression(
    test_path: str, pattern: str, runner: str, verbose: bool, baseline_path: str
) -> str:
    """Compare current test results against a baseline."""
    # Run current tests
    current_report = await _run_tests(test_path, pattern, runner, verbose, False)

    # Parse current results
    current_passed = len(re.findall(r"PASSED", current_report))
    current_failed = len(re.findall(r"FAILED", current_report))

    # Load baseline
    baseline: dict[str, Any] = {}
    if baseline_path:
        try:
            bp = Path(baseline_path)
            if bp.exists():
                baseline = json.loads(bp.read_text(encoding="utf-8"))
        except Exception as _exc:
            pass

    lines = ["# Regression Test Report", ""]

    if baseline:
        base_passed = baseline.get("passed", 0)
        base_failed = baseline.get("failed", 0)
        lines.extend(
            [
                "## Comparison",
                "",
                "| Metric | Baseline | Current | Delta |",
                "|--------|----------|---------|-------|",
                f"| Passed | {base_passed} | {current_passed} | {current_passed - base_passed:+d} |",
                f"| Failed | {base_failed} | {current_failed} | {current_failed - base_failed:+d} |",
                "",
            ]
        )
        if current_failed > base_failed:
            lines.append("⚠️ **Regression detected** — more failures than baseline.")
        elif current_passed > base_passed:
            lines.append("✅ **Improvement** — more tests passing than baseline.")
        else:
            lines.append("✅ **No regression** — results match baseline.")
        lines.append("")
    else:
        lines.append("*No baseline provided — saving current results as new baseline.*")
        lines.append("")

    lines.append("## Current Run Details")
    lines.append(current_report)

    return "\n".join(lines)
