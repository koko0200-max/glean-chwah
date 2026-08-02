"""Execution-flow discovery for the code graph."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from gleanchwah.codegraph.models import RelationType, Symbol, SymbolKind
from gleanchwah.codegraph.store import GraphStore


@dataclass
class ExecutionPath:
    """A discovered end-to-end execution path."""

    path: list[str]
    entry: str = ""
    terminal: str = ""
    length: int = 0
    cyclic: bool = False

    def __post_init__(self) -> None:
        if self.path:
            self.entry = self.path[0]
            self.terminal = self.path[-1]
            self.length = len(self.path)

    def to_dict(self, store: GraphStore | None = None) -> dict[str, Any]:
        symbols: list[dict[str, Any]] = []
        if store is not None:
            for sid in self.path:
                sym = store.get_symbol(sid)
                if sym:
                    symbols.append(sym.to_dict())
        return {
            "path": self.path,
            "entry": self.entry,
            "terminal": self.terminal,
            "length": self.length,
            "cyclic": self.cyclic,
            "symbols": symbols,
        }


class ProcessDiscovery:
    """Discover execution paths and entry points in a code graph."""

    def __init__(self, store: GraphStore) -> None:
        self.store = store

    def entry_points(self) -> list[Symbol]:
        """Return symbols with no incoming CALLS edges (top-level entry points)."""
        results: list[Symbol] = []
        for node_id in self.store._g.nodes():
            has_incoming_call = any(
                data.get("type") == RelationType.CALLS.value
                for _, _, data in self.store._g.in_edges(node_id, data=True)
            )
            if not has_incoming_call:
                sym = self.store.get_symbol(node_id)
                if sym and sym.kind in {SymbolKind.FUNCTION, SymbolKind.METHOD}:
                    results.append(sym)
        return results

    def discover(
        self,
        from_symbol: str | None = None,
        max_depth: int = 20,
        max_paths: int = 1000,
    ) -> list[ExecutionPath]:
        """Discover execution paths starting from a symbol or from all entry points."""
        starts = [from_symbol] if from_symbol else [s.id for s in self.entry_points()]
        starts = [s for s in starts if s and self.store.has_symbol(s)]

        paths: list[ExecutionPath] = []
        for start in starts:
            self._dfs(
                current=start,
                path=[start],
                visited_counts={start: 1},
                depth=max_depth,
                paths=paths,
                max_paths=max_paths,
            )
            if len(paths) >= max_paths:
                break
        return paths

    def _dfs(
        self,
        current: str,
        path: list[str],
        visited_counts: dict[str, int],
        depth: int,
        paths: list[ExecutionPath],
        max_paths: int,
    ) -> None:
        if len(paths) >= max_paths:
            return

        callees = [
            target
            for _, target, data in self.store._g.out_edges(current, data=True)
            if data.get("type") == RelationType.CALLS.value and self.store.has_symbol(target)
        ]

        # Terminal node: record the path.
        if not callees or depth <= 0:
            cyclic = any(visited_counts.get(n, 0) > 1 for n in path)
            paths.append(ExecutionPath(path=list(path), cyclic=cyclic))
            return

        for callee in callees:
            # Detect simple cycles: allow one revisit to mark cyclic, then stop.
            visit_count = visited_counts.get(callee, 0)
            if visit_count >= 1:
                cyclic_path = list(path) + [callee]
                paths.append(ExecutionPath(path=cyclic_path, cyclic=True))
                continue

            path.append(callee)
            visited_counts[callee] = visit_count + 1
            self._dfs(
                callee,
                path,
                visited_counts,
                depth - 1,
                paths,
                max_paths,
            )
            path.pop()
            visited_counts[callee] -= 1

    def find_paths_between(self, source: str, target: str, cutoff: int = 10) -> list[ExecutionPath]:
        """Find all simple call paths between two symbols."""
        raw_paths = self.store.find_paths(source, target, cutoff=cutoff)
        return [ExecutionPath(path=list(p), cyclic=False) for p in raw_paths]

    def summarize(self) -> dict[str, Any]:
        """Return high-level execution-flow statistics."""
        entries = self.entry_points()
        all_paths = self.discover(max_paths=500)
        return {
            "entry_points": len(entries),
            "execution_paths": len(all_paths),
            "cyclic_paths": sum(1 for p in all_paths if p.cyclic),
            "average_path_length": (
                sum(p.length for p in all_paths) / len(all_paths) if all_paths else 0
            ),
        }
