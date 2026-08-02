"""Impact analysis for code graph symbols."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from gleanchwah.codegraph.models import Symbol
from gleanchwah.codegraph.process_discovery import ExecutionPath, ProcessDiscovery
from gleanchwah.codegraph.store import GraphStore


@dataclass
class ImpactResult:
    """Impact analysis result for a single symbol."""

    symbol: Symbol
    direct_callers: list[Symbol] = field(default_factory=list)
    direct_callees: list[Symbol] = field(default_factory=list)
    transitive_upstream: list[Symbol] = field(default_factory=list)
    transitive_downstream: list[Symbol] = field(default_factory=list)
    affected_files: set[str] = field(default_factory=set)
    affected_entry_points: list[Symbol] = field(default_factory=list)
    broken_paths: list[ExecutionPath] = field(default_factory=list)
    risk_score: float = 0.0
    risk_level: str = "low"

    def to_dict(self, store: GraphStore | None = None) -> dict[str, Any]:
        return {
            "symbol": self.symbol.to_dict(),
            "direct_callers": [s.to_dict() for s in self.direct_callers],
            "direct_callees": [s.to_dict() for s in self.direct_callees],
            "transitive_upstream": [s.to_dict() for s in self.transitive_upstream],
            "transitive_downstream": [s.to_dict() for s in self.transitive_downstream],
            "affected_files": sorted(self.affected_files),
            "affected_entry_points": [s.to_dict() for s in self.affected_entry_points],
            "broken_paths_count": len(self.broken_paths),
            "broken_paths": [p.to_dict(store=store) for p in self.broken_paths],
            "risk_score": round(self.risk_score, 2),
            "risk_level": self.risk_level,
        }


class ImpactAnalyzer:
    """Analyze the impact of changing or deleting a symbol."""

    def __init__(self, store: GraphStore) -> None:
        self.store = store
        self.discovery = ProcessDiscovery(store)

    def analyze(
        self,
        symbol_id: str,
        depth: int = 5,
        max_paths: int = 500,
    ) -> ImpactResult | None:
        symbol = self.store.get_symbol(symbol_id)
        if symbol is None:
            return None

        direct_callers = self.store.callers(symbol_id)
        direct_callees = self.store.callees(symbol_id)

        transitive_upstream = self._resolve_symbols(self._collect_upstream(symbol_id, depth))
        transitive_downstream = self._resolve_symbols(self._collect_downstream(symbol_id, depth))

        affected_files = self._collect_affected_files(
            symbol, transitive_upstream, transitive_downstream
        )

        broken_paths, affected_entry_ids = self._find_broken_paths(symbol_id, depth, max_paths)
        affected_entry_points = self._resolve_symbols(affected_entry_ids)

        score = self._compute_risk_score(
            direct_callers,
            direct_callees,
            transitive_upstream,
            transitive_downstream,
            affected_entry_points,
            broken_paths,
        )
        risk_level = self._risk_level(score)

        return ImpactResult(
            symbol=symbol,
            direct_callers=direct_callers,
            direct_callees=direct_callees,
            transitive_upstream=transitive_upstream,
            transitive_downstream=transitive_downstream,
            affected_files=affected_files,
            affected_entry_points=affected_entry_points,
            broken_paths=broken_paths[:max_paths],
            risk_score=score,
            risk_level=risk_level,
        )

    def _resolve_symbols(self, ids: set[str]) -> list[Symbol]:
        result: list[Symbol] = []
        for sid in ids:
            s = self.store.get_symbol(sid)
            if s is not None:
                result.append(s)
        return result

    @staticmethod
    def _collect_affected_files(
        symbol: Symbol,
        transitive_upstream: list[Symbol],
        transitive_downstream: list[Symbol],
    ) -> set[str]:
        affected_files: set[str] = set()
        for s in transitive_upstream + transitive_downstream + [symbol]:
            if s.file_path:
                affected_files.add(s.file_path)
        return affected_files

    def _find_broken_paths(
        self, symbol_id: str, depth: int, max_paths: int
    ) -> tuple[list[ExecutionPath], set[str]]:
        entry_ids = {s.id for s in self.discovery.entry_points()}
        broken_paths: list[ExecutionPath] = []
        affected_entry_ids: set[str] = set()

        if symbol_id in entry_ids:
            affected_entry_ids.add(symbol_id)
        else:
            for entry_id in entry_ids:
                paths = self.discovery.find_paths_between(entry_id, symbol_id, cutoff=depth)
                for p in paths:
                    if symbol_id in p.path:
                        affected_entry_ids.add(entry_id)
                        broken_paths.append(p)
                if len(broken_paths) >= max_paths:
                    break
        return broken_paths, affected_entry_ids

    @staticmethod
    def _compute_risk_score(
        direct_callers: list[Symbol],
        direct_callees: list[Symbol],
        transitive_upstream: list[Symbol],
        transitive_downstream: list[Symbol],
        affected_entry_points: list[Symbol],
        broken_paths: list[ExecutionPath],
    ) -> float:
        score = 0.0
        score += len(direct_callers) * 2.0
        score += len(direct_callees) * 1.0
        score += len(transitive_upstream) * 0.5
        score += len(transitive_downstream) * 0.5
        score += len(affected_entry_points) * 5.0
        score += len(broken_paths) * 3.0
        return score

    @staticmethod
    def _risk_level(score: float) -> str:
        if score >= 50:
            return "high"
        if score >= 15:
            return "medium"
        return "low"

    def _collect_downstream(self, symbol_id: str, depth: int) -> set[str]:
        visited: set[str] = set()

        def walk(current: str, level: int) -> None:
            if level <= 0 or current in visited:
                return
            visited.add(current)
            for _, target, data in self.store._g.out_edges(current, data=True):
                if data.get("type") == "calls":
                    walk(target, level - 1)

        for callee in self.store.callees(symbol_id):
            walk(callee.id, depth)
        return visited

    def _collect_upstream(self, symbol_id: str, depth: int) -> set[str]:
        visited: set[str] = set()

        def walk(current: str, level: int) -> None:
            if level <= 0 or current in visited:
                return
            visited.add(current)
            for source, _, data in self.store._g.in_edges(current, data=True):
                if data.get("type") == "calls":
                    walk(source, level - 1)

        for caller in self.store.callers(symbol_id):
            walk(caller.id, depth)
        return visited
