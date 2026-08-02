"""system_debugger - Systematic debugging assistant skill.

Ported and adapted from obra/superpowers (system-debugging skill).

Provides structured debugging workflow: error classification, root cause
analysis, hypothesis generation, and fix verification guidance.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "system_debugger",
    "description": "Systematic debugging: error classification, root cause analysis, hypothesis testing, fix guidance",
    "category": "development",
    "version": "1.0.0",
    "source": "adapted from obra/superpowers system-debugging skill",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Run a debugging workflow step.

    Args:
      - action (str): "analyze" | "classify" | "hypothesize" | "trace" | "fix_guide" | "checklist" (required)
      - error_message (str): The error/exception message
      - traceback_str (str): Full traceback string
      - code (str): Source code where error occurred
      - file_path (str): File where error occurred
      - context_info (dict): Additional context (inputs, state, environment)

    Returns:
        Debugging analysis or guidance.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: analyze | classify | hypothesize | trace | fix_guide | checklist"

    logger = context.get("logger")
    if logger:
        logger.info("system_debugger: action=%s", action)

    if action == "analyze":
        return _analyze_error(args)
    elif action == "classify":
        return _classify_error(args)
    elif action == "hypothesize":
        return _hypothesize(args)
    elif action == "trace":
        return _trace_execution(args)
    elif action == "fix_guide":
        return _fix_guide(args)
    elif action == "checklist":
        return _debug_checklist(args)
    else:
        return f"❌ Unknown action: {action}"


# ── Error knowledge base ───────────────────────────────────────

_ERROR_KB: dict[str, dict[str, Any]] = {
    "TypeError": {
        "category": "Type mismatch",
        "common_causes": [
            "Passing wrong type to a function",
            "None where an object was expected",
            "String vs int/float confusion",
            "Incorrect number of arguments",
        ],
        "fix_patterns": [
            "Add type checking: `isinstance(x, expected_type)`",
            "Use try/except to handle None gracefully",
            "Add explicit type conversion: `int(x)`, `str(x)`",
            "Check function signature with `inspect.signature()`",
        ],
    },
    "ValueError": {
        "category": "Invalid value",
        "common_causes": [
            "Converting invalid string to number",
            "Unexpected data format",
            "Out-of-range value",
            "Empty iterable where data expected",
        ],
        "fix_patterns": [
            "Validate input before conversion",
            "Use try/except ValueError around conversion",
            "Add bounds checking",
            "Provide default values with .get() or or operator",
        ],
    },
    "KeyError": {
        "category": "Missing key",
        "common_causes": [
            "Dictionary key doesn't exist",
            "Typo in key name",
            "Data structure changed",
            "API response format changed",
        ],
        "fix_patterns": [
            "Use dict.get(key, default) instead of dict[key]",
            "Check key existence: `if key in dict`",
            "Use collections.defaultdict",
            "Log available keys when debugging",
        ],
    },
    "AttributeError": {
        "category": "Missing attribute",
        "common_causes": [
            "None instead of object expected",
            "Misspelled attribute/method name",
            "Wrong class instantiated",
            "Module not imported or imported incorrectly",
        ],
        "fix_patterns": [
            "Add None check: `if obj is not None: obj.method()`",
            "Check spelling with dir(obj)",
            "Verify class with type(obj)",
            "Check import: `print(module.__file__)`",
        ],
    },
    "IndexError": {
        "category": "Out of bounds",
        "common_causes": [
            "Empty list/string accessed by index",
            "Off-by-one error in loop",
            "Index from variable is too large",
        ],
        "fix_patterns": [
            "Check length: `if len(lst) > index`",
            "Use try/except IndexError",
            "Use slicing instead of indexing: `lst[i:i+1]`",
            "Verify loop bounds: `range(len(lst))` not `range(len(lst)+1)`",
        ],
    },
    "ImportError": {
        "category": "Import failure",
        "common_causes": [
            "Package not installed",
            "Wrong module name",
            "Circular import",
            "Python version incompatibility",
        ],
        "fix_patterns": [
            "Install: `pip install package_name`",
            "Check: `pip list | grep package`",
            "Verify Python path: `sys.path`",
            "Refactor to avoid circular imports",
        ],
    },
    "FileNotFoundError": {
        "category": "File system",
        "common_causes": [
            "Wrong file path",
            "File not yet created",
            "Permission issue",
            "Working directory mismatch",
        ],
        "fix_patterns": [
            "Use absolute paths: `Path(__file__).parent / 'file'`",
            "Check existence: `Path(path).exists()`",
            "Verify cwd: `os.getcwd()`",
            "Create file if missing: `Path(path).touch()`",
        ],
    },
    "RecursionError": {
        "category": "Infinite recursion",
        "common_causes": [
            "Missing base case in recursive function",
            "Base case never reached",
            "Circular object references",
        ],
        "fix_patterns": [
            "Add/fix base case",
            "Use sys.setrecursionlimit() temporarily",
            "Convert to iterative approach",
            "Add depth counter as safety check",
        ],
    },
    "ConnectionError": {
        "category": "Network",
        "common_causes": [
            "Service not running",
            "Wrong host/port",
            "Firewall blocking connection",
            "DNS resolution failure",
        ],
        "fix_patterns": [
            "Check service: `ping host` or `telnet host port`",
            "Add retry with backoff",
            "Use timeout parameter",
            "Verify URL/endpoint format",
        ],
    },
    "SyntaxError": {
        "category": "Syntax",
        "common_causes": [
            "Missing colon, parenthesis, or bracket",
            "Incorrect indentation",
            "Invalid Python syntax",
            "Mixed tabs and spaces",
        ],
        "fix_patterns": [
            "Check line indicated in error message",
            "Verify indentation (use spaces, not tabs)",
            "Check for unclosed brackets",
            "Use a linter: `ruff check file.py`",
        ],
    },
}


def _analyze_error(args: dict) -> str:
    """Comprehensive error analysis combining classification and hypothesis."""
    error_msg = args.get("error_message", "")
    tb_str = args.get("traceback_str", "")
    code = args.get("code", "")

    # Extract exception type
    exc_type = ""
    if tb_str:
        match = re.search(r"(\w+Error|\w+Exception):", tb_str)
        if match:
            exc_type = match.group(1)
    if not exc_type and error_msg:
        match = re.match(r"(\w+Error|\w+Exception)", error_msg)
        if match:
            exc_type = match.group(1)

    # Get KB entry
    kb_entry = _ERROR_KB.get(exc_type, {})

    # Parse traceback frames
    frames = _parse_traceback(tb_str) if tb_str else []

    lines = [
        "# Bug Analysis Report",
        "",
        f"**Error type:** `{exc_type or 'Unknown'}`",
        f"**Error message:** {error_msg or '(not provided)'}",
        f"**Category:** {kb_entry.get('category', 'Unclassified')}",
        "",
    ]

    # Traceback analysis
    if frames:
        lines.extend(
            [
                "## Call Stack",
                "",
                "| # | File | Line | Function | Code |",
                "|---|------|------|----------|------|",
            ]
        )
        for i, frame in enumerate(frames):
            code_snip = frame.get("code", "")[:60]
            lines.append(
                f"| {i} | {frame['file']} | {frame['line']} | {frame['function']} | `{code_snip}` |"
            )
        lines.append("")

        # Last frame is where error occurred
        last = frames[-1]
        lines.append(
            f"**Error location:** `{last['file']}:{last['line']}` in `{last['function']}()`**"
        )
        lines.append("")

    # Root causes
    if kb_entry.get("common_causes"):
        lines.extend(["## Likely Root Causes", ""])
        for i, cause in enumerate(kb_entry["common_causes"], 1):
            lines.append(f"{i}. {cause}")
        lines.append("")

    # Fix suggestions
    if kb_entry.get("fix_patterns"):
        lines.extend(["## Suggested Fixes", ""])
        for i, fix in enumerate(kb_entry["fix_patterns"], 1):
            lines.append(f"{i}. {fix}")
        lines.append("")

    # Code-specific analysis
    if code:
        lines.extend(["## Code Analysis", ""])
        code_issues = _analyze_code(code, exc_type)
        if code_issues:
            for issue in code_issues:
                lines.append(f"- ⚠️ {issue}")
        else:
            lines.append("- No obvious issues detected in the provided code.")
        lines.append("")

    lines.extend(
        [
            "→ Use `action=hypothesize` to generate test hypotheses.",
            "→ Use `action=fix_guide` for step-by-step fix instructions.",
        ]
    )
    return "\n".join(lines)


def _classify_error(args: dict) -> str:
    """Classify an error and return KB entry."""
    error_msg = args.get("error_message", "")
    tb_str = args.get("traceback_str", "")

    exc_type = ""
    if tb_str:
        match = re.search(r"(\w+Error|\w+Exception):", tb_str)
        if match:
            exc_type = match.group(1)
    if not exc_type and error_msg:
        match = re.match(r"(\w+Error|\w+Exception)", error_msg)
        if match:
            exc_type = match.group(1)

    kb_entry = _ERROR_KB.get(exc_type)

    if not kb_entry:
        return f"## Error Classification\n\n**Type:** `{exc_type or 'Unknown'}`\n\nNo knowledge base entry for this error type. Use `action=analyze` for general analysis."

    lines = [
        "## Error Classification",
        "",
        f"**Exception type:** `{exc_type}`",
        f"**Category:** {kb_entry['category']}",
        "",
        "### Common Causes",
        "",
    ]
    for cause in kb_entry["common_causes"]:
        lines.append(f"- {cause}")

    lines.extend(["", "### Fix Patterns", ""])
    for fix in kb_entry["fix_patterns"]:
        lines.append(f"- {fix}")

    return "\n".join(lines)


def _hypothesize(args: dict) -> str:
    """Generate debugging hypotheses."""
    error_msg = args.get("error_message", "")
    code = args.get("code", "")
    exc_type = ""
    if error_msg:
        match = re.match(r"(\w+Error|\w+Exception)", error_msg)
        if match:
            exc_type = match.group(1)

    kb_entry = _ERROR_KB.get(exc_type, {})
    causes = kb_entry.get("common_causes", ["Unknown cause"])

    lines = [
        "# Debugging Hypotheses",
        "",
        "Rank hypotheses by likelihood. Test each one in order.",
        "",
    ]

    for i, cause in enumerate(causes, 1):
        lines.append(f"## Hypothesis {i}: {cause}")
        lines.append("")
        lines.append("**How to test:**")
        lines.append("  1. Add a print/log statement before the error line")
        lines.append("  2. Check the relevant variable's type and value")
        lines.append("  3. Verify the condition matches this hypothesis")
        lines.append("")
        lines.append("**If confirmed, fix:**")
        if kb_entry.get("fix_patterns") and i <= len(kb_entry["fix_patterns"]):
            lines.append(f"  - {kb_entry['fix_patterns'][i - 1]}")
        lines.append("")
        lines.append("**If not confirmed:** Move to next hypothesis.")
        lines.append("")

    # Code-specific hypotheses
    if code:
        code_hypotheses = _generate_code_hypotheses(code)
        if code_hypotheses:
            lines.append("## Code-Specific Hypotheses")
            for h in code_hypotheses:
                lines.append(f"- {h}")

    return "\n".join(lines)


def _trace_execution(args: dict) -> str:
    """Format and analyze a traceback."""
    tb_str = args.get("traceback_str", "")
    if not tb_str:
        return "❌ traceback_str is required for trace action."

    frames = _parse_traceback(tb_str)

    if not frames:
        return f"```\n{tb_str}\n```\n\nCould not parse traceback structure."

    lines = ["# Execution Trace", "", "```"]
    for i, frame in enumerate(frames):
        indent = "  " * i
        lines.append(f"{indent}→ {frame['file']}:{frame['line']} in {frame['function']}()")
        if frame.get("code"):
            lines.append(f"{indent}  {frame['code']}")
    lines.append("```")
    lines.append("")

    # Analysis
    lines.append("## Trace Analysis")
    lines.append(f"- **Call depth:** {len(frames)} frames")
    lines.append(f"- **Entry point:** `{frames[0]['function']}()` in `{frames[0]['file']}`")
    lines.append(
        f"- **Error location:** `{frames[-1]['function']}()` in `{frames[-1]['file']}:{frames[-1]['line']}`"
    )

    # Check for recursive patterns
    func_names = [f["function"] for f in frames]
    if len(func_names) != len(set(func_names)):
        lines.append(
            "- ⚠️ **Recursive call detected** — same function appears multiple times in stack"
        )

    return "\n".join(lines)


def _fix_guide(args: dict) -> str:
    """Step-by-step fix guidance."""
    error_msg = args.get("error_message", "")
    exc_type = ""
    if error_msg:
        match = re.match(r"(\w+Error|\w+Exception)", error_msg)
        if match:
            exc_type = match.group(1)

    kb_entry = _ERROR_KB.get(exc_type, {})

    lines = [
        "# Fix Guide",
        "",
        f"**Error:** {error_msg or '(not provided)'}",
        f"**Type:** `{exc_type or 'Unknown'}`",
        "",
        "## Step-by-Step Fix Process",
        "",
    ]

    steps = [
        ("Reproduce", "Confirm the error is reproducible. Note the exact steps that trigger it."),
        (
            "Isolate",
            f"Narrow down the code path. Use print statements or a debugger to find the exact line.\n\n```python\nimport traceback\ntry:\n    # Your code here\nexcept {exc_type or 'Exception'}:\n    traceback.print_exc()\n    # Add logging here\n```",
        ),
        (
            "Identify",
            "Check the variables at the error line. What are their types and values?\n\n```python\nprint(f'type: {type(var)}, value: {var}')\n```",
        ),
        (
            "Choose Fix",
            "Based on the analysis, select the most appropriate fix pattern:\n"
            + "\n".join(
                f"  - {fix}"
                for fix in kb_entry.get("fix_patterns", ["Handle the edge case explicitly"])
            ),
        ),
        ("Apply Fix", "Make the minimal change needed. Don't refactor while fixing."),
        (
            "Verify",
            "Run the test that was failing. Then run the full test suite to check for regressions.",
        ),
        (
            "Document",
            "Add a comment explaining the fix. Consider adding a test case for this specific scenario.",
        ),
    ]

    for i, (name, desc) in enumerate(steps, 1):
        lines.append(f"### Step {i}: {name}")
        lines.append(desc)
        lines.append("")

    return "\n".join(lines)


def _debug_checklist(args: dict) -> str:
    """Return a debugging checklist."""
    return """# Debugging Checklist

