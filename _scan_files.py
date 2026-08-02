"""全量文件扫描：文件树 + 类型 + 行数 + 引用分析 + 孤立文件标记"""
from __future__ import annotations

import ast
import collections
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(r"D:\GleanChwah0.9.2\glean-chwah")
EXCLUDE_DIRS = {
    ".git", "node_modules", "dist", "build", "__pycache__",
    ".tmp", ".codeartsdoer", "ui_dist", ".pytest_cache",
    "electron_test_pkg", ".ruff_cache", ".venv", "venv",
    "dist_runtime", "python-embed", "site-packages",
    ".eggs", ".tox", "htmlcov", ".coverage", "eggs",
}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".pyd", ".so", ".dll", ".exe"}
OUTPUT = pathlib.Path(r"D:\桌面整理\我的桌面\GleanChwah_全量文件扫描基线清单.md")

# ── 1. 收集文件 ────────────────────────────────────────────────────────

def should_exclude(path: pathlib.Path) -> bool:
    parts = path.parts
    for exc in EXCLUDE_DIRS:
        if exc in parts:
            return True
    if path.suffix in EXCLUDE_SUFFIXES:
        return True
    return False

def classify(path: pathlib.Path) -> str:
    name = path.name
    suffix = path.suffix
    parent = path.parent.name

    if "test" in name.lower() and suffix == ".py":
        return "测试"
    if suffix == ".py":
        return "源码"
    if suffix in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        return "源码"
    if suffix in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env"}:
        return "配置"
    if suffix in {".md", ".rst", ".txt", ".adoc"}:
        return "文档"
    if suffix in {".html", ".css", ".scss", ".less", ".svg"}:
        return "资源"
    if suffix in {".png", ".jpg", ".jpeg", ".gif", ".ico", ".bmp", ".webp"}:
        return "资源"
    if suffix in {".sh", ".bat", ".ps1"}:
        return "配置"
    if suffix in {".lock", ".txt"}:
        return "配置"
    if name in {".gitignore", ".dockerignore", ".env.example", ".env.example.docker", ".editorconfig"}:
        return "配置"
    if suffix == ".py":
        return "源码"
    return "其他"

def count_lines(path: pathlib.Path) -> int:
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return sum(1 for _ in f)
    except Exception:
        return 0

# 收集所有文件
all_files: list[pathlib.Path] = []
for p in ROOT.rglob("*"):
    if p.is_file() and not should_exclude(p):
        all_files.append(p)

all_files.sort()

# ── 2. 引用分析 ────────────────────────────────────────────────────────

# 构建 Python 模块名 → 文件路径 映射
py_modules: dict[str, pathlib.Path] = {}
for p in all_files:
    if p.suffix == ".py":
        rel = p.relative_to(ROOT)
        parts = list(rel.parts)
        if parts[-1] == "__init__.py":
            module = ".".join(parts[:-1])
        else:
            parts[-1] = parts[-1][:-3]  # remove .py
            module = ".".join(parts)
        py_modules[module] = p
        # 也注册短名
        short = parts[-1] if parts[-1] != "__init__" else (parts[-2] if len(parts) > 1 else "")
        if short:
            py_modules.setdefault(short, p)

# 分析每个 Python 文件的 import
referenced_by: dict[pathlib.Path, set[pathlib.Path]] = collections.defaultdict(set)

def extract_py_imports(path: pathlib.Path) -> set[str]:
    """提取 Python 文件中所有导入的模块名"""
    imports: set[str] = set()
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module)
                    # 也添加完整路径
                    for alias in node.names:
                        imports.add(f"{node.module}.{alias.name}")
                for alias in node.names:
                    imports.add(alias.name)
    except Exception:
        # 降级到正则
        try:
            source = path.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"^\s*(?:from\s+([\w.]+)\s+)?import\s+([\w.,\s]+)", source, re.MULTILINE):
                if m.group(1):
                    imports.add(m.group(1))
                for part in m.group(2).split(","):
                    part = part.strip().split(" as ")[0].strip()
                    if part:
                        imports.add(part)
        except Exception:
            pass
    return imports

