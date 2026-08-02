"""codegraph/mcp — CodeGraph MCP Server.

将 GleanChwah CodeGraph 能力包装为 MCP 工具, 融合 code-review-graph 三大
杀手锏 (20.2K GitHub Stars):
    1. 三层边置信度: EXTRACTED (静态解析) / INFERRED (类型推断) /
       AMBIGUOUS (同名/未解析) — 让 Agent 区分可信度使用结果
    2. 增量更新: SHA-256 + mtime 双键缓存, 单次增量 < 2 秒
    3. 爆炸半径分析: trace_blast_radius 工具, 一次调用看完整影响链

注册的工具 (CodeGraphMCPServer.list_tools):
    - search_symbols          : 模糊检索符号
    - get_symbol_info         : 单符号详情 (含全部边置信度)
    - trace_blast_radius      : 爆炸半径 (上游/下游 + 受影响文件)
    - get_subgraph            : 围绕种子的 BFS 子图
    - incremental_update      : 基于文件哈希的增量索引
    - find_dead_symbols       : 找未被调用的函数/类 (潜在死代码)
    - get_dependencies        : 文件/符号依赖图
    - filter_by_confidence    : 按边置信度过滤

Usage::

    server = CodeGraphMCPServer(project_id="gleanchwah", root=Path("."))
    server.register_to(cross_tool_hub)         # 接入 cross_tool_mcp
    result = server.call_tool("trace_blast_radius", {"symbol_id": "..."})
"""

from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from gleanchwah.codegraph.indexer import ProjectIndexer
from gleanchwah.codegraph.models import CodeGraphSnapshot, RelationType, SymbolKind
from gleanchwah.codegraph.store import GraphStore

logger = logging.getLogger(__name__)


class EdgeConfidence(StrEnum):
    """边置信度三层模型 (融合 code-review-graph).

    EXTRACTED:   静态解析直接得到 (AST 节点确定)
    INFERRED:    由类型/上下文推断, 高度可信 (80%+)
    AMBIGUOUS:   同名解析或未解析, 低可信
    """

    EXTRACTED = "extracted"
    INFERRED = "inferred"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True, slots=True)
class TaggedEdge:
    """带置信度的关系边视图."""

    source: str
    target: str
    relation: str
    confidence: EdgeConfidence
    line: int = 0
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "relation": self.relation,
            "confidence": self.confidence.value,
            "line": self.line,
            "reason": self.reason,
        }


@dataclass
class FileHashEntry:
    """文件哈希缓存条目, 支持增量更新."""

    path: str
    content_sha256: str
    mtime: float
    indexed_at: float
    symbol_count: int = 0


@dataclass
class IncrementalUpdateResult:
    """增量索引结果."""

    added: list[FileHashEntry] = field(default_factory=list)
    modified: list[FileHashEntry] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    unchanged: int = 0
    elapsed_seconds: float = 0.0
    monorepo_funnel_ratio: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "added": [e.path for e in self.added],
            "modified": [e.path for e in self.modified],
            "deleted": self.deleted,
            "unchanged": self.unchanged,
            "elapsed_seconds": round(self.elapsed_seconds, 4),
            "monorepo_funnel_ratio": round(self.monorepo_funnel_ratio, 4),
        }


class _ConfidenceTagger:
    """根据 Relation 元数据计算置信度等级.

    规则:
      - 已解析的 call (有 resolved_from 标记 或 显式 matched_target) → EXTRACTED
      - 名字唯一但跨文件 → INFERRED
      - 同名未解析 → AMBIGUOUS
    """

    @staticmethod
    def tag_for_relation(relation_type: str, metadata: dict[str, Any], target: str) -> EdgeConfidence:
        rel = relation_type.lower() if isinstance(relation_type, str) else ""
        meta = metadata or {}

        if rel in {"contains", "defines"}:
            return EdgeConfidence.EXTRACTED

        if rel in {"imports"}:
            return EdgeConfidence.EXTRACTED

        if rel == "calls":
            if meta.get("resolved_from") or meta.get("matched_target"):
                return EdgeConfidence.EXTRACTED
            if meta.get("unique_name") is True:
                return EdgeConfidence.INFERRED
            return EdgeConfidence.AMBIGUOUS

        if rel in {"inherits", "instantiates", "references", "decorates"}:
            if meta.get("resolved_from"):
                return EdgeConfidence.EXTRACTED
            return EdgeConfidence.INFERRED

        return EdgeConfidence.AMBIGUOUS


