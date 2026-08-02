"""High-level queries over a code graph."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from gleanchwah.codegraph.impact_analyzer import ImpactAnalyzer, ImpactResult
from gleanchwah.codegraph.models import Symbol
from gleanchwah.codegraph.process_discovery import ExecutionPath, ProcessDiscovery
from gleanchwah.codegraph.search import SearchResult, SymbolSearcher
from gleanchwah.codegraph.store import GraphStore


@dataclass
class ContextResult:
    """360° context for a symbol."""

    symbol: Symbol
    callers: list[Symbol] = field(default_factory=list)
    callees: list[Symbol] = field(default_factory=list)
    parents: list[Symbol] = field(default_factory=list)
    children: list[Symbol] = field(default_factory=list)
    imports: list[Symbol] = field(default_factory=list)
    imported_by: list[Symbol] = field(default_factory=list)
    siblings: list[Symbol] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol.to_dict(),
            "callers": [s.to_dict() for s in self.callers],
            "callees": [s.to_dict() for s in self.callees],
            "parents": [s.to_dict() for s in self.parents],
            "children": [s.to_dict() for s in self.children],
            "imports": [s.to_dict() for s in self.imports],
            "imported_by": [s.to_dict() for s in self.imported_by],
            "siblings": [s.to_dict() for s in self.siblings],
        }


class CodeGraphQueries:
    """Convenience query facade."""

    def __init__(self, store: GraphStore) -> None:
        self.store = store
        self.searcher = SymbolSearcher(store)
        self.process_discovery = ProcessDiscovery(store)
        self.impact_analyzer = ImpactAnalyzer(store)

    def context(self, symbol_id: str) -> ContextResult | None:
        sym = self.store.get_symbol(symbol_id)
        if sym is None:
            return None
        parents = self.store.parents(symbol_id)
        siblings: list[Symbol] = []
        for p in parents:
            siblings.extend(self.store.children(p.id))
        siblings = [s for s in siblings if s.id != symbol_id]
        return ContextResult(
            symbol=sym,
            callers=self.store.callers(symbol_id),
            callees=self.store.callees(symbol_id),
            parents=parents,
            children=self.store.children(symbol_id),
            imports=self._imports(symbol_id),
            imported_by=self._imported_by(symbol_id),
            siblings=siblings,
        )

    def _imports(self, symbol_id: str) -> list[Symbol]:
        results: list[Symbol] = []
        for _, target, data in self.store._g.out_edges(symbol_id, data=True):
            if data.get("type") == "imports":
                sym = self.store.get_symbol(target)
                if sym:
                    results.append(sym)
        return results

    def _imported_by(self, symbol_id: str) -> list[Symbol]:
        results: list[Symbol] = []
        for source, _, data in self.store._g.in_edges(symbol_id, data=True):
            if data.get("type") == "imports":
                sym = self.store.get_symbol(source)
                if sym:
                    results.append(sym)
        return results

    def search(
        self, query: str, top_k: int = 10, kind: str | None = None, file_path: str | None = None
    ) -> list[SearchResult]:
        return self.searcher.search(query, top_k=top_k, kind=kind, file_path=file_path)

    def find_symbol_id(self, query: str) -> str | None:
        """Best-effort resolve a free-text query to a symbol id."""
        results = self.searcher.search(query, top_k=1)
        if results:
            return results[0].symbol.id
        return None

    def symbols_in_file(self, file_path: str) -> list[Symbol]:
        return self.store.find_by_file(file_path)

    def execution_paths(
        self, from_symbol: str | None = None, max_depth: int = 20, max_paths: int = 1000
    ) -> list[ExecutionPath]:
        """Discover execution paths from a symbol or all entry points."""
        return self.process_discovery.discover(
            from_symbol=from_symbol, max_depth=max_depth, max_paths=max_paths
        )

    def paths_between(self, source: str, target: str, cutoff: int = 10) -> list[ExecutionPath]:
        """Find all simple call paths between two symbols."""
        return self.process_discovery.find_paths_between(source, target, cutoff=cutoff)

    def impact(self, symbol_id: str, depth: int = 5, max_paths: int = 500) -> ImpactResult | None:
        """Analyze the impact of changing/deleting a symbol."""
        return self.impact_analyzer.analyze(symbol_id, depth=depth, max_paths=max_paths)

    def summarize_processes(self) -> dict[str, Any]:
        """Return execution-flow statistics."""
        return self.process_discovery.summarize()
