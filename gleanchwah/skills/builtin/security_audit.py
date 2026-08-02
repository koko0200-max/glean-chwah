"""security_audit - Comprehensive security audit skill.

Ported and adapted from affaan-m/everything-claude-code (AgentShield,
1282 tests / 98% coverage) and awesome-claude-skills security patterns.

Provides multi-layer security scanning: dependency vulnerabilities,
code injection, credential leaks, configuration issues, and OWASP Top 10
coverage for Python projects.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "security_audit",
    "description": "Multi-layer security audit: dependency scan, injection detection, credential leaks, OWASP coverage",
    "category": "security",
    "version": "1.0.0",
    "source": "adapted from affaan-m/everything-claude-code AgentShield + awesome-claude-skills",
    "license": "MIT",
}

# ── Rule definitions ───────────────────────────────────────────

_INJECTION_RULES = [
    (r"eval\s*\(", "Code injection via eval()", "A001", "critical"),
    (r"exec\s*\(", "Code injection via exec()", "A002", "critical"),
    (r"__import__\s*\(", "Dynamic import — potential injection", "A003", "high"),
    (
        r"subprocess\.(call|run|Popen)\s*\(.*shell\s*=\s*True",
        "Shell injection via subprocess",
        "A004",
        "critical",
    ),
    (r"os\.system\s*\(", "Shell injection via os.system()", "A005", "critical"),
    (r"os\.popen\s*\(", "Shell injection via os.popen()", "A006", "high"),
    (r"pickle\.loads?\s*\(", "Unsafe deserialization via pickle", "A007", "high"),
    (r"yaml\.load\s*\(\s*(?!.*SafeLoader)", "Unsafe YAML deserialization", "A008", "high"),
    (r"marshal\.loads?\s*\(", "Unsafe deserialization via marshal", "A009", "medium"),
    (r"ctypes\.CDLL\s*\(", "Native library loading — verify source", "A010", "medium"),
]

_CREDENTIAL_RULES = [
    (r"password\s*=\s*['\"][^'\"]{3,}['\"]", "Hardcoded password", "C001", "critical"),
    (r"passwd\s*=\s*['\"][^'\"]{3,}['\"]", "Hardcoded password", "C002", "critical"),
    (r"api[_-]?key\s*=\s*['\"][^'\"]{10,}['\"]", "Hardcoded API key", "C003", "critical"),
    (r"secret\s*=\s*['\"][^'\"]{6,}['\"]", "Hardcoded secret", "C004", "critical"),
    (r"token\s*=\s*['\"][^'\"]{20,}['\"]", "Hardcoded token", "C005", "high"),
    (r"private[_-]?key\s*=\s*['\"]", "Hardcoded private key", "C006", "critical"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key ID", "C007", "critical"),
    (r"sk-[a-zA-Z0-9]{20,}", "OpenAI API key pattern", "C008", "critical"),
    (r"ghp_[a-zA-Z0-9]{36}", "GitHub personal access token", "C009", "critical"),
    (r"-----BEGIN (RSA |EC )?PRIVATE KEY-----", "Private key in source", "C010", "critical"),
]

_CONFIG_RULES = [
    (r"DEBUG\s*=\s*True", "Debug mode enabled in config", "F001", "medium"),
    (r"ALLOWED_HOSTS\s*=\s*\[?\s*['\"]\*['\"]", "Wildcard allowed hosts", "F002", "high"),
    (r"CORS_ALLOW_ALL\s*=\s*True", "CORS allows all origins", "F003", "high"),
    (r"SSL_VERIFY\s*=\s*False", "SSL verification disabled", "F004", "critical"),
    (r"verify\s*=\s*False", "SSL verification disabled in requests", "F005", "high"),
    (r"trust_env\s*=\s*False", "Environment trust disabled", "F006", "low"),
]

# Known vulnerable package patterns (simplified)
_VULNERABLE_PACKAGES = {
    "requests": {"<2.25.0": "CVE-2023-32681: Proxy authorization header leak"},
    "urllib3": {"<1.26.5": "CVE-2023-43804: Cookie leak on redirect"},
    "cryptography": {"<38.0.0": "Multiple CVEs in older versions"},
    "pillow": {"<9.0.0": "CVE-2022-22817: Code execution via ImageMath"},
    "jinja2": {"<3.1.3": "CVE-2024-22195: XSS vulnerability"},
    "pyyaml": {"<5.4": "CVE-2020-1747: Arbitrary code execution"},
}

_MAX_FILE_SIZE = 1024 * 1024  # 1MB limit per file


async def execute(args: dict, context: dict) -> str:
    """Run a comprehensive security audit.

    Args:
      - target_path (str): Path to project directory or file (required)
      - check_injection (bool): Scan for code injection (default True)
      - check_credentials (bool): Scan for credential leaks (default True)
      - check_config (bool): Scan for insecure config (default True)
      - check_dependencies (bool): Scan requirements.txt for known vulns (default True)
      - severity_filter (str): Min severity: info|low|medium|high|critical
      - output_format (str): "markdown" | "json" (default "markdown")

    Returns:
        Security audit report.
    """
    target = args.get("target_path", "").strip()
    if not target:
        return "❌ No target_path provided."

    path = Path(target)
    if not path.exists():
        return f"❌ Path not found: {target}"

    check_injection = args.get("check_injection", True)
    check_credentials = args.get("check_credentials", True)
    check_config = args.get("check_config", True)
    check_deps = args.get("check_dependencies", True)
    severity_filter = args.get("severity_filter", "info")
    output_format = args.get("output_format", "markdown")

    logger = context.get("logger")
    if logger:
        logger.info("security_audit: target=%s", target)

    # Collect Python files
    if path.is_dir():
        py_files = sorted(
            f
            for f in path.rglob("*.py")
            if f.stat().st_size < _MAX_FILE_SIZE
            and ".git" not in str(f)
            and "node_modules" not in str(f)
        )
    else:
        py_files = [path]

    all_findings: list[dict[str, Any]] = []

    for py_file in py_files:
        try:
            source = py_file.read_text(encoding="utf-8", errors="replace")
        except Exception as _exc:
            continue

        rel_path = str(py_file.relative_to(path.parent) if path.is_dir() else py_file)

        if check_injection:
            all_findings.extend(_scan_patterns(source, rel_path, _INJECTION_RULES, "injection"))
        if check_credentials:
            all_findings.extend(_scan_patterns(source, rel_path, _CREDENTIAL_RULES, "credential"))
        if check_config:
            all_findings.extend(_scan_patterns(source, rel_path, _CONFIG_RULES, "config"))

        # AST-based checks
        all_findings.extend(_ast_security_check(source, rel_path))

    # Dependency check
    dep_findings: list[dict[str, Any]] = []
    if check_deps and path.is_dir():
        dep_findings = _check_dependencies(path)

    # Filter by severity
    sev_order = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
    min_sev = sev_order.get(severity_filter, 0)
    filtered = [f for f in all_findings if sev_order.get(f["severity"], 0) >= min_sev]

    # Compute risk score
    risk_score = _compute_risk_score(filtered)

    if output_format == "json":
        return json.dumps(
            {
                "target": target,
                "files_scanned": len(py_files),
                "findings": filtered,
                "dependency_issues": dep_findings,
                "risk_score": risk_score,
            },
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    return _format_audit_report(target, py_files, filtered, dep_findings, risk_score)


def _scan_patterns(
    source: str, filepath: str, rules: list[tuple[str, str, str, str]], category: str
) -> list[dict[str, Any]]:
    """Scan source code against pattern rules."""
    findings: list[dict[str, Any]] = []
    lines = source.splitlines()
    for i, line in enumerate(lines, 1):
        for pattern, message, rule_id, severity in rules:
            if re.search(pattern, line, re.IGNORECASE):
                findings.append(
                    {
                        "file": filepath,
                        "line": i,
                        "rule_id": rule_id,
                        "category": category,
                        "severity": severity,
                        "message": message,
                        "code": line.strip()[:120],
                    }
                )
    return findings


def _ast_security_check(source: str, filepath: str) -> list[dict[str, Any]]:
    """AST-based security checks for patterns regex can't catch."""
    findings: list[dict[str, Any]] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return findings

    for node in ast.walk(tree):
        # Check for assert used in production code
        if isinstance(node, ast.Assert):
            findings.append(
                {
                    "file": filepath,
                    "line": node.lineno,
                    "rule_id": "A011",
                    "category": "injection",
                    "severity": "low",
                    "message": "Assert statement — stripped in optimized mode, use if/raise instead",
                    "code": "",
                }
            )

        # Check for bare except
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(
                {
                    "file": filepath,
                    "line": node.lineno,
                    "rule_id": "A012",
                    "category": "config",
                    "severity": "medium",
                    "message": "Bare except clause — catches SystemExit and KeyboardInterrupt",
                    "code": "",
                }
            )

        # Check for SQL string concatenation
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            try:
                left_str = ast.get_source_segment(source, node.left)
                if left_str and "SELECT" in left_str.upper():
                    findings.append(
                        {
                            "file": filepath,
                            "line": node.lineno,
                            "rule_id": "A013",
                            "category": "injection",
                            "severity": "high",
                            "message": "SQL query built via string concatenation — SQL injection risk",
                            "code": left_str[:100],
                        }
                    )
            except Exception as _exc:
                pass

    return findings


