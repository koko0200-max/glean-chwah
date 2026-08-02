#!/usr/bin/env python
"""[优化版] 全代码库语法 + 导入 + 常见问题扫描.

改进点：
  - 修复 SQL 注入检测（参数化查询白名单）
  - 并行检查（ProcessPoolExecutor）
  - JSON 输出
  - 退出码：有问题时返回非零
  - 优化错误报告

用法::

    python scripts/check_codebase.py                # 文本输出
    python scripts/check_codebase.py --json         # JSON 输出
    python scripts/check_codebase.py --parallel 4   # 4 进程并行
"""

from __future__ import annotations

import argparse
import concurrent.futures
import importlib
import json
import os
import py_compile
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class CheckIssue:
    """单个代码问题。"""

    file: str
    line: int
    severity: str  # "error" / "warning" / "info"
    kind: str  # "syntax" / "import" / "sql" / "subprocess" / "eval" / "old_name"
    message: str
    snippet: str = ""


@dataclass
class CheckReport:
    files_checked: int = 0
    syntax_errors: list[CheckIssue] = field(default_factory=list)
    import_errors: list[CheckIssue] = field(default_factory=list)
    sql_issues: list[CheckIssue] = field(default_factory=list)
    security_issues: list[CheckIssue] = field(default_factory=list)
    old_name_refs: list[CheckIssue] = field(default_factory=list)

    @property
    def total_errors(self) -> int:
        return (
            len(self.syntax_errors)
            + len(self.import_errors)
            + len(self.security_issues)
            + len(self.sql_issues)
        )

    def to_dict(self) -> dict:
        return {
            "files_checked": self.files_checked,
            "syntax_errors": [asdict(i) for i in self.syntax_errors],
            "import_errors": [asdict(i) for i in self.import_errors],
            "sql_issues": [asdict(i) for i in self.sql_issues],
            "security_issues": [asdict(i) for i in self.security_issues],
            "old_name_refs": [asdict(i) for i in self.old_name_refs],
            "total_errors": self.total_errors,
        }


# ── 优化 #1: SQL 注入检测白名单 ──────────────────────────────────────────
# 参数化查询标识：用了这些就视为安全
SQL_PARAM_MARKERS = {"?", "%s", ":name", ":%s", "$(", "${"}


def _is_safe_sql_line(line: str) -> bool:
    """检查一行是否安全（参数化查询或非 SQL）。"""
    upper = line.upper()
    if not any(kw in upper for kw in ("SELECT", "INSERT", "UPDATE", "DELETE")):
        return True
    # 用了占位符 → 安全
    if any(m in line for m in SQL_PARAM_MARKERS):
        return True
    # 没有 f-string 插值 → 安全
    return "{" not in line


def _scan_file_content(path: Path, content: str, old_names: dict[str, str]) -> list[CheckIssue]:
    """扫描单个文件的常见问题。"""
    issues: list[CheckIssue] = []
    lines = content.split("\n")

    for i, line in enumerate(lines, 1):
        stripped = line.strip()

        # Bare except
        if stripped == "except:":
            issues.append(
                CheckIssue(
                    file=str(path),
                    line=i,
                    severity="warning",
                    kind="security",
                    message="bare except:",
                    snippet=stripped[:80],
                )
            )

        # eval() usage
        if "eval(" in stripped and not stripped.startswith("#") and "safe_eval" not in stripped:
            issues.append(
                CheckIssue(
                    file=str(path),
                    line=i,
                    severity="error",
                    kind="security",
                    message="eval() usage",
                    snippet=stripped[:80],
                )
            )

        # shell=True in subprocess
        if "shell=True" in stripped and not stripped.startswith("#"):
            issues.append(
                CheckIssue(
                    file=str(path),
                    line=i,
                    severity="error",
                    kind="security",
                    message="shell=True detected",
                    snippet=stripped[:80],
                )
            )

        # SQL 注入检测（优化版：白名单 + 占位符）
        if not _is_safe_sql_line(line):
            issues.append(
                CheckIssue(
                    file=str(path),
                    line=i,
                    severity="error",
                    kind="sql",
                    message="possible SQL injection: f-string with SQL keyword",
                    snippet=stripped[:80],
                )
            )

        # 旧名称检测
        for old_name, desc in old_names.items():
            if old_name in line and not line.strip().startswith("#"):
                issues.append(
                    CheckIssue(
                        file=str(path),
                        line=i,
                        severity="info",
                        kind="old_name",
                        message=f"reference to '{old_name}' ({desc})",
                        snippet=line.strip()[:80],
                    )
                )

    return issues