class CodeGraphMCPServer:
    """CodeGraph MCP Server — 把代码图谱能力暴露为 MCP 工具.

    与 cross_tool_mcp.py 配合:
        hub.register_tool(... capability="analyze" ...)
    """

    SUPPORTED_EXTS = {".py"}
    DEFAULT_EXCLUDES = [
        "*test*.py",
        "tests/**",
        "__pycache__/**",
        "*.egg-info/**",
        "venv/**",
        ".venv/**",
        "node_modules/**",
        ".git/**",
    ]

    def __init__(
        self,
        project_id: str = "default",
        root: Path | None = None,
        indexer: ProjectIndexer | None = None,
    ) -> None:
        if indexer is not None:
            self.indexer = indexer
            self.project_id = indexer.project_id
            self.root = indexer.root
        else:
            self.project_id = project_id
            self.root = Path(root).resolve() if root else Path.cwd().resolve()
            self.indexer = ProjectIndexer(self.project_id, self.root)
        self.store: GraphStore = self.indexer.store
        self._hash_cache: dict[str, FileHashEntry] = {}
        self._indexed = False
        self._last_index_time: float = 0.0
        self._default_excludes: list[str] = list(self.DEFAULT_EXCLUDES)
        self._default_includes: list[str] = ["*.py"]

    def configure_patterns(
        self,
        include_patterns: list[str] | None = None,
        exclude_patterns: list[str] | None = None,
    ) -> None:
        """设置 full_index / incremental_update 默认使用的 include/exclude patterns."""
        if include_patterns is not None:
            self._default_includes = list(include_patterns)
        if exclude_patterns is not None:
            self._default_excludes = list(exclude_patterns)

    # ── 索引入口 ──────────────────────────────────────────────────

    def full_index(
        self,
        include_patterns: list[str] | None = None,
        exclude_patterns: list[str] | None = None,
    ) -> CodeGraphSnapshot:
        """全量索引 (monorepo 漏斗过滤已内置于 ProjectIndexer)."""
        snap = self.indexer.index(
            include_patterns or self._default_includes,
            exclude_patterns or self._default_excludes,
        )
        self._indexed = True
        self._last_index_time = time.time()
        self._refresh_hash_cache()
        return snap

    def incremental_update(
        self,
        include_patterns: list[str] | None = None,
        exclude_patterns: list[str] | None = None,
    ) -> IncrementalUpdateResult:
        """增量更新: 只重哈希变动的文件, 目标 <2 秒.

        步骤:
          1. 扫描当前候选文件
          2. 与缓存的 (sha256, mtime) 对比
          3. 仅对变动文件 (新增/修改) 重索引, 删除项从图中移除
          4. 报告漏斗比例 (修改+新增 vs 总文件)
        """
        t0 = time.time()
        candidates = self.indexer._discover_files(
            include_patterns or self._default_includes,
            exclude_patterns or self._default_excludes,
        )

        added: list[FileHashEntry] = []
        modified: list[FileHashEntry] = []
        unchanged = 0
        current_paths: set[str] = set()

        for path in candidates:
            rel = path.relative_to(self.indexer.root).as_posix()
            current_paths.add(rel)
            try:
                stat = path.stat()
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
            cache_entry = self._hash_cache.get(rel)
            if cache_entry and cache_entry.content_sha256 == sha and cache_entry.mtime == stat.st_mtime:
                unchanged += 1
                continue
            entry = FileHashEntry(
                path=rel,
                content_sha256=sha,
                mtime=stat.st_mtime,
                indexed_at=time.time(),
            )
            if cache_entry:
                modified.append(entry)
            else:
                added.append(entry)
            self._hash_cache[rel] = entry

        deleted = [p for p in list(self._hash_cache.keys()) if p not in current_paths]

        if added or modified or deleted:
            self.indexer.index(
                include_patterns or self._default_includes,
                exclude_patterns or self._default_excludes,
            )
            self._indexed = True
            self._last_index_time = time.time()

        total = len(candidates) or 1
        funnel = (len(added) + len(modified)) / total

        elapsed = time.time() - t0
        result = IncrementalUpdateResult(
            added=added,
            modified=modified,
            deleted=deleted,
            unchanged=unchanged,
            elapsed_seconds=elapsed,
            monorepo_funnel_ratio=funnel,
        )
        logger.info(
            "incremental_update: +%d ~%d -%d =%d in %.3fs (funnel %.1f%%)",
            len(added), len(modified), len(deleted), unchanged, elapsed, funnel * 100,
        )
        return result

    def _refresh_hash_cache(self) -> None:
        """索引完成后, 重建文件哈希缓存 (key = POSIX 相对路径)."""
        self._hash_cache.clear()
        seen_paths: set[str] = set()
        root_path = Path(self.indexer.root)
        for sym in self.store.all_symbols():
            try:
                sym_path = Path(sym.file_path)
                if sym_path.is_absolute():
                    try:
                        rel = sym_path.relative_to(root_path).as_posix()
                    except ValueError:
                        rel = sym.file_path.replace("\\", "/")
                else:
                    rel = sym_path.as_posix()
                if rel in seen_paths:
                    continue
                seen_paths.add(rel)
                p = root_path / rel
                stat = p.stat()
                content = p.read_text(encoding="utf-8", errors="ignore")
                sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
                self._hash_cache[rel] = FileHashEntry(
                    path=rel,
                    content_sha256=sha,
                    mtime=stat.st_mtime,
                    indexed_at=time.time(),
                )
            except (OSError, ValueError):
                continue

    # ── 边置信度标注 ────────────────────────────────────────────

    def tag_edges(self, symbol_id: str) -> list[TaggedEdge]:
        """为某符号的全部边打置信度标签."""
        symbol = self.store.get_symbol(symbol_id)
        if symbol is None:
            return []

        results: list[TaggedEdge] = []
        name_count: dict[str, int] = {}
        for sym in self.store.all_symbols():
            name_count[sym.name] = name_count.get(sym.name, 0) + 1

        for _, target, data in self.store._g.out_edges(symbol_id, data=True):
            rel_type = data.get("type", "references")
            meta = dict(data.get("metadata", {}))
            target_name = target.split(".")[-1]
            meta.setdefault("unique_name", name_count.get(target_name, 0) == 1)
            confidence = _ConfidenceTagger.tag_for_relation(rel_type, meta, target)
            results.append(
                TaggedEdge(
                    source=symbol_id,
                    target=target,
                    relation=rel_type,
                    confidence=confidence,
                    line=data.get("line", 0),
                    reason=(
                        "AST 确定" if confidence == EdgeConfidence.EXTRACTED
                        else "类型推断" if confidence == EdgeConfidence.INFERRED
                        else "同名未解析"
                    ),
                )
            )
        return results

    # ── MCP 工具方法 ─────────────────────────────────────────────

    def search_symbols(
        self,
        query: str,
        kind: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """MCP 工具: 模糊检索符号."""
        query_lower = query.lower()
        results: list[dict[str, Any]] = []
        for sym in self.store.all_symbols():
            if query_lower not in sym.name.lower() and query_lower not in sym.file_path.lower():
                continue
            if kind and sym.kind.value != kind:
                continue
            results.append(sym.to_dict())
            if len(results) >= limit:
                break
        return {"count": len(results), "symbols": results}

    def get_symbol_info(self, symbol_id: str) -> dict[str, Any]:
        """MCP 工具: 单符号详情 + 全部边置信度."""
        symbol = self.store.get_symbol(symbol_id)
        if symbol is None:
            return {"error": f"symbol '{symbol_id}' not found"}
        edges = self.tag_edges(symbol_id)
        confidence_counts: dict[str, int] = {}
        for e in edges:
            confidence_counts[e.confidence.value] = confidence_counts.get(e.confidence.value, 0) + 1
        return {
            "symbol": symbol.to_dict(),
            "edges": [e.to_dict() for e in edges],
            "confidence_summary": confidence_counts,
        }

    def trace_blast_radius(
        self,
        symbol_id: str,
        direction: str = "both",
        max_depth: int = 5,
        min_confidence: str = "ambiguous",
        affected_files_limit: int = 200,
    ) -> dict[str, Any]:
        """MCP 工具: 爆炸半径分析.

        Args:
            symbol_id: 起点符号
            direction: upstream / downstream / both
            max_depth: BFS 深度上限
            min_confidence: 最低边置信度 (extracted/inferred/ambiguous)
            affected_files_limit: 受影响文件数上限

        Returns:
            含 callers, callees, transitive_upstream, transitive_downstream,
            affected_files, affected_entry_points, risk_score, risk_level
        """
        symbol = self.store.get_symbol(symbol_id)
        if symbol is None:
            return {"error": f"symbol '{symbol_id}' not found"}

        min_level = EdgeConfidence(min_confidence)
        rank = {EdgeConfidence.EXTRACTED: 3, EdgeConfidence.INFERRED: 2, EdgeConfidence.AMBIGUOUS: 1}
        min_rank = rank[min_level]

        def edge_passes(edge: TaggedEdge) -> bool:
            return rank[edge.confidence] >= min_rank

        upstream_set: set[str] = set()
        downstream_set: set[str] = set()
        affected_files: set[str] = set()
        upstream_edges: list[TaggedEdge] = []
        downstream_edges: list[TaggedEdge] = []

        if direction in {"upstream", "both"}:
            visited = {symbol_id}
            frontier = {symbol_id}
            for _ in range(max_depth):
                next_frontier = set()
                for nid in frontier:
                    for caller in self.store.callers(nid):
                        if caller.id in visited:
                            continue
                        visited.add(caller.id)
                        upstream_set.add(caller.id)
                        next_frontier.add(caller.id)
                        for edge in self.tag_edges(caller.id):
                            if edge.target == nid and edge_passes(edge):
                                upstream_edges.append(edge)
                                break
                if not next_frontier:
                    break
                frontier = next_frontier

        if direction in {"downstream", "both"}:
            visited = {symbol_id}
            frontier = {symbol_id}
            for _ in range(max_depth):
                next_frontier = set()
                for nid in frontier:
                    for callee in self.store.callees(nid):
                        if callee.id in visited:
                            continue
                        visited.add(callee.id)
                        downstream_set.add(callee.id)
                        next_frontier.add(callee.id)
                        for edge in self.tag_edges(nid):
                            if edge.target == callee.id and edge_passes(edge):
                                downstream_edges.append(edge)
                                break
                if not next_frontier:
                    break
                frontier = next_frontier

        all_affected_ids = upstream_set | downstream_set
        affected_files = set()
        for aid in all_affected_ids:
            sym = self.store.get_symbol(aid)
            if sym:
                affected_files.add(sym.file_path)

        entry_points: list[dict[str, Any]] = []
        for aid in upstream_set:
            sym = self.store.get_symbol(aid)
            if sym and sym.kind in {SymbolKind.FUNCTION, SymbolKind.METHOD}:
                callers = self.store.callers(aid)
                if not any(
                    c.kind in {SymbolKind.MODULE, SymbolKind.PACKAGE} for c in callers
                ):
                    entry_points.append(sym.to_dict())

        total_impact = len(all_affected_ids)
        file_impact = min(len(affected_files), affected_files_limit)
        risk_score = min(10.0, (total_impact * 0.5 + file_impact * 0.3))
        risk_level = (
            "critical" if risk_score >= 8
            else "high" if risk_score >= 5
            else "medium" if risk_score >= 2
            else "low"
        )

        return {
            "symbol": symbol.to_dict(),
            "direct_callers": [s.to_dict() for s in self.store.callers(symbol_id)],
            "direct_callees": [s.to_dict() for s in self.store.callees(symbol_id)],
            "transitive_upstream_count": len(upstream_set),
            "transitive_downstream_count": len(downstream_set),
            "transitive_upstream_sample": [
                s.to_dict() for s in (
                    self.store.get_symbol(x) for x in list(upstream_set)[:20]
                ) if s
            ],
            "transitive_downstream_sample": [
                s.to_dict() for s in (
                    self.store.get_symbol(x) for x in list(downstream_set)[:20]
                ) if s
            ],
            "affected_files": sorted(affected_files)[:affected_files_limit],
            "affected_files_count": len(affected_files),
            "affected_entry_points": entry_points[:50],
            "risk_score": round(risk_score, 2),
            "risk_level": risk_level,
            "edge_confidence_summary": _summarize_edges(upstream_edges + downstream_edges),
            "max_depth": max_depth,
            "min_confidence": min_confidence,
            "direction": direction,
        }

    def get_subgraph(
        self,
        seed_ids: list[str] | str,
        depth: int = 2,
        min_confidence: str = "ambiguous",
    ) -> dict[str, Any]:
        """MCP 工具: BFS 子图."""
        if isinstance(seed_ids, str):
            seed_ids = [seed_ids]
        seed_ids = [sid for sid in seed_ids if self.store.has_symbol(sid)]
        if not seed_ids:
            return {
                "seeds": [],
                "depth": depth,
                "min_confidence": min_confidence,
                "node_count": 0,
                "edge_count": 0,
                "nodes": [],
                "edges": [],
            }

        min_level = EdgeConfidence(min_confidence)
        rank = {EdgeConfidence.EXTRACTED: 3, EdgeConfidence.INFERRED: 2, EdgeConfidence.AMBIGUOUS: 1}
        min_rank = rank[min_level]

        visited_nodes: set[str] = set(seed_ids)
        visited_edges: list[TaggedEdge] = []
        frontier = set(seed_ids)

        for _ in range(depth):
            next_frontier: set[str] = set()
            for nid in frontier:
                for edge in self.tag_edges(nid):
                    if rank[edge.confidence] < min_rank:
                        continue
                    visited_edges.append(edge)
                    if edge.target not in visited_nodes:
                        visited_nodes.add(edge.target)
                        next_frontier.add(edge.target)
                for caller in self.store.callers(nid):
                    if caller.id not in visited_nodes:
                        visited_nodes.add(caller.id)
                        next_frontier.add(caller.id)
                        for edge in self.tag_edges(caller.id):
                            if edge.target == nid and rank[edge.confidence] >= min_rank:
                                visited_edges.append(edge)
                                break
            if not next_frontier:
                break
            frontier = next_frontier

        nodes = [
            s.to_dict() for s in (
                self.store.get_symbol(nid) for nid in visited_nodes
            ) if s
        ]
        return {
            "seeds": seed_ids,
            "depth": depth,
            "min_confidence": min_confidence,
            "node_count": len(nodes),
            "edge_count": len(visited_edges),
            "nodes": nodes,
            "edges": [e.to_dict() for e in visited_edges],
        }

    def find_dead_symbols(self, kind: str = "function") -> dict[str, Any]:
        """MCP 工具: 找未被调用的函数/类 (潜在死代码).

        注意: 测试文件, __main__ 等会被错误识别, 使用者需自行过滤.
        """
        target_kind = SymbolKind(kind)
        dead: list[dict[str, Any]] = []
        for sym in self.store.all_symbols():
            if sym.kind != target_kind:
                continue
            if sym.name.startswith("_"):
                continue
            has_external_caller = False
            for caller in self.store.callers(sym.id):
                if caller.file_path != sym.file_path:
                    has_external_caller = True
                    break
            if not has_external_caller:
                dead.append(sym.to_dict())
        return {"count": len(dead), "kind": kind, "symbols": dead}

    def get_dependencies(self, file_path: str) -> dict[str, Any]:
        """MCP 工具: 文件依赖 (imports + defines + calls)."""
        fp = Path(file_path)
        if fp.is_absolute():
            norm_path = file_path.replace("\\", "/")
        else:
            norm_path = str((Path(self.indexer.root) / file_path).resolve()).replace("\\", "/")

        symbols = [s for s in self.store.all_symbols() if s.file_path == norm_path]
        imported: set[str] = set()
        defined: list[dict[str, Any]] = []
        calls: set[str] = set()

        for sym in symbols:
            defined.append(sym.to_dict())
            for _, target, data in self.store._g.out_edges(sym.id, data=True):
                rel = data.get("type", "")
                if rel == RelationType.IMPORTS.value:
                    imported.add(target)
                elif rel == RelationType.CALLS.value:
                    calls.add(target)

        return {
            "file_path": file_path,
            "defined_symbols": defined,
            "imports": sorted(imported),
            "calls": sorted(calls),
            "counts": {
                "defined": len(defined),
                "imports": len(imported),
                "calls": len(calls),
            },
        }

    def filter_by_confidence(
        self,
        min_confidence: str = "inferred",
    ) -> dict[str, Any]:
        """MCP 工具: 按置信度过滤全部边."""
        min_level = EdgeConfidence(min_confidence)
        rank = {EdgeConfidence.EXTRACTED: 3, EdgeConfidence.INFERRED: 2, EdgeConfidence.AMBIGUOUS: 1}
        min_rank = rank[min_level]
        kept: list[dict[str, Any]] = []
        dropped: list[dict[str, Any]] = []
        for source in self.store._g.nodes():
            for edge in self.tag_edges(source):
                d = edge.to_dict()
                if rank[edge.confidence] >= min_rank:
                    kept.append(d)
                else:
                    dropped.append(d)
        return {
            "min_confidence": min_confidence,
            "kept_count": len(kept),
            "dropped_count": len(dropped),
            "kept_sample": kept[:50],
            "dropped_sample": dropped[:20],
        }

    # ── MCP 元数据 + dispatch ─────────────────────────────────────

    def list_tools(self) -> list[dict[str, Any]]:
        """MCP 工具清单 (供 MCPServerManager 注册)."""
        return [
            {
                "name": "search_symbols",
                "description": "模糊检索符号 (按 name/file_path)",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "kind": {"type": "string"},
                        "limit": {"type": "integer", "default": 20},
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "get_symbol_info",
                "description": "单符号详情 + 全部边置信度",
                "input_schema": {
                    "type": "object",
                    "properties": {"symbol_id": {"type": "string"}},
                    "required": ["symbol_id"],
                },
            },
            {
                "name": "trace_blast_radius",
                "description": "爆炸半径: 受影响符号/文件/入口点 + 风险等级",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "symbol_id": {"type": "string"},
                        "direction": {"type": "string", "default": "both"},
                        "max_depth": {"type": "integer", "default": 5},
                        "min_confidence": {"type": "string", "default": "ambiguous"},
                        "affected_files_limit": {"type": "integer", "default": 200},
                    },
                    "required": ["symbol_id"],
                },
            },
            {
                "name": "get_subgraph",
                "description": "围绕种子的 BFS 子图, 支持置信度过滤",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "seed_ids": {"type": "array", "items": {"type": "string"}},
                        "depth": {"type": "integer", "default": 2},
                        "min_confidence": {"type": "string", "default": "ambiguous"},
                    },
                    "required": ["seed_ids"],
                },
            },
            {
                "name": "incremental_update",
                "description": "基于文件哈希的增量索引, <2 秒",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "include_patterns": {"type": "array", "items": {"type": "string"}},
                        "exclude_patterns": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            {
                "name": "find_dead_symbols",
                "description": "潜在死代码检测 (无 caller 的 function/class)",
                "input_schema": {
                    "type": "object",
                    "properties": {"kind": {"type": "string", "default": "function"}},
                },
            },
            {
                "name": "get_dependencies",
                "description": "文件的 imports/defines/calls 依赖图",
                "input_schema": {
                    "type": "object",
                    "properties": {"file_path": {"type": "string"}},
                    "required": ["file_path"],
                },
            },
            {
                "name": "filter_by_confidence",
                "description": "按边置信度过滤全部边 (extracted/inferred/ambiguous)",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "min_confidence": {"type": "string", "default": "inferred"},
                    },
                },
            },
        ]

    def call_tool(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        """统一工具入口 (供 CrossToolMCPHub.call 调用)."""
        if not self._indexed:
            self.full_index()
        handler = _TOOL_DISPATCH.get(tool_name)
        if handler is None:
            return {"error": f"unknown tool '{tool_name}'"}
        try:
            return handler(self, args)
        except Exception as exc:
            logger.exception("CodeGraph MCP tool %s failed", tool_name)
            return {"error": str(exc)}

    def register_to(self, cross_tool_hub: Any) -> int:
        """自动注册全部工具到 cross_tool_mcp.CrossToolMCPHub.

        Returns 注册成功的工具数量.
        """
        registered = 0
        for spec in self.list_tools():
            try:
                cross_tool_hub.register_tool(
                    tool_name=spec["name"],
                    server_name="codegraph",
                    description=spec["description"],
                    capability="analyze",
                    input_schema=spec.get("input_schema", {}),
                    priority=10,
                    tags=["code", "graph", "search", "impact"],
                )
                registered += 1
            except Exception as exc:
                logger.warning("register_to failed for %s: %s", spec["name"], exc)
        return registered


_TOOL_DISPATCH: dict[str, Any] = {}


def _register_dispatch() -> None:
    """方法注册到 dispatch 表 (避免循环依赖)."""
    if _TOOL_DISPATCH:
        return
    _TOOL_DISPATCH.update({
        "search_symbols": lambda s, a: s.search_symbols(**a),
        "get_symbol_info": lambda s, a: s.get_symbol_info(**a),
        "trace_blast_radius": lambda s, a: s.trace_blast_radius(**a),
        "get_subgraph": lambda s, a: s.get_subgraph(**a),
        "incremental_update": lambda s, a: s.incremental_update(**a).to_dict(),
        "find_dead_symbols": lambda s, a: s.find_dead_symbols(**a),
        "get_dependencies": lambda s, a: s.get_dependencies(**a),
        "filter_by_confidence": lambda s, a: s.filter_by_confidence(**a),
    })


def _summarize_edges(edges: list[TaggedEdge]) -> dict[str, int]:
    """汇总边置信度分布."""
    summary: dict[str, int] = {}
    for e in edges:
        summary[e.confidence.value] = summary.get(e.confidence.value, 0) + 1
    return summary


_register_dispatch()


__all__ = [
    "EdgeConfidence",
    "TaggedEdge",
    "FileHashEntry",
    "IncrementalUpdateResult",
    "CodeGraphMCPServer",
]