## Before You Start
- [ ] Reproduce the error consistently
- [ ] Read the full error message and traceback
- [ ] Identify the exact line where the error occurs

## Information Gathering
- [ ] What are the types of all variables on the error line?
- [ ] What are the values of all variables on the error line?
- [ ] Is this the first time this error occurs, or has it happened before?
- [ ] Did the code work before? What changed?

## Hypothesis Testing
- [ ] Form a hypothesis about the root cause
- [ ] Write a minimal test that reproduces the error
- [ ] Verify the hypothesis with print/logging or debugger
- [ ] If hypothesis is wrong, form a new one

## Fix Application
- [ ] Make the minimal change to fix the error
- [ ] Don't introduce new functionality while fixing
- [ ] Run the failing test — does it pass now?
- [ ] Run the full test suite — any regressions?

## Post-Fix
- [ ] Add a test case for the specific scenario that caused the bug
- [ ] Check if similar bugs might exist elsewhere in the code
- [ ] Add a comment explaining the fix (why, not what)
- [ ] Consider if this bug indicates a design issue that should be addressed
"""


def _parse_traceback(tb_str: str) -> list[dict[str, str]]:
    """Parse a traceback string into structured frames."""
    frames: list[dict[str, str]] = []
    pattern = re.compile(r'File "([^"]+)", line (\d+), in (\S+)\s*\n\s*(.*)')

    for match in pattern.finditer(tb_str):
        frames.append(
            {
                "file": Path(match.group(1)).name if match.group(1) else "",
                "line": match.group(2),
                "function": match.group(3),
                "code": match.group(4).strip(),
            }
        )

    return frames


def _analyze_code(code: str, exc_type: str) -> list[str]:
    """Analyze code for potential issues related to the error type."""
    issues: list[str] = []

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return ["Code has syntax errors — fix those first."]

    if exc_type == "TypeError":
        # Check for potential None access
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Constant)
                and node.value.value is None
            ):
                issues.append("Attribute access on None literal — will cause TypeError")
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "len"
            ):
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and arg.value is None:
                        issues.append("len(None) will cause TypeError — add None check")

    if exc_type == "KeyError":
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
                issues.append("Dictionary access with [] — consider using .get() for safety")

    if exc_type == "IndexError":
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript):
                issues.append("Index access detected — verify bounds before accessing")

    if exc_type == "AttributeError":
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                issues.append(f"Attribute access '.{node.attr}' — verify object is not None")

    return issues[:5]  # Limit to 5 issues


def _generate_code_hypotheses(code: str) -> list[str]:
    """Generate code-specific debugging hypotheses."""
    hypotheses: list[str] = []

    # Check for common patterns
    if "None" in code and "." in code:
        hypotheses.append(
            "A variable might be None when an attribute is accessed — add None checks"
        )

    if re.search(r"\[\s*\w+\s*\]", code):
        hypotheses.append(
            "List/dict indexing might be out of bounds or key missing — verify before access"
        )

    if "import" in code:
        hypotheses.append(
            "An import might be failing silently — check if module exists and is installed"
        )

    if re.search(r"open\s*\(", code):
        hypotheses.append("File operations might fail — check file path and permissions")

    if re.search(r"requests\.|urllib\.|http", code, re.IGNORECASE):
        hypotheses.append("Network request might be failing — check URL, connectivity, and timeout")

    return hypotheses[:3]