def _check_dependencies(project_path: Path) -> list[dict[str, Any]]:
    """Check requirements.txt for known vulnerable packages."""
    findings: list[dict[str, Any]] = []
    req_file = project_path / "requirements.txt"
    if not req_file.exists():
        return findings

    try:
        content = req_file.read_text(encoding="utf-8")
    except Exception as _exc:
        return findings

    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        # Parse package name and version
        match = re.match(r"^([a-zA-Z0-9_-]+)\s*([>=<~!]=?\s*)([\d.]+)", line)
        if not match:
            continue

        pkg_name = match.group(1).lower()
        version = match.group(3)

        if pkg_name in _VULNERABLE_PACKAGES:
            for vuln_version, cve_desc in _VULNERABLE_PACKAGES[pkg_name].items():
                vuln_ver_num = vuln_version.lstrip("<>=~")
                if _version_lt(version, vuln_ver_num):
                    findings.append(
                        {
                            "package": pkg_name,
                            "installed_version": version,
                            "vulnerable_below": vuln_version,
                            "description": cve_desc,
                            "severity": "high",
                        }
                    )
    return findings


def _version_lt(v1: str, v2: str) -> bool:
    """Check if version v1 is less than v2."""
    parts1 = [int(x) for x in v1.split(".")]
    parts2 = [int(x) for x in v2.split(".")]
    for a, b in zip(parts1, parts2, strict=False):
        if a < b:
            return True
        if a > b:
            return False
    return len(parts1) < len(parts2)


