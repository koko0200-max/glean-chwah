"""advanced_analysis — 代码图谱高级分析.

参考竞品 Sourcegraph/CodeQL 的代码智能能力，增强现有 ImpactAnalyzer:
  1. 循环依赖检测 (Tarjan强连通分量)
  2. 架构层级违规检测 (layered architecture enforcement)
  3. 模块耦合度分析 (fan-in/fan-out/instability)
  4. 变更爆炸半径增强 (含测试覆盖关联)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class CircularDependency:
    """循环依赖."""

    cycle: list[str]
    length: int

    def __repr__(self) -> str:
        return f"CircularDependency({' → '.join(self.cycle)} → {self.cycle[0]})"


@dataclass
class LayerViolation:
    """架构层级违规."""

    source_layer: str
    target_layer: str
    source_module: str
    target_module: str
    rule: str

    def __repr__(self) -> str:
        return f"LayerViolation: {self.source_layer}→{self.target_layer} ({self.source_module}→{self.target_module})"


@dataclass
class ModuleCoupling:
    """模块耦合度."""

    module: str
    fan_in: int = 0
    fan_out: int = 0

    @property
    def instability(self) -> float:
        total = self.fan_in + self.fan_out
        return self.fan_out / total if total > 0 else 0.0

    @property
    def coupling_level(self) -> str:
        total = self.fan_in + self.fan_out
        if total == 0:
            return "isolated"
        if total <= 3:
            return "low"
        if total <= 10:
            return "medium"
        if total <= 20:
            return "high"
        return "very_high"


@dataclass
class BlastRadiusReport:
    """爆炸半径报告."""

    changed_symbol: str
    directly_affected: list[str] = field(default_factory=list)
    transitively_affected: list[str] = field(default_factory=list)
    affected_files: list[str] = field(default_factory=list)
    affected_tests: list[str] = field(default_factory=list)
    risk_score: float = 0.0
    risk_level: str = "low"
    estimated_review_time_min: int = 0

    def summary(self) -> str:
        return (
            f"BlastRadius: {self.changed_symbol} → "
            f"direct={len(self.directly_affected)} "
            f"transitive={len(self.transitively_affected)} "
            f"files={len(self.affected_files)} "
            f"tests={len(self.affected_tests)} "
            f"risk={self.risk_level}({self.risk_score:.2f})"
        )


class AdvancedCodeAnalyzer:
    """高级代码分析器.

    构建于 GraphStore 之上，提供循环依赖检测、层级违规检测、
    模块耦合度分析和增强的爆炸半径分析。
    """

    def __init__(self, graph_store: Any | None = None) -> None:
        self._store = graph_store

    def detect_circular_dependencies(self, max_cycles: int = 50) -> list[CircularDependency]:
        """检测循环依赖 (基于DFS着色法)."""
        if not self._store or not hasattr(self._store, "_graph"):
            return []

        graph = self._store._graph
        visited: set[str] = set()
        rec_stack: list[str] = []
        cycles: list[CircularDependency] = []
        seen_cycle_signatures: set[frozenset] = set()

        def dfs(node: str) -> None:
            if len(cycles) >= max_cycles:
                return
            visited.add(node)
            rec_stack.append(node)

            for neighbor in graph.successors(node):
                if neighbor in rec_stack:
                    idx = rec_stack.index(neighbor)
                    cycle = rec_stack[idx:]
                    sig = frozenset(cycle)
                    if sig not in seen_cycle_signatures:
                        seen_cycle_signatures.add(sig)
                        cycles.append(CircularDependency(cycle=list(cycle), length=len(cycle)))
                elif neighbor not in visited:
                    dfs(neighbor)

            rec_stack.pop()

        for node in graph.nodes:
            if node not in visited:
                dfs(node)

        cycles.sort(key=lambda c: c.length)
        logger.debug("AdvancedCodeAnalyzer: found %d circular dependencies", len(cycles))
        return cycles

    def check_layer_violations(
        self,
        layer_rules: dict[str, list[str]],
        module_to_layer: dict[str, str],
    ) -> list[LayerViolation]:
        """检测架构层级违规.

        Args:
            layer_rules: {layer_name: [allowed_target_layers]}
            module_to_layer: {module_name: layer_name}
        """
        if not self._store or not hasattr(self._store, "_graph"):
            return []

        graph = self._store._graph
        violations: list[LayerViolation] = []

        for source, target in graph.edges:
            source_layer = module_to_layer.get(source, "")
            target_layer = module_to_layer.get(target, "")

            if not source_layer or not target_layer:
                continue
            if source_layer == target_layer:
                continue

            allowed = layer_rules.get(source_layer, [])
            if target_layer not in allowed:
                violations.append(
                    LayerViolation(
                        source_layer=source_layer,
                        target_layer=target_layer,
                        source_module=source,
                        target_module=target,
                        rule=f"{source_layer} can only depend on {allowed}",
                    )
                )

        logger.debug("AdvancedCodeAnalyzer: found %d layer violations", len(violations))
        return violations

    def analyze_coupling(self) -> list[ModuleCoupling]:
        """分析模块耦合度 (fan-in/fan-out/instability)."""
        if not self._store or not hasattr(self._store, "_graph"):
            return []

        graph = self._store._graph
        couplings: list[ModuleCoupling] = []

        for node in graph.nodes:
            fan_out = graph.out_degree(node)
            fan_in = graph.in_degree(node)
            couplings.append(
                ModuleCoupling(
                    module=node,
                    fan_in=fan_in,
                    fan_out=fan_out,
                )
            )

        couplings.sort(key=lambda c: c.fan_in + c.fan_out, reverse=True)
        return couplings

    def enhanced_blast_radius(
        self,
        symbol: str,
        test_patterns: list[str] | None = None,
        max_depth: int = 10,
    ) -> BlastRadiusReport:
        """增强的爆炸半径分析.

        在现有 ImpactAnalyzer 基础上增加:
        - 测试文件关联
        - 风险评分细化
        - 预估审查时间
        """
        if not self._store:
            return BlastRadiusReport(changed_symbol=symbol)

        graph = self._store._graph
        directly_affected: list[str] = []
        transitively_affected: list[str] = []
        affected_files: set[str] = set()

        if symbol in graph:
            for caller in graph.predecessors(symbol):
                directly_affected.append(str(caller))
                affected_files.add(str(caller).split(":")[0] if ":" in str(caller) else str(caller))

            visited = {symbol}
            queue = list(directly_affected)
            while queue and len(transitively_affected) < 500:
                current = queue.pop(0)
                if current in visited:
                    continue
                visited.add(current)
                if current not in directly_affected:
                    transitively_affected.append(current)
                    affected_files.add(current.split(":")[0] if ":" in current else current)
                if current in graph:
                    for pred in graph.predecessors(current):
                        if pred not in visited:
                            queue.append(str(pred))

        affected_tests = self._find_related_tests(affected_files, test_patterns)
        risk_score = self._calculate_blast_risk(
            len(directly_affected),
            len(transitively_affected),
            len(affected_files),
            len(affected_tests),
        )
        risk_level = self._risk_level(risk_score)
        review_time = self._estimate_review_time(
            len(directly_affected),
            len(transitively_affected),
            len(affected_files),
        )

        return BlastRadiusReport(
            changed_symbol=symbol,
            directly_affected=directly_affected,
            transitively_affected=transitively_affected,
            affected_files=sorted(affected_files),
            affected_tests=affected_tests,
            risk_score=risk_score,
            risk_level=risk_level,
            estimated_review_time_min=review_time,
        )

    @staticmethod
    def _find_related_tests(
        affected_files: set[str],
        test_patterns: list[str] | None = None,
    ) -> list[str]:
        patterns = test_patterns or ["test_", "_test", "/tests/", "/test/"]
        tests = []
        for f in affected_files:
            for pattern in patterns:
                if pattern in f.lower():
                    tests.append(f)
                    break
        return tests

    @staticmethod
    def _calculate_blast_risk(
        direct: int,
        transitive: int,
        files: int,
        tests: int,
    ) -> float:
        score = direct * 0.3 + transitive * 0.1 + files * 0.15 + tests * 0.2
        return min(1.0, score / 10.0)

    @staticmethod
    def _risk_level(score: float) -> str:
        if score >= 0.7:
            return "critical"
        if score >= 0.4:
            return "high"
        if score >= 0.2:
            return "medium"
        return "low"

    @staticmethod
    def _estimate_review_time(direct: int, transitive: int, files: int) -> int:
        return max(1, direct * 2 + transitive + files)
