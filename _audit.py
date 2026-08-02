"""全量代码质量审计脚本."""
import ast
import collections
import json
import pathlib
import subprocess
import sys
import time

PROJECT = pathlib.Path("gleanchwah")
PY = sys.executable

def run_bandit():
    """运行bandit安全扫描."""
    result = subprocess.run(
        [PY, "-m", "bandit", "-r", str(PROJECT), "-f", "json", "-ll"],
        capture_output=True, text=True, timeout=120
    )
    try:
        data = json.loads(result.stdout)
        metrics = data["metrics"]["_totals"]
        print("=== Bandit Security Scan ===")
        print(f"  HIGH:   {metrics['SEVERITY.HIGH']}")
        print(f"  MEDIUM: {metrics['SEVERITY.MEDIUM']}")
        print(f"  LOW:    {metrics['SEVERITY.LOW']}")
        high_issues = [r for r in data["results"] if r["issue_severity"] == "HIGH"]
        med_issues = [r for r in data["results"] if r["issue_severity"] == "MEDIUM"]
        if high_issues:
            print("\n  HIGH Issues:")
            for r in high_issues:
                print(f"    {r['test_id']} {r['filename']}:{r['line_number']} {r['issue_text'][:80]}")
        if med_issues:
            print(f"\n  MEDIUM Issues ({len(med_issues)} total, showing first 15):")
            for r in med_issues[:15]:
                print(f"    {r['test_id']} {r['filename']}:{r['line_number']} {r['issue_text'][:60]}")
            if len(med_issues) > 15:
                print(f"    ... and {len(med_issues) - 15} more")
        return data
    except json.JSONDecodeError:
        print("Bandit: could not parse JSON output")
        return None

def ast_audit():
    """AST-based code quality audit."""
    stats = collections.Counter()
    long_funcs = []
    missing_docs = []
    total_funcs = 0
    total_classes = 0
    total_lines = 0
    files_scanned = 0

    for f in PROJECT.rglob("*.py"):
        if "tests" in str(f) or "benchmarks" in str(f):
            continue
        files_scanned += 1
        try:
            src = f.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(f))
            total_lines += len(src.splitlines())
        except Exception:
            continue

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                total_funcs += 1
                length = node.end_lineno - node.lineno + 1
                if length > 50:
                    stats["long_func_50+"] += 1
                    long_funcs.append((length, str(f), node.name, node.lineno))
                if length > 100:
                    stats["long_func_100+"] += 1
                has_doc = (
                    node.body
                    and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)
                )
                if not has_doc:
                    stats["missing_docstring"] += 1
                    if not node.name.startswith("_"):
                        missing_docs.append((str(f), node.name, node.lineno))
                for arg in node.args.args + node.args.kwonlyargs:
                    if arg.annotation is None and arg.arg != "self":
                        stats["missing_type_hint"] += 1
                for child in ast.walk(node):
                    if isinstance(child, ast.ExceptHandler):
                        if child.type is None:
                            stats["bare_except"] += 1
                        elif isinstance(child.type, ast.Name) and child.type.id == "Exception" and not child.name:
                            stats["broad_except_unnamed"] += 1

            elif isinstance(node, ast.ClassDef):
                total_classes += 1

    print("\n=== AST Code Quality Audit ===")
    print(f"  Files scanned: {files_scanned}")
    print(f"  Total lines (non-test): {total_lines}")
    print(f"  Total functions: {total_funcs}")
    print(f"  Total classes: {total_classes}")
    print(f"  Functions >50 lines: {stats['long_func_50+']}")
    print(f"  Functions >100 lines: {stats['long_func_100+']}")
    print(f"  Missing docstrings: {stats['missing_docstring']}")
    print(f"  Missing type hints: {stats['missing_type_hint']}")
    print(f"  Bare except: {stats['bare_except']}")
    print(f"  Broad except unnamed: {stats['broad_except_unnamed']}")

    if long_funcs:
        long_funcs.sort(reverse=True)
        print("\n  Top 15 Long Functions:")
        for length, fpath, name, line in long_funcs[:15]:
            print(f"    {length:4d}  {fpath}:{line}  {name}")

    if missing_docs:
        print("\n  Sample Missing Docstrings (first 10 public):")
        for fpath, name, line in missing_docs[:10]:
            print(f"    {fpath}:{line}  {name}")

    return stats, long_funcs, missing_docs

def import_time_test():
    """测试关键模块导入时间."""
    modules = [
        "gleanchwah.core.agent",
        "gleanchwah.core.orchestrator",
        "gleanchwah.core.memory",
        "gleanchwah.engine.anomaly",
        "gleanchwah.learning.loop",
        "gleanchwah.skills",
        "gleanchwah.cli",
    ]
    print("\n=== Import Time Test ===")
    for mod in modules:
        t0 = time.perf_counter()
        result = subprocess.run(
            [PY, "-c", f"import {mod}"],
            capture_output=True, text=True, timeout=30,
            env={"PYTHONPATH": ".", "PATH": ""}
        )
        elapsed = (time.perf_counter() - t0) * 1000
        status = "OK" if result.returncode == 0 else "FAIL"
        print(f"  {mod:45s} {elapsed:8.1f}ms  {status}")
        if result.returncode != 0:
            print(f"    Error: {result.stderr[:200]}")

def test_count():
    """统计测试文件和用例数."""
    test_files = list(PROJECT.rglob("tests/test_*.py"))
    total_test_lines = 0
    test_func_count = 0
    for f in test_files:
        src = f.read_text(encoding="utf-8")
        total_test_lines += len(src.splitlines())
        try:
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                    test_func_count += 1
        except Exception:
            pass
    print("\n=== Test Suite Stats ===")
    print(f"  Test files: {len(test_files)}")
    print(f"  Test functions: {test_func_count}")
    print(f"  Test lines: {total_test_lines}")

def module_inventory():
    """模块清单统计."""
    modules = collections.Counter()
    for f in PROJECT.rglob("*.py"):
        if "tests" in str(f) or "benchmarks" in str(f):
            continue
        parts = f.parts
        if len(parts) >= 2:
            module = parts[1] if parts[0] == "gleanchwah" else parts[0]
            modules[module] += 1
    print("\n=== Module Inventory ===")
    for mod, count in sorted(modules.items(), key=lambda x: -x[1]):
        print(f"  {mod:30s} {count:4d} files")

if __name__ == "__main__":
    print("=" * 70)
    print("GleanChwah v0.9.2 — Full Quality Audit")
    print("=" * 70)
    run_bandit()
    ast_audit()
    import_time_test()
    test_count()
    module_inventory()
    print("\n" + "=" * 70)
    print("Audit complete.")