def extract_js_imports(path: pathlib.Path) -> set[str]:
    """提取 JS/TS 文件中导入的模块/路径"""
    imports: set[str] = set()
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
        # ES6 import
        for m in re.finditer(r"import\s+.*?from\s+['\"]([^'\"]+)['\"]", source):
            imports.add(m.group(1))
        # require
        for m in re.finditer(r"require\s*\(\s*['\"]([^'\"]+)['\"]\s*\)", source):
            imports.add(m.group(1))
    except Exception:
        pass
    return imports

# 构建引用图
all_file_set = set(all_files)
for p in all_files:
    if p.suffix == ".py":
        imp_names = extract_py_imports(p)
        for name in imp_names:
            # 尝试精确匹配
            if name in py_modules and py_modules[name] != p:
                referenced_by[py_modules[name]].add(p)
            # 尝试前缀匹配（包导入）
            for mod, mod_path in py_modules.items():
                if mod.startswith(name + ".") and mod_path != p:
                    referenced_by[mod_path].add(p)
    elif p.suffix in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        imp_names = extract_js_imports(p)
        for name in imp_names:
            if name.startswith("."):
                # 相对路径
                target = (p.parent / name).resolve()
                for suffix in ["", ".js", ".jsx", ".ts", ".tsx", ".mjs", "/index.js", "/index.ts"]:
                    candidate = pathlib.Path(str(target) + suffix)
                    if candidate in all_file_set and candidate != p:
                        referenced_by[candidate].add(p)

# 特殊入口文件标记
ENTRY_FILES = {
    "gleanchwah/cli.py",
    "gleanchwah/__init__.py",
    "gleanchwah/api.py",
    "desktop/server/api.py",
    "desktop/main.js",
    "package.json",
    "pyproject.toml",
    "Dockerfile",
    "docker-compose.yml",
}

# ── 3. 生成报告 ────────────────────────────────────────────────────────

lines: list[str] = []
lines.append("# 拾遗 (GleanChwah) v0.9.2 — 全量文件扫描基线清单")
lines.append("")
lines.append(f"**扫描日期**: 2026-08-01")
lines.append(f"**项目根目录**: `{ROOT}`")
lines.append(f"**排除目录**: {', '.join(sorted(EXCLUDE_DIRS))}")
lines.append("")

# 统计
type_counts = collections.Counter()
type_lines = collections.Counter()
for p in all_files:
    t = classify(p)
    type_counts[t] += 1
    type_lines[t] += count_lines(p)

total_lines = sum(type_lines.values())

lines.append("## 一、统计概览")
lines.append("")
lines.append("| 类型 | 文件数 | 代码行数 |")
lines.append("|------|--------|---------|")
for t in ["源码", "测试", "配置", "文档", "资源", "其他"]:
    if type_counts[t] > 0:
        lines.append(f"| {t} | {type_counts[t]} | {type_lines[t]:,} |")
lines.append(f"| **合计** | **{len(all_files)}** | **{total_lines:,}** |")
lines.append("")

# 孤立文件
orphan_files: list[pathlib.Path] = []
for p in all_files:
    rel = str(p.relative_to(ROOT)).replace("\\", "/")
    if rel in ENTRY_FILES:
        continue
    if classify(p) in ("文档", "资源", "配置"):
        continue  # 文档/资源/配置不要求被引用
    if p.suffix not in {".py", ".js", ".jsx", ".ts", ".tsx"}:
        continue
    if p not in referenced_by or len(referenced_by[p]) == 0:
        # 检查是否是 __init__.py（包标记，不需要被直接引用）
        if p.name == "__init__.py":
            continue
        # 检查是否是测试文件（测试由pytest发现，不需要被引用）
        if "test" in p.name.lower() or "tests" in str(p.relative_to(ROOT)):
            continue
        orphan_files.append(p)

lines.append("## 二、孤立文件清单（源码文件未被任何文件引用）")
lines.append("")
if orphan_files:
    lines.append(f"共 **{len(orphan_files)}** 个孤立文件：")
    lines.append("")
    lines.append("| # | 文件路径 | 类型 | 行数 |")
    lines.append("|---|---------|------|------|")
    for i, p in enumerate(orphan_files, 1):
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        lines.append(f"| {i} | `{rel}` | {classify(p)} | {count_lines(p)} |")
else:
    lines.append("无孤立文件。")
lines.append("")

# 目录树
lines.append("## 三、完整文件树（按目录结构）")
lines.append("")
lines.append("")

