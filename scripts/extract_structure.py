#!/usr/bin/env python
"""[优化版] 提取 gleanchwah 包所有 Python 文件的代码结构.

改进点：
  - 增加 CLI 参数（argparse）
  - 支持 JSON 输出
  - 支持目录过滤（--include / --exclude）
  - 输出统计信息

用法::

    # 默认（输出人类可读格式）
    python scripts/extract_structure.py

    # JSON 输出
    python scripts/extract_structure.py --json > structure.json

    # 只看类，不看函数
    python scripts/extract_structure.py --classes-only

    # 排除测试目录
    python scripts/extract_structure.py --exclude tests
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent / "gleanchwah"


def extract_info(filepath: Path) -> tuple[str, list, list]:
    """提取单个文件的 docstring / classes / functions."""
    try:
        source = filepath.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError) as e:
        return f"ERROR: {e}", [], []

    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return f"SYNTAX ERROR: {e}", [], []

    module_doc = ast.get_docstring(tree) or ""
    classes: list[dict] = []
    functions: list[dict] = []

    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ClassDef):
            methods = []
            for item in ast.iter_child_nodes(node):
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = [a.arg for a in item.args.args]
                    methods.append({
                        "name": item.name,
                        "args": args,
                        "doc": (ast.get_docstring(item) or "")[:120],
                        "is_async": isinstance(item, ast.AsyncFunctionDef),
                    })
            classes.append({
                "name": node.name,
                "doc": (ast.get_docstring(node) or "")[:200],
                "methods": methods,
            })
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args]
            functions.append({
                "name": node.name,
                "args": args,
                "doc": (ast.get_docstring(node) or "")[:120],
                "is_async": isinstance(node, ast.AsyncFunctionDef),
            })
    return module_doc, classes, functions


def collect_files(root: Path, exclude: list[str]) -> list[Path]:
    """递归收集 Python 文件，应用 exclude 过滤。"""
    files: list[Path] = []
    exclude_parts = set(exclude)
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root)
        if any(part in exclude_parts for part in rel.parts):
            continue
        if "__pycache__" in rel.parts:
            continue
        files.append(path)
    return files


def to_text_report(data: list[dict]) -> str:
    """格式化为人类可读文本。"""
    lines = []
    for entry in data:
        if entry.get("error"):
            lines.append(f"### FILE: {entry['path']}")
            lines.append(f"ERROR: {entry['error']}")
            lines.append("")
            continue
        lines.append(f"### FILE: {entry['path']}")
        if entry.get("doc"):
            lines.append(f"DOC: {entry['doc'][:200]}")
        for cls in entry["classes"]:
            lines.append(f"  CLASS: {cls['name']} | {cls['doc'][:150]}")
            for m in cls["methods"]:
                if m["name"].startswith("_"):
                    continue
                arg_str = ", ".join(m["args"])
                async_tag = " (async)" if m["is_async"] else ""
                lines.append(f"    METHOD: {m['name']}({arg_str}){async_tag} | {m['doc'][:100]}")
        for f in entry["functions"]:
            if f["name"].startswith("_"):
                continue
            arg_str = ", ".join(f["args"])
            async_tag = " (async)" if f["is_async"] else ""
            lines.append(f"  FUNC: {f['name']}({arg_str}){async_tag} | {f['doc'][:100]}")
        lines.append("")
    return "\n".join(lines)


def to_json_report(data: list[dict]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract Python code structure")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT,
                       help=f"扫描根目录（默认 {DEFAULT_ROOT}）")
    parser.add_argument("--exclude", nargs="+", default=["tests"],
                       help="排除的目录名（默认 tests）")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    parser.add_argument("--classes-only", action="store_true",
                       help="只输出类（不输出模块级函数）")
    args = parser.parse_args()

    if not args.root.is_dir():
        print(f"ERROR: 目录不存在: {args.root}", file=sys.stderr)
        return 1

    files = collect_files(args.root, args.exclude)
    data: list[dict] = []
    total_classes = 0
    total_functions = 0
    total_methods = 0

    for pf in files:
        rel = pf.relative_to(args.root.parent)
        mod_doc, classes, functions = extract_info(pf)
        if mod_doc.startswith("ERROR") or mod_doc.startswith("SYNTAX"):
            data.append({"path": str(rel), "error": mod_doc})
            continue

        if args.classes_only:
            functions = []  # 丢弃模块级函数

        total_classes += len(classes)
        total_functions += len(functions)
        total_methods += sum(len(c["methods"]) for c in classes)

        data.append({
            "path": str(rel),
            "doc": mod_doc[:200],
            "classes": classes,
            "functions": functions,
        })

    if args.json:
        print(to_json_report(data))
    else:
        print(to_text_report(data))
        # 打印统计
        print("=" * 60)
        print(f"  Files: {len(files)}")
        print(f"  Classes: {total_classes}")
        print(f"  Methods: {total_methods}")
        print(f"  Module-level functions: {total_functions}")
        print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())