def _compute_risk_score(findings: list[dict[str, Any]]) -> int:
    """Compute overall risk score (0-100)."""
    weights = {"critical": 25, "high": 15, "medium": 8, "low": 3, "info": 1}
    total = sum(weights.get(f["severity"], 0) for f in findings)
    return min(100, total)


def _format_audit_report(
    target: str,
    files: list[Path],
    findings: list[dict[str, Any]],
    dep_findings: list[dict[str, Any]],
    risk_score: int,
) -> str:
    """Format the security audit report."""
    by_severity: dict[str, int] = {}
    for f in findings:
        by_severity[f["severity"]] = by_severity.get(f["severity"], 0) + 1

    by_category: dict[str, int] = {}
    for f in findings:
        by_category[f["category"]] = by_category.get(f["category"], 0) + 1

    # Risk level
    if risk_score >= 70:
        risk_level = "🔴 CRITICAL"
    elif risk_score >= 40:
        risk_level = "🟠 HIGH"
    elif risk_score >= 20:
        risk_level = "🟡 MEDIUM"
    elif risk_score > 0:
        risk_level = "🟢 LOW"
    else:
        risk_level = "✅ SECURE"

    lines = [
        "# Security Audit Report",
        "",
        f"**Target:** {target}",
        f"**Files scanned:** {len(files)}",
        f"**Total findings:** {len(findings)}",
        f"**Risk score:** {risk_score}/100 — {risk_level}",
        "",
        "## Summary by Severity",
        "",
    ]

    sev_icons = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵", "info": "⚪"}
    for sev in ("critical", "high", "medium", "low", "info"):
        if sev in by_severity:
            lines.append(f"- {sev_icons[sev]} **{sev}**: {by_severity[sev]}")

    if by_category:
        lines.extend(["", "## Summary by Category"])
        for cat, count in sorted(by_category.items()):
            lines.append(f"- **{cat}**: {count}")

    # Dependency issues
    if dep_findings:
        lines.extend(
            [
                "",
                "## Dependency Vulnerabilities",
                "",
                "| Package | Installed | Vulnerable Below | Description |",
                "|---------|-----------|-----------------|-------------|",
            ]
        )
        for d in dep_findings:
            lines.append(
                f"| {d['package']} | {d['installed_version']} | {d['vulnerable_below']} | {d['description']} |"
            )

    # Detailed findings
    if findings:
        lines.extend(["", "## Detailed Findings", ""])
        # Group by file
        by_file: dict[str, list[dict]] = {}
        for f in findings:
            by_file.setdefault(f["file"], []).append(f)

        for filename, file_findings in sorted(by_file.items()):
            lines.append(f"### {filename}")
            for f in sorted(file_findings, key=lambda x: x["line"]):
                icon = sev_icons.get(f["severity"], "⚪")
                lines.append(f"- {icon} **L{f['line']}** [{f['rule_id']}] {f['message']}")
                if f.get("code"):
                    lines.append(f"  `{f['code']}`")
            lines.append("")

    if not findings and not dep_findings:
        lines.append("")
        lines.append("✅ No security issues found. Project appears secure.")

    lines.extend(["", "---", "*Generated by GleanChwah security_audit skill*"])
    return "\n".join(lines)
