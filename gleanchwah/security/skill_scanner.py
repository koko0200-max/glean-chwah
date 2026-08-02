"""skill_scanner — 技能安全扫描器.

参考竞品 Cline/RooCode 的技能安全审计，对 Skill 代码进行静态安全分析:
  1. 危险导入检测 (os, subprocess, socket, ctypes, eval/exec)
  2. 网络访问检测 (httpx, requests, urllib, socket)
  3. 文件系统访问检测 (open, os.remove, shutil.rmtree)
  4. 环境变量泄露检测 (os.environ, secrets, tokens)
  5. 代码注入风险检测 (eval, exec, compile, __import__)
"""

from __future__ import annotations

import ast
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

_DANGEROUS_IMPORTS = {
    "subprocess": "high",
    "ctypes": "critical",
    "multiprocessing": "medium",
    "pty": "high",
    "socket": "medium",
    "socketserver": "medium",
    "winreg": "high",
    "shutil": "low",
    "tempfile": "low",
}

_DANGEROUS_CALLS = {
    "eval": "critical",
    "exec": "critical",
    "compile": "high",
    "__import__": "high",
    "system": "high",
    "popen": "high",
    "fork": "high",
    "spawn": "high",
}

_DANGEROUS_OS_ATTRS = {
    "system",
    "popen",
    "exec",
    "execv",
    "execve",
    "execvp",
    "execvpe",
    "spawnl",
    "spawnle",
    "spawnlp",
    "spawnlpe",
    "spawnv",
    "spawnve",
    "spawnvp",
    "spawnvpe",
    "fork",
    "kill",
    "chmod",
    "chown",
}

_NETWORK_INDICATORS = {"httpx", "requests", "urllib", "aiohttp", "http", "socket"}
_FILESYSTEM_INDICATORS = {"open", "remove", "rmtree", "unlink", "rmdir", "mkdir", "makedirs"}
_SECRET_INDICATORS = {"environ", "getenv", "token", "secret", "password", "apikey", "api_key"}


@dataclass
class SecurityFinding:
    """安全发现."""

    severity: str
    category: str
    message: str
    line: int = 0
    node_type: str = ""


@dataclass
class ScanResult:
    """扫描结果."""

    file_path: str
    findings: list[SecurityFinding] = field(default_factory=list)
    risk_score: float = 0.0
    risk_level: str = "safe"

    @property
    def is_safe(self) -> bool:
        return self.risk_level in ("safe", "low")

    def summary(self) -> str:
        critical = sum(1 for f in self.findings if f.severity == "critical")
        high = sum(1 for f in self.findings if f.severity == "high")
        medium = sum(1 for f in self.findings if f.severity == "medium")
        low = sum(1 for f in self.findings if f.severity == "low")
        return (
            f"Scan: {self.file_path} → {self.risk_level} (score={self.risk_score:.2f}) | "
            f"critical={critical} high={high} medium={medium} low={low}"
        )