def _syntax_check_file(path: Path) -> CheckIssue | None:
    """编译单个 Python 文件检查语法。"""
    try:
        py_compile.compile(str(path), doraise=True)
        return None
    except py_compile.PyCompileError as e:
        return CheckIssue(
            file=str(path),
            line=0,
            severity="error",
            kind="syntax",
            message=str(e),
            snippet="",
        )


def _import_check(rel: Path, mod_name: str) -> CheckIssue | None:
    """尝试导入一个模块。"""
    try:
        importlib.import_module(mod_name)
        return None
    except ImportError as e:
        return CheckIssue(
            file=str(rel),
            line=0,
            severity="info",
            kind="import",
            message=f"ImportError: {e}",
            snippet="(missing dep)",
        )
    except Exception as e:
        return CheckIssue(
            file=str(rel),
            line=0,
            severity="warning",
            kind="import",
            message=f"{type(e).__name__}: {e}",
            snippet="",
        )


def _collect_import_targets(all_py: list[Path], project_root: Path) -> list[tuple[Path, str]]:
    """收集需要导入检查的模块列表。"""
    targets = []
    for f in all_py:
        if not str(f).startswith(str(project_root / "gleanchwah")):
            continue
        rel = f.relative_to(project_root)
        mod_name = str(rel).replace(os.sep, ".").replace("/", ".")
        if mod_name.endswith(".py"):
            mod_name = mod_name[:-3]
        if mod_name.endswith(".__init__"):
            mod_name = mod_name[:-9]
        if mod_name:
            targets.append((rel, mod_name))
    return targets


def _run_content_scan(all_py: list[Path], report: CheckReport, parallel: int) -> None:
    """并行扫描所有文件的内容问题。"""
    OLD_NAMES = {
        "cower": "old project name",
        "glean-chwah": "old project name (should be gleanchwah)",
        "deepseek-chat": "old model name (should be deepseek-v4-flash)",
    }

    def scan_one(path: Path) -> list[CheckIssue]:
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            return []
        return _scan_file_content(path, content, OLD_NAMES)

    with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as pool:
        for issues in pool.map(scan_one, all_py):
            for issue in issues:
                if issue.kind == "sql":
                    report.sql_issues.append(issue)
                elif issue.kind == "security":
                    report.security_issues.append(issue)
                elif issue.kind == "old_name":
                    report.old_name_refs.append(issue)


def _print_report(report: CheckReport, as_json: bool, strict: bool) -> int:
    """输出检查报告并返回退出码。"""
    if as_json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"\n{'=' * 60}")
        print("  Codebase Check Report")
        print(f"{'=' * 60}")
        print(f"  Files checked: {report.files_checked}")
        print(f"  Syntax errors: {len(report.syntax_errors)}")
        print(f"  Import issues: {len(report.import_errors)}")
        print(f"  SQL issues:    {len(report.sql_issues)}")
        print(f"  Security:      {len(report.security_issues)}")
        print(f"  Old name refs: {len(report.old_name_refs)}")
        print(f"  TOTAL ERRORS:  {report.total_errors}")

        all_issues = (
            report.syntax_errors + report.import_errors + report.sql_issues + report.security_issues
        )
        if all_issues:
            print("\nTop issues:")
            for issue in all_issues[:20]:
                print(
                    f"  [{issue.severity:>7}] {issue.file}:{issue.line} "
                    f"{issue.kind}: {issue.message}"
                )
        print(f"{'=' * 60}")

    if report.syntax_errors or report.sql_issues or report.security_issues:
        return 1
    if strict and (report.import_errors or report.old_name_refs):
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Full codebase syntax + import check")
    parser.add_argument("--project-root", type=Path, default=Path.cwd(), help="项目根目录")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    parser.add_argument("--parallel", type=int, default=1, help="并行 worker 数（默认 1）")
    parser.add_argument("--strict", action="store_true", help="把 warning 也算作 error")
    args = parser.parse_args()

    project_root = args.project_root.resolve()
    os.chdir(project_root)
    sys.path.insert(0, str(project_root))

    report = CheckReport()

    all_py = sorted(
        [
            f
            for f in project_root.rglob("*.py")
            if "__pycache__" not in str(f) and ".git" not in str(f) and "node_modules" not in str(f)
        ]
    )
    report.files_checked = len(all_py)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as pool:
        results = pool.map(_syntax_check_file, all_py)
        for issue in results:
            if issue:
                report.syntax_errors.append(issue)

    for rel, mod_name in _collect_import_targets(all_py, project_root):
        issue = _import_check(rel, mod_name)
        if issue:
            report.import_errors.append(issue)

    _run_content_scan(all_py, report, args.parallel)

    return _print_report(report, args.json, args.strict)


if __name__ == "__main__":
    sys.exit(main())
