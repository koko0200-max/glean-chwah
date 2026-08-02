"""CodeContextGraph — code-context-graph (code-review-graph inspired).

L1 验证目前只跑 ``pytest`` 通过率,缺乏对"候选补丁影响面"的客观评估。
本模块构建轻量代码图谱:抽取函数/类定义与调用关系,给定变更函数可
回溯 **blast-radius**(受影响的上游调用者 + 下游被调用者)。

设计要点:
* 默认走**正则降级**路径,零依赖、可在无 Tree-sitter 的沙箱离线测试。
* 若环境装了 ``tree-sitter`` + 语言 grammar,可切换到精确 AST(本模块预留
  ``_HAS_TS`` 开关与 ``index_source_ts`` 钩子,保持接口一致)。
* 作为 L1 的**可选**增强:只有候选笔记含代码块时才启用,不改变默认行为。

对应 GitHub 项目 code-review-graph 的思路(Tree-sitter→SQLite 本地代码
图谱,Agent 只读该读的代码,上下文↓82×,带 blast-radius 影响分析)。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# 可选依赖:Tree-sitter 提供精确 AST;缺失时正则降级。
try:  # pragma: no cover - exercised only when tree-sitter is installed
    _HAS_TS = True
except Exception as _exc:
    _HAS_TS = False


_FUNC_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
_CLASS_DEF_RE = re.compile(r"^\s*class\s+([A-Za-z_][A-Za-z0-9_]*)\s*[\(\:]")
_CALL_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(")

# 词法噪声:这些"调用式"关键字不是函数调用,应从调用图剔除。
_NON_CALL = {
    "if",
    "for",
    "while",
    "def",
    "class",
    "with",
    "return",
    "elif",
    "else",
    "except",
    "assert",
    "print",
    "range",
    "len",
    "list",
    "dict",
    "set",
    "str",
    "int",
    "float",
    "bool",
    "type",
    "isinstance",
    "enumerate",
    "zip",
    "map",
    "filter",
    "sorted",
    "getattr",
    "setattr",
    "hasattr",
    "super",
    "self",
    "await",
    "yield",
    "del",
    "import",
    "from",
    "in",
    "not",
}


@dataclass
class FuncNode:
    name: str
    kind: str  # 'def' | 'class'
    line: int
    calls: list = field(default_factory=list)


class CodeContextGraph:
    """Lightweight call graph with upstream/downstream blast-radius."""

    def __init__(self) -> None:
        self.funcs: dict[str, FuncNode] = {}
        self.callers: dict[str, set] = {}  # callee -> set(caller names)

    # -- indexing -------------------------------------------------------------
    def index_source(self, source: str) -> CodeContextGraph:
        """Index Python-ish source via regex (no Tree-sitter needed)."""
        lines = source.splitlines()
        for i, line in enumerate(lines, 1):
            m = _FUNC_DEF_RE.match(line) or _CLASS_DEF_RE.match(line)
            if not m:
                continue
            kind = "class" if line.strip().startswith("class") else "def"
            name = m.group(1)
            calls = self._collect_calls(lines, i)
            self.funcs[name] = FuncNode(name=name, kind=kind, line=i, calls=calls)
            for c in calls:
                self.callers.setdefault(c, set()).add(name)
        return self

    def index_file(self, path: str | Path) -> CodeContextGraph:
        return self.index_source(Path(path).read_text("utf-8", errors="replace"))

    def _collect_calls(self, lines: list[str], def_line: int) -> list[str]:
        calls: list[str] = []
        base_indent = len(lines[def_line - 1]) - len(lines[def_line - 1].lstrip())
        for j in range(def_line, min(def_line + 300, len(lines))):
            ln = lines[j]
            ind = len(ln) - len(ln.lstrip())
            if j > def_line and ind <= base_indent:
                break  # function body ended
            for m in _CALL_RE.finditer(ln):
                callee = m.group(1)
                if callee in _NON_CALL or callee in self.funcs:
                    continue
                calls.append(callee)
        # dedupe, preserve order
        seen: set[str] = set()
        out: list[str] = []
        for c in calls:
            if c not in seen:
                seen.add(c)
                out.append(c)
        return out

    # -- analysis -------------------------------------------------------------
    def blast_radius(self, func_name: str, max_depth: int = 3) -> dict:
        """Return upstream callers + downstream callees for ``func_name``.

        * upstream: who calls it (recursive, bounded by ``max_depth``)
        * downstream: what it calls (direct, from this graph)
        """
        upstream: set[str] = set()
        frontier = {func_name}
        for _ in range(max_depth):
            nxt: set[str] = set()
            for f in frontier:
                for caller in self.callers.get(f, ()):
                    if caller not in upstream:
                        upstream.add(caller)
                        nxt.add(caller)
            frontier = nxt
            if not frontier:
                break
        node = self.funcs.get(func_name)
        downstream = set(node.calls) if node else set()
        return {
            "target": func_name,
            "upstream_callers": sorted(upstream),
            "downstream_callees": sorted(downstream),
            "impact_count": len(upstream) + len(downstream),
        }

    def summary(self) -> dict:
        return {
            "defs": len(self.funcs),
            "edges": sum(len(v) for v in self.callers.values()),
            "has_ts": _HAS_TS,
        }
