"""code_review - Automated code review and security audit skill.

Ported and adapted from obra/superpowers (code-review + security-audit)
and awesome-claude-skills patterns.

Performs static analysis: code smells, security vulnerabilities,
complexity metrics, and best-practice violations.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "code_review",
    "description": "Static code review: security audit, complexity analysis, code smell detection",
    "category": "development",
    "version": "1.0.0",
    "source": "adapted from obra/superpowers + awesome-claude-skills",
    "license": "MIT",
}

# Security patterns to detect
_SECURITY_PATTERNS = [
    (r"eval\s*\(", "Use of eval() — potential code injection", "critical"),
    (r"exec\s*\(", "Use of exec() — potential code injection", "critical"),
    (
        r"subprocess\.(call|run|Popen)\s*\(.*shell\s*=\s*True",
        "subprocess with shell=True — command injection risk",
        "critical",
    ),
    (r"os\.system\s*\(", "os.system() — command injection risk", "high"),
    (r"pickle\.loads?\s*\(", "Pickle deserialization — arbitrary code execution risk", "high"),
    (r"yaml\.load\s*\(", "yaml.load() without SafeLoader — unsafe deserialization", "high"),
    (r"password\s*=\s*['\"]", "Hardcoded password in source", "critical"),
    (r"api[_-]?key\s*=\s*['\"]", "Hardcoded API key in source", "critical"),
    (r"secret\s*=\s*['\"]", "Hardcoded secret in source", "critical"),
    (r"token\s*=\s*['\"]", "Hardcoded token in source", "high"),
    (
        r"http://(?!localhost|127\.0\.0\.1)",
        "HTTP (non-HTTPS) URL — potential data exposure",
        "medium",
    ),
    (r"assert\s+.*\(.*\)", "Assert used for validation — stripped in optimized mode", "low"),
    (r"except\s*:", "Bare except — catches SystemExit/KeyboardInterrupt", "medium"),
    (r"except\s+Exception\s*:", "Broad exception catch — may hide bugs", "low"),
    (r"__import__\s*\(", "Dynamic import — verify necessity", "low"),
]

# Code smell patterns
_SMELL_PATTERNS = [
    (r"TODO|FIXME|HACK|XXX", "Unresolved code annotation", "info"),
    (r"print\s*\(", "Print statement — consider logging", "info"),
    (r"^\s*pass\s*$", "Empty pass block", "info"),
    (r"global\s+\w+", "Global variable usage — consider refactoring", "medium"),
]

_MAX_COMPLEXITY = 10
_MAX_FUNCTION_LENGTH = 50
_MAX_FILE_LENGTH = 500


async def execute(args: dict, context: dict) -> str:
    """Review code files for security issues and quality.

    Args:
      - file_path (str): Path to Python file or directory (required)
      - check_security (bool): Run security audit (default True)
      - check_complexity (bool): Run complexity analysis (default True)
      - check_style (bool): Run code smell detection (default True)
      - severity_filter (str): Minimum severity to report: "info"|"low"|"medium"|"high"|"critical"

    Returns:
        Code review report with findings categorized by severity.
    """
    file_path = args.get("file_path", "").strip()
    if not file_path:
        return "❌ No file_path provided."

    path = Path(file_path)
    if not path.exists():
        return f"❌ Path not found: {file_path}"

    check_security = args.get("check_security", True)
    check_complexity = args.get("check_complexity", True)
    check_style = args.get("check_style", True)
    severity_filter = args.get("severity_filter", "info")

    logger = context.get("logger")
    if logger:
        logger.info(
            "code_review: path=%s security=%s complexity=%s style=%s",
            file_path,
            check_security,
            check_complexity,
            check_style,
        )

    # Collect Python files
    py_files = sorted(path.rglob("*.py")) if path.is_dir() else [path]

    if not py_files:
        return "❌ No Python files found."

    all_findings: list[dict[str, Any]] = []

    for py_file in py_files:
        try:
            source = py_file.read_text(encoding="utf-8")
        except Exception as e:
            all_findings.append(
                {
                    "file": str(py_file),
                    "line": 0,
                    "rule": "read_error",
                    "message": str(e),
                    "severity": "critical",
                }
            )
            continue

        if check_security:
            all_findings.extend(_check_security(py_file, source))
        if check_complexity:
            all_findings.extend(_check_complexity(py_file, source))
        if check_style:
            all_findings.extend(_check_style(py_file, source))

    # Filter by severity
    severity_order = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
    min_sev = severity_order.get(severity_filter, 0)
    filtered = [f for f in all_findings if severity_order.get(f["severity"], 0) >= min_sev]

    return _format_report(py_files, filtered)


def _check_security(filepath: Path, source: str) -> list[dict[str, Any]]:
    """Scan for security vulnerabilities using regex patterns."""
    findings: list[dict[str, Any]] = []
    lines = source.splitlines()
    for i, line in enumerate(lines, 1):
        for pattern, message, severity in _SECURITY_PATTERNS:
            if re.search(pattern, line):
                findings.append(
                    {
                        "file": str(filepath.name),
                        "line": i,
                        "rule": "security",
                        "message": message,
                        "severity": severity,
                        "code": line.strip()[:100],
                    }
                )
    return findings


def _check_complexity(filepath: Path, source: str) -> list[dict[str, Any]]:
    """Analyze cyclomatic complexity and function length."""
    findings: list[dict[str, Any]] = []
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        findings.append(
            {
                "file": str(filepath.name),
                "line": e.lineno or 0,
                "rule": "syntax_error",
                "message": f"Syntax error: {e.msg}",
                "severity": "critical",
                "code": "",
            }
        )
        return findings

    lines = source.splitlines()

    # File length check
    if len(lines) > _MAX_FILE_LENGTH:
        findings.append(
            {
                "file": str(filepath.name),
                "line": 0,
                "rule": "file_too_long",
                "message": f"File has {len(lines)} lines (max {_MAX_FILE_LENGTH})",
                "severity": "medium",
                "code": "",
            }
        )

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Function length
            start = node.lineno
            end = node.end_lineno or start
            length = end - start + 1
            if length > _MAX_FUNCTION_LENGTH:
                findings.append(
                    {
                        "file": str(filepath.name),
                        "line": start,
                        "rule": "function_too_long",
                        "message": f"Function '{node.name}' is {length} lines (max {_MAX_FUNCTION_LENGTH})",
                        "severity": "medium",
                        "code": "",
                    }
                )

            # Cyclomatic complexity (count branches)
            complexity = 1
            for child in ast.walk(node):
                if isinstance(child, (ast.If, ast.While, ast.For, ast.ExceptHandler)):
                    complexity += 1
                elif isinstance(child, ast.BoolOp):
                    complexity += len(child.values) - 1
            if complexity > _MAX_COMPLEXITY:
                findings.append(
                    {
                        "file": str(filepath.name),
                        "line": start,
                        "rule": "high_complexity",
                        "message": f"Function '{node.name}' has complexity {complexity} (max {_MAX_COMPLEXITY})",
                        "severity": "high",
                        "code": "",
                    }
                )
    return findings


def _check_style(filepath: Path, source: str) -> list[dict[str, Any]]:
    """Detect code smells and style issues."""
    findings: list[dict[str, Any]] = []
    lines = source.splitlines()
    for i, line in enumerate(lines, 1):
        for pattern, message, severity in _SMELL_PATTERNS:
            if re.search(pattern, line):
                findings.append(
                    {
                        "file": str(filepath.name),
                        "line": i,
                        "rule": "style",
                        "message": message,
                        "severity": severity,
                        "code": line.strip()[:100],
                    }
                )
    return findings


def _format_report(files: list[Path], findings: list[dict[str, Any]]) -> str:
    """Format findings as a Markdown report."""
    # Summary
    by_severity: dict[str, int] = {}
    for f in findings:
        by_severity[f["severity"]] = by_severity.get(f["severity"], 0) + 1

    lines = [
        "# Code Review Report",
        "",
        f"**Files reviewed:** {len(files)}",
        f"**Total findings:** {len(findings)}",
        "",
    ]

    if by_severity:
        lines.append("## Summary by Severity")
        for sev in ("critical", "high", "medium", "low", "info"):
            if sev in by_severity:
                icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵", "info": "⚪"}[
                    sev
                ]
                lines.append(f"- {icon} **{sev}**: {by_severity[sev]}")
        lines.append("")

    # Group findings by file
    by_file: dict[str, list[dict]] = {}
    for f in findings:
        by_file.setdefault(f["file"], []).append(f)

    for filename, file_findings in sorted(by_file.items()):
        lines.append(f"## {filename}")
        for f in sorted(file_findings, key=lambda x: x["line"]):
            lines.append(f"- **L{f['line']}** [{f['severity']}] {f['message']}")
            if f.get("code"):
                lines.append(f"  ```{f['code']}```")
        lines.append("")

    if not findings:
        lines.append("✅ No issues found. Code looks clean!")

    lines.append("")
    lines.append("*Generated by GleanChwah code_review skill*")
    return "\n".join(lines)