def build_tree(files: list[pathlib.Path], root: pathlib.Path) -> list[str]:
    """构建目录树文本"""
    tree: dict = {}
    for p in files:
        rel = p.relative_to(root)
        parts = rel.parts
        node = tree
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node.setdefault("__files__", []).append(parts[-1])

    result: list[str] = []

    def render(node: dict, prefix: str, name: str):
        if name:
            result.append(f"{prefix}{name}/")
        sub_prefix = prefix + "  "
        items = sorted(node.keys())
        for i, key in enumerate(items):
            if key == "__files__":
                continue
            is_last = (i == len([k for k in items if k != "__files__"]) - 1)
            connector = "└── " if is_last else "├── "
            child = node[key]
            result.append(f"{sub_prefix}{connector}{key}/")
            child_prefix = sub_prefix + ("    " if is_last else "│   ")
            # Render files in this dir
            file_list = sorted(child.get("__files__", []))
            sub_items = sorted([k for k in child.keys() if k != "__files__"])
            for j, fn in enumerate(file_list):
                fn_last = (j == len(file_list) - 1) and not sub_items
                fn_connector = "└── " if fn_last else "├── "
                result.append(f"{child_prefix}{fn_connector}{fn}")
            for j, sk in enumerate(sub_items):
                sk_last = (j == len(sub_items) - 1)
                sk_connector = "└── " if sk_last else "├── "
                result.append(f"{child_prefix}{sk_connector}{sk}/")
                sk_prefix = child_prefix + ("    " if sk_last else "│   ")
                # This is getting complex, let's just use a simpler approach
                sub_child = child[sk]
                sub_file_list = sorted(sub_child.get("__files__", []))
                for k, sfn in enumerate(sub_file_list):
                    sfn_last = (k == len(sub_file_list) - 1)
                    sfn_connector = "└── " if sfn_last else "├── "
                    result.append(f"{sk_prefix}{sfn_connector}{sfn}")

    # Simpler approach: just list by directory
    dir_map: dict[pathlib.Path, list[pathlib.Path]] = collections.defaultdict(list)
    for p in files:
        dir_map[p.parent].append(p)

    sorted_dirs = sorted(dir_map.keys(), key=lambda x: str(x.relative_to(root)))

    for d in sorted_dirs:
        rel = d.relative_to(root)
        rel_str = str(rel).replace("\\", "/") if str(rel) != "." else "."
        result.append(f"### {rel_str}/")
        result.append("")
        result.append("| 文件名 | 类型 | 行数 | 被引用数 | 入口? |")
        result.append("|--------|------|------|----------|-------|")
        for f in sorted(dir_map[d]):
            fname = f.name
            ftype = classify(f)
            flines = count_lines(f)
            ref_count = len(referenced_by.get(f, set()))
            rel_f = str(f.relative_to(root)).replace("\\", "/")
            is_entry = "✅" if rel_f in ENTRY_FILES else ""
            orphan = " ⚠️孤立" if f in orphan_files else ""
            result.append(f"| `{fname}` | {ftype} | {flines} | {ref_count} | {is_entry}{orphan} |")
        result.append("")

    return result

tree_lines = build_tree(all_files, ROOT)
lines.extend(tree_lines)

# 引用详情（被引用最多的文件 Top 30）
lines.append("## 四、高引用文件 Top 30（被最多文件引用）")
lines.append("")
lines.append("| # | 文件路径 | 被引用数 | 类型 |")
lines.append("|---|---------|---------|------|")
sorted_refs = sorted(referenced_by.items(), key=lambda x: len(x[1]), reverse=True)
for i, (p, refs) in enumerate(sorted_refs[:30], 1):
    rel = str(p.relative_to(ROOT)).replace("\\", "/")
    lines.append(f"| {i} | `{rel}` | {len(refs)} | {classify(p)} |")
lines.append("")

# 写入文件
OUTPUT.parent.mkdir(parents=True, exist_ok=True)
OUTPUT.write_text("\n".join(lines), encoding="utf-8")
print(f"报告已写入: {OUTPUT}")
print(f"总文件数: {len(all_files)}")
print(f"孤立文件数: {len(orphan_files)}")
for t in ["源码", "测试", "配置", "文档", "资源", "其他"]:
    if type_counts[t] > 0:
        print(f"  {t}: {type_counts[t]} 文件, {type_lines[t]:,} 行")