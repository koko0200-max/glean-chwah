"""Graph storage backed by NetworkX."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

try:
    import networkx as nx
except ImportError as exc:  # pragma: no cover - optional dependency
    raise ImportError(
        "CodeGraph requires networkx. Install with: pip install gleanchwah[codegraph]"
    ) from exc

from gleanchwah.codegraph.models import (
    CodeGraphSnapshot,
    Relation,
    RelationType,
    Symbol,
    SymbolKind,
)


class GraphStore:
    """Directed graph store for code symbols and their relationships."""

    def __init__(self) -> None:
        self._g: nx.DiGraph = nx.DiGraph()

    # ------------------------------------------------------------------ #
    # Basic mutations
    # ------------------------------------------------------------------ #
    def add_symbol(self, symbol: Symbol) -> None:
        kind_value = symbol.kind.value if isinstance(symbol.kind, SymbolKind) else symbol.kind
        self._g.add_node(
            symbol.id,
            name=symbol.name,
            kind=kind_value,
            file_path=symbol.file_path,
            line=symbol.line,
            column=symbol.column,
            end_line=symbol.end_line,
            docstring=symbol.docstring,
            signature=symbol.signature,
            source=symbol.source,
            metadata=symbol.metadata,
        )

    def add_relation(self, relation: Relation) -> None:
        if relation.source not in self._g:
            return
        if relation.target not in self._g:
            return
        type_value = (
            relation.type.value if isinstance(relation.type, RelationType) else relation.type
        )
        self._g.add_edge(
            relation.source,
            relation.target,
            type=type_value,
            line=relation.line,
            metadata=relation.metadata,
        )

    def add_symbols(self, symbols: Iterable[Symbol]) -> None:
        for symbol in symbols:
            self.add_symbol(symbol)

    def add_relations(self, relations: Iterable[Relation]) -> None:
        for relation in relations:
            self.add_relation(relation)

    # ------------------------------------------------------------------ #
    # Lookups
    # ------------------------------------------------------------------ #
    def has_symbol(self, symbol_id: str) -> bool:
        return self._g.has_node(symbol_id)

    def get_symbol(self, symbol_id: str) -> Symbol | None:
        if symbol_id not in self._g:
            return None
        data = self._g.nodes[symbol_id]
        raw_kind = data.get("kind", "unknown")
        kind = raw_kind if isinstance(raw_kind, SymbolKind) else SymbolKind(raw_kind)
        return Symbol(
            id=symbol_id,
            name=data.get("name", ""),
            kind=kind,
            file_path=data.get("file_path", ""),
            line=data.get("line", 0),
            column=data.get("column", 0),
            end_line=data.get("end_line", 0),
            docstring=data.get("docstring", ""),
            signature=data.get("signature", ""),
            source=data.get("source", ""),
            metadata=data.get("metadata", {}),
        )

    def find_by_name(self, name: str) -> list[Symbol]:
        results: list[Symbol] = []
        for node_id, data in self._g.nodes(data=True):
            if data.get("name") == name:
                sym = self.get_symbol(node_id)
                if sym:
                    results.append(sym)
        priority = {
            SymbolKind.FUNCTION: 0,
            SymbolKind.METHOD: 1,
            SymbolKind.CLASS: 2,
            SymbolKind.MODULE: 3,
            SymbolKind.PACKAGE: 4,
            SymbolKind.VARIABLE: 5,
            SymbolKind.IMPORT: 6,
            SymbolKind.PARAMETER: 7,
            SymbolKind.UNKNOWN: 8,
        }
        results.sort(key=lambda s: priority.get(s.kind, 9))
        return results

    def find_by_file(self, file_path: str) -> list[Symbol]:
        results: list[Symbol] = []
        for node_id, data in self._g.nodes(data=True):
            if data.get("file_path") == file_path:
                sym = self.get_symbol(node_id)
                if sym:
                    results.append(sym)
        return results

    def all_symbols(self) -> list[Symbol]:
        return [s for s in (self.get_symbol(n) for n in self._g.nodes()) if s is not None]

    # ------------------------------------------------------------------ #
    # Traversal
    # ------------------------------------------------------------------ #
    def callees(self, symbol_id: str) -> list[Symbol]:
        """Symbols that this symbol calls."""
        return [
            sym
            for sym in (
                self.get_symbol(target)
                for _, target, data in self._g.out_edges(symbol_id, data=True)
                if data.get("type") == RelationType.CALLS.value
            )
            if sym is not None
        ]

    def callers(self, symbol_id: str) -> list[Symbol]:
        """Symbols that call this symbol."""
        return [
            sym
            for sym in (
                self.get_symbol(source)
                for source, _, data in self._g.in_edges(symbol_id, data=True)
                if data.get("type") == RelationType.CALLS.value
            )
            if sym is not None
        ]

    def children(self, symbol_id: str) -> list[Symbol]:
        """Symbols contained/defined by this symbol."""
        results: list[Symbol] = []
        for _, target, data in self._g.out_edges(symbol_id, data=True):
            if data.get("type") in {RelationType.CONTAINS.value, RelationType.DEFINES.value}:
                sym = self.get_symbol(target)
                if sym:
                    results.append(sym)
        return results

    def parents(self, symbol_id: str) -> list[Symbol]:
        """Containers/definitions of this symbol."""
        results: list[Symbol] = []
        for source, _, data in self._g.in_edges(symbol_id, data=True):
            if data.get("type") in {RelationType.CONTAINS.value, RelationType.DEFINES.value}:
                sym = self.get_symbol(source)
                if sym:
                    results.append(sym)
        return results

    def downstream(self, symbol_id: str, depth: int = 5) -> dict[str, Any]:
        """Return downstream call tree up to a given depth."""
        if symbol_id not in self._g:
            return {}
        visited: set[str] = set()
        tree: dict[str, Any] = {"symbol": self.get_symbol(symbol_id), "children": []}

        def walk(current: str, level: int, parent: list[dict[str, Any]]) -> None:
            if level <= 0 or current in visited:
                return
            visited.add(current)
            for _, target, data in self._g.out_edges(current, data=True):
                if data.get("type") != RelationType.CALLS.value:
                    continue
                child: dict[str, Any] = {
                    "symbol": self.get_symbol(target),
                    "children": [],
                }
                parent.append(child)
                walk(target, level - 1, child["children"])

        walk(symbol_id, depth, tree["children"])
        return tree

    def upstream(self, symbol_id: str, depth: int = 5) -> dict[str, Any]:
        """Return upstream caller tree up to a given depth."""
        if symbol_id not in self._g:
            return {}
        visited: set[str] = set()
        tree: dict[str, Any] = {"symbol": self.get_symbol(symbol_id), "parents": []}

        def walk(current: str, level: int, parent: list[dict[str, Any]]) -> None:
            if level <= 0 or current in visited:
                return
            visited.add(current)
            for source, _, data in self._g.in_edges(current, data=True):
                if data.get("type") != RelationType.CALLS.value:
                    continue
                node: dict[str, Any] = {
                    "symbol": self.get_symbol(source),
                    "parents": [],
                }
                parent.append(node)
                walk(source, level - 1, node["parents"])

        walk(symbol_id, depth, tree["parents"])
        return tree

    def find_paths(self, source: str, target: str, cutoff: int = 10) -> list[list[str]]:
        """Find all simple paths between two symbols."""
        try:
            return list(nx.all_simple_paths(self._g, source, target, cutoff=cutoff))
        except nx.NodeNotFound:
            return []

    # ------------------------------------------------------------------ #
    # Import / export
    # ------------------------------------------------------------------ #
    def snapshot(self, project_id: str, root: str) -> CodeGraphSnapshot:
        symbols = {sym.id: sym for sym in self.all_symbols() if sym is not None}
        relations: list[Relation] = []
        for source, target, data in self._g.edges(data=True):
            relations.append(
                Relation(
                    source=source,
                    target=target,
                    type=data.get("type", RelationType.REFERENCES.value),
                    line=data.get("line", 0),
                    metadata=data.get("metadata", {}),
                )
            )
        return CodeGraphSnapshot(
            project_id=project_id,
            root=root,
            symbols=symbols,
            relations=relations,
        )

    def load_snapshot(self, snapshot: CodeGraphSnapshot) -> None:
        self._g.clear()
        self.add_symbols(snapshot.symbols.values())
        self.add_relations(snapshot.relations)

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        import json

        g = nx.DiGraph()
        for node, data in self._g.nodes(data=True):
            g.add_node(
                node,
                **{
                    k: json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v
                    for k, v in data.items()
                },
            )
        for source, target, data in self._g.edges(data=True):
            g.add_edge(
                source,
                target,
                **{
                    k: json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v
                    for k, v in data.items()
                },
            )
        nx.write_graphml(g, str(path))

    def load(self, path: Path) -> None:
        self._g = nx.read_graphml(str(path))

    @property
    def node_count(self) -> int:
        return self._g.number_of_nodes()

    @property
    def edge_count(self) -> int:
        return self._g.number_of_edges()
