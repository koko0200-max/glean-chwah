"""CodeGraph — B1 代码结构图检索。

借鉴 code-review-graph (MIT, 20.2K Star)：
Tree-sitter 构建代码依赖图，爆炸半径分析，增量更新。
"""

from __future__ import annotations

import hashlib
import logging
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class CodeNode:
    """代码图节点。"""

    id: str
    name: str
    type: str  # "function" / "class" / "import" / "file"
    file: str
    line: int = 0
    content_hash: str = ""


@dataclass
class CodeEdge:
    """代码图边。"""

    source: str
    target: str
    type: str  # "calls" / "imports" / "inherits" / "defined_in"
    confidence: str = "EXTRACTED"  # EXTRACTED / INFERRED / AMBIGUOUS


class CodeGraph:
    """代码结构图：构建+查询+爆炸半径分析。

    Usage::

        graph = CodeGraph()
        graph.build_from_directory(Path("src"))
        impacted = graph.blast_radius("src/main.py")
    """

    def __init__(self) -> None:
        self._nodes: dict[str, CodeNode] = {}
        self._edges: list[CodeEdge] = []
        self._callers: dict[str, list[str]] = defaultdict(list)
        self._callees: dict[str, list[str]] = defaultdict(list)

    def add_node(self, node: CodeNode) -> None:
        self._nodes[node.id] = node

    def add_edge(self, edge: CodeEdge) -> None:
        self._edges.append(edge)
        if edge.type == "calls":
            self._callers[edge.target].append(edge.source)
            self._callees[edge.source].append(edge.target)

    def blast_radius(self, file_path: str, max_hops: int = 3) -> list[str]:
        """爆炸半径分析：从文件出发，找到所有受影响的文件。"""
        impacted: set[str] = {file_path}
        frontier = [file_path]
        for _ in range(max_hops):
            next_frontier: list[str] = []
            for f in frontier:
                for node_id, node in self._nodes.items():
                    if node.file == f:
                        for caller_id in self._callers.get(node_id, []):
                            caller = self._nodes.get(caller_id)
                            if caller and caller.file not in impacted:
                                impacted.add(caller.file)
                                next_frontier.append(caller.file)
            frontier = next_frontier
            if not frontier:
                break
        return list(impacted - {file_path})

    def get_dependencies(self, file_path: str) -> list[str]:
        """获取文件的直接依赖。"""
        deps: set[str] = set()
        for node in self._nodes.values():
            if node.file == file_path:
                for callee_id in self._callees.get(node.id, []):
                    callee = self._nodes.get(callee_id)
                    if callee and callee.file != file_path:
                        deps.add(callee.file)
        return list(deps)

    @staticmethod
    def _hash_content(content: str) -> str:
        return hashlib.sha256(content.encode()).hexdigest()

    def build_from_file(self, file_path: Path) -> None:
        """从单个 Python 文件构建图节点（简化版，不依赖 tree-sitter）。"""
        try:
            content = file_path.read_text(encoding="utf-8")
            import ast

            tree = ast.parse(content)
            file_str = str(file_path)

            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    node_id = f"{file_str}:{node.name}:{node.lineno}"
                    self.add_node(
                        CodeNode(
                            id=node_id,
                            name=node.name,
                            type="function",
                            file=file_str,
                            line=node.lineno,
                            content_hash=self._hash_content(content),
                        )
                    )
                elif isinstance(node, ast.ClassDef):
                    node_id = f"{file_str}:{node.name}:{node.lineno}"
                    self.add_node(
                        CodeNode(
                            id=node_id,
                            name=node.name,
                            type="class",
                            file=file_str,
                            line=node.lineno,
                            content_hash=self._hash_content(content),
                        )
                    )
        except Exception as e:
            logger.warning("Failed to parse %s: %s", file_path, e)

    def build_from_directory(self, root: Path, suffix: str = ".py") -> None:
        """从目录构建代码图。"""
        for f in root.rglob(f"*{suffix}"):
            self.build_from_file(f)

    @property
    def node_count(self) -> int:
        return len(self._nodes)

    @property
    def edge_count(self) -> int:
        return len(self._edges)


__all__ = ["CodeGraph", "CodeNode", "CodeEdge"]