class SkillScanner:
    """技能安全扫描器.

    对 Python 技能代码进行 AST 级别的静态安全分析。
    """

    def scan_code(self, code: str, file_path: str = "<inline>") -> ScanResult:
        """扫描代码字符串."""
        findings: list[SecurityFinding] = []
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            findings.append(
                SecurityFinding(
                    severity="high",
                    category="syntax",
                    message=f"Syntax error: {e.msg}",
                    line=e.lineno or 0,
                )
            )
            return ScanResult(
                file_path=file_path, findings=findings, risk_score=1.0, risk_level="high"
            )

        for node in ast.walk(tree):
            self._check_node(node, findings)

        risk_score = self._calculate_risk(findings)
        risk_level = self._risk_level(risk_score)
        return ScanResult(
            file_path=file_path, findings=findings, risk_score=risk_score, risk_level=risk_level
        )

    def _check_node(self, node: ast.AST, findings: list[SecurityFinding]) -> None:
        """Check a single AST node and append findings."""
        if isinstance(node, ast.Import):
            self._check_import(node, findings)
        elif isinstance(node, ast.ImportFrom):
            self._check_import_from(node, findings)
        elif isinstance(node, ast.Attribute):
            self._check_attribute(node, findings)
        elif isinstance(node, ast.Call):
            self._check_call(node, findings)

    def _check_import(self, node: ast.Import, findings: list[SecurityFinding]) -> None:
        for alias in node.names:
            root_mod = alias.name.split(".")[0]
            if root_mod in _DANGEROUS_IMPORTS:
                findings.append(
                    SecurityFinding(
                        severity=_DANGEROUS_IMPORTS[root_mod],
                        category="dangerous_import",
                        message=f"Dangerous import: {alias.name}",
                        line=node.lineno,
                        node_type="Import",
                    )
                )
            if root_mod in _NETWORK_INDICATORS:
                findings.append(
                    SecurityFinding(
                        severity="medium",
                        category="network",
                        message=f"Network module imported: {alias.name}",
                        line=node.lineno,
                        node_type="Import",
                    )
                )

    def _check_import_from(self, node: ast.ImportFrom, findings: list[SecurityFinding]) -> None:
        if node.module:
            root_mod = node.module.split(".")[0]
            if root_mod in _DANGEROUS_IMPORTS:
                findings.append(
                    SecurityFinding(
                        severity=_DANGEROUS_IMPORTS[root_mod],
                        category="dangerous_import",
                        message=f"Dangerous import: {node.module}",
                        line=node.lineno,
                        node_type="ImportFrom",
                    )
                )

    def _check_attribute(self, node: ast.Attribute, findings: list[SecurityFinding]) -> None:
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == "os"
            and node.attr in _DANGEROUS_OS_ATTRS
        ):
            findings.append(
                SecurityFinding(
                    severity="high",
                    category="os_attr",
                    message=f"Dangerous os.{node.attr}()",
                    line=node.lineno,
                    node_type="Attribute",
                )
            )
        if node.attr in _SECRET_INDICATORS:
            findings.append(
                SecurityFinding(
                    severity="low",
                    category="secret_access",
                    message=f"Potential secret access: .{node.attr}",
                    line=node.lineno,
                    node_type="Attribute",
                )
            )

    def _check_call(self, node: ast.Call, findings: list[SecurityFinding]) -> None:
        func_name = self._get_call_name(node)
        if func_name in _DANGEROUS_CALLS:
            findings.append(
                SecurityFinding(
                    severity=_DANGEROUS_CALLS[func_name],
                    category="dangerous_call",
                    message=f"Dangerous call: {func_name}()",
                    line=node.lineno,
                    node_type="Call",
                )
            )
        if func_name in _FILESYSTEM_INDICATORS:
            findings.append(
                SecurityFinding(
                    severity="low",
                    category="filesystem",
                    message=f"Filesystem access: {func_name}()",
                    line=node.lineno,
                    node_type="Call",
                )
            )

    def scan_file(self, path: str | Path) -> ScanResult:
        """扫描文件."""
        p = Path(path)
        if not p.exists():
            return ScanResult(
                file_path=str(p),
                findings=[
                    SecurityFinding(
                        severity="low",
                        category="meta",
                        message="File not found",
                    )
                ],
            )
        code = p.read_text(encoding="utf-8", errors="replace")
        return self.scan_code(code, str(p))

    def scan_directory(self, root: str | Path, pattern: str = "*.py") -> list[ScanResult]:
        """扫描目录下所有匹配文件."""
        root_path = Path(root)
        results = []
        for p in root_path.rglob(pattern):
            if "__pycache__" in p.parts or ".git" in p.parts:
                continue
            results.append(self.scan_file(p))
        return results

    @staticmethod
    def _get_call_name(node: ast.Call) -> str:
        if isinstance(node.func, ast.Name):
            return node.func.id
        if isinstance(node.func, ast.Attribute):
            return node.func.attr
        return ""

    @staticmethod
    def _calculate_risk(findings: list[SecurityFinding]) -> float:
        weights = {"critical": 1.0, "high": 0.5, "medium": 0.2, "low": 0.05}
        score = sum(weights.get(f.severity, 0) for f in findings)
        return min(1.0, score)

    @staticmethod
    def _risk_level(score: float) -> str:
        if score >= 0.8:
            return "critical"
        if score >= 0.4:
            return "high"
        if score >= 0.2:
            return "medium"
        if score > 0:
            return "low"
        return "safe"
