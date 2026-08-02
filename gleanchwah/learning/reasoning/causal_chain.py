"""跨域因果推理链 — Cross-domain Causal Reasoning Chain.

Supports multi-hop inference across knowledge bases:
- "Domain A problem → Domain B data → Domain C impact"
- Outputs reasoning paths with confidence scores.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# ── Data Structures ─────────────────────────────────────────────────────


@dataclass
class EvidenceNode:
    """A single piece of evidence supporting a causal link."""

    domain: str
    """Source domain (e.g., 'quality', 'production', 'logistics')."""

    fact: str
    """The observed fact or data point."""

    source: str
    """Where this evidence came from (file path, KB name, or query result)."""

    confidence: float
    """Confidence in this evidence (0.0-1.0)."""


@dataclass
class CausalLink:
    """A directed causal link between two domains."""

    from_domain: str
    """Source domain."""

    to_domain: str
    """Target domain (affected by the source)."""

    relation: str
    """Description of the causal relationship."""

    evidence: list[EvidenceNode] = field(default_factory=list)
    """Supporting evidence for this link."""

    confidence: float = 0.0
    """Aggregate confidence for this link (0.0-1.0)."""

    def __post_init__(self) -> None:
        if self.evidence and self.confidence == 0.0:
            self.confidence = sum(e.confidence for e in self.evidence) / len(self.evidence)


@dataclass
class ReasoningPath:
    """A complete multi-hop reasoning path from cause to effect."""

    hops: list[CausalLink]
    """Ordered list of causal links forming the path."""

    overall_confidence: float
    """Product of all hop confidences."""

    summary: str
    """Human-readable summary of the full reasoning chain."""

    @property
    def depth(self) -> int:
        """Number of hops in this path."""
        return len(self.hops)

    @property
    def domain_path(self) -> list[str]:
        """Ordered list of domain names traversed."""
        domains: list[str] = [self.hops[0].from_domain] if self.hops else []
        for link in self.hops:
            domains.append(link.to_domain)
        return domains


# ── Causal Chain Engine ─────────────────────────────────────────────────


class CausalChainEngine:
    """Engine for building and evaluating multi-hop causal reasoning paths.

    Usage::

        engine = CausalChainEngine()
        engine.add_evidence("quality", "包装破损率上升15%", source="品相报告", confidence=0.9)
        engine.add_evidence("production", "未发量增加500吨", source="产销数据", confidence=0.85)
        engine.add_link("quality", "production", "包装问题导致发货延迟", confidence=0.8)
        paths = engine.infer(target_domain="production")
        for path in paths:
            print(path.summary, f"(confidence={path.overall_confidence})")
    """

    def __init__(self, max_hops: int = 5) -> None:
        self._evidences: dict[str, list[EvidenceNode]] = {}  # domain -> list
        self._links: list[CausalLink] = []
        self._max_hops = max_hops

    def add_evidence(
        self,
        domain: str,
        fact: str,
        source: str = "",
        confidence: float = 1.0,
    ) -> None:
        """Register a piece of evidence in a given domain.

        Args:
            domain: Business domain name (e.g., 'quality', 'production').
            fact: The observed fact or data point.
            source: Where the evidence came from.
            confidence: Confidence level (0.0-1.0).
        """
        node = EvidenceNode(
            domain=domain,
            fact=fact,
            source=source,
            confidence=min(1.0, max(0.0, confidence)),
        )
        self._evidences.setdefault(domain, []).append(node)
        logger.debug("Evidence added [%s]: %s (conf=%.2f)", domain, fact, node.confidence)

    def add_link(
        self,
        from_domain: str,
        to_domain: str,
        relation: str,
        confidence: float = 0.5,
    ) -> None:
        """Add a directed causal link between two domains.

        Args:
            from_domain: Source domain causing the effect.
            to_domain: Target domain being affected.
            relation: Description of the causal relationship.
            confidence: Confidence in this causal link (0.0-1.0).
        """
        link = CausalLink(
            from_domain=from_domain,
            to_domain=to_domain,
            relation=relation,
            confidence=min(1.0, max(0.0, confidence)),
        )
        self._links.append(link)
        logger.debug("Link added: %s → %s (conf=%.2f)", from_domain, to_domain, link.confidence)

    def get_evidences(self, domain: str) -> list[EvidenceNode]:
        """Get all evidence registered for a given domain."""
        return list(self._evidences.get(domain, []))

    def _find_paths(
        self,
        current: str,
        target: str,
        visited: set[str],
        depth: int,
        path: list[CausalLink],
    ) -> list[list[CausalLink]]:
        """DFS to find all causal paths from current domain to target."""
        if current == target:
            return [path]

        if depth >= self._max_hops:
            return []

        all_paths: list[list[CausalLink]] = []
        for link in self._links:
            if link.from_domain == current and link.to_domain not in visited:
                new_visited = visited | {link.to_domain}
                sub_paths = self._find_paths(
                    link.to_domain, target, new_visited, depth + 1, path + [link]
                )
                all_paths.extend(sub_paths)
        return all_paths

    def infer(
        self,
        source_domain: str | None = None,
        target_domain: str | None = None,
        min_confidence: float = 0.0,
    ) -> list[ReasoningPath]:
        """Run causal inference to find reasoning paths.

        Args:
            source_domain: Starting domain. If None, searches from all domains
                           that have evidence.
            target_domain: Target domain to reason about. Required.
            min_confidence: Minimum overall confidence to include a path.

        Returns:
            List of ReasoningPath objects, sorted by confidence descending.

        Raises:
            ValueError: If target_domain is not specified.
        """
        if target_domain is None:
            raise ValueError("target_domain is required for inference.")

        results: list[ReasoningPath] = []

        source_candidates = [source_domain] if source_domain else list(self._evidences.keys())

        for src in source_candidates:
            raw_paths = self._find_paths(src, target_domain, {src}, 0, [])

            for hops in raw_paths:
                if not hops:
                    continue

                overall_conf = 1.0
                for link in hops:
                    # Incorporate evidence confidence if available
                    src_evidences = self._evidences.get(link.from_domain, [])
                    if src_evidences:
                        avg_ev_conf = sum(e.confidence for e in src_evidences) / len(src_evidences)
                        overall_conf *= link.confidence * avg_ev_conf
                    else:
                        overall_conf *= link.confidence

                overall_conf = round(overall_conf, 4)

                if overall_conf < min_confidence:
                    continue

                # Build summary
                hop_descriptions: list[str] = []
                for i, link in enumerate(hops):
                    src_ev = self._evidences.get(link.from_domain, [])
                    ev_str = f"({src_ev[0].fact[:60]})" if src_ev else ""
                    hop_descriptions.append(
                        f"第{i + 1}跳: [{link.from_domain}]{ev_str} → "
                        f"[{link.to_domain}] ({link.relation})"
                    )

                tgt_ev = self._evidences.get(target_domain, [])
                if tgt_ev:
                    hop_descriptions.append(f"结论: [{target_domain}] {tgt_ev[0].fact[:80]}")

                summary = " | ".join(hop_descriptions)

                results.append(
                    ReasoningPath(
                        hops=hops,
                        overall_confidence=overall_conf,
                        summary=summary,
                    )
                )

        results.sort(key=lambda p: p.overall_confidence, reverse=True)
        return results

    def export_graph(self) -> dict[str, Any]:
        """Export the entire causal graph as a JSON-serializable dict.

        Returns:
            Dict with 'nodes' (domains with evidence counts) and 'edges' (causal links).
        """
        nodes: dict[str, Any] = {}
        for domain, evidences in self._evidences.items():
            nodes[domain] = {
                "evidence_count": len(evidences),
                "avg_confidence": round(sum(e.confidence for e in evidences) / len(evidences), 3)
                if evidences
                else 0,
            }

        edges: list[dict[str, Any]] = []
        for link in self._links:
            edges.append(
                {
                    "from": link.from_domain,
                    "to": link.to_domain,
                    "relation": link.relation,
                    "confidence": link.confidence,
                }
            )

        return {"nodes": nodes, "edges": edges}

    def clear(self) -> None:
        """Reset all evidences and links."""
        self._evidences.clear()
        self._links.clear()


# ── Convenience Factory ─────────────────────────────────────────────────


def create_enterprise_causal_chain() -> CausalChainEngine:
    """Create a pre-configured CausalChainEngine with common manufacturing domains.

    Pre-registers typical cross-domain relationships for pipe manufacturing:
    quality ↔ production ↔ logistics ↔ sales ↔ finance

    Returns:
        Configured CausalChainEngine ready for evidence population.
    """
    engine = CausalChainEngine(max_hops=5)

    # Standard manufacturing causal links
    default_links: list[tuple[str, str, str]] = [
        ("quality", "production", "质量问题影响产能利用率和生产进度"),
        ("quality", "sales", "品相问题降低客户满意度，影响复购"),
        ("production", "logistics", "产能缺口导致发货延迟"),
        ("production", "sales", "产能不足限制可销售量"),
        ("logistics", "sales", "运费政策影响经销商提货意愿"),
        ("logistics", "finance", "运费成本直接影响利润"),
        ("sales", "finance", "销量变化决定营收规模"),
        ("equipment", "production", "设备状态决定产能上限"),
        ("material", "production", "物料供应影响生产线开工"),
        ("policy", "logistics", "制度规范约束运输流程和成本"),
        ("market", "sales", "市场区域覆盖影响销量分布"),
        ("hr", "production", "人力配置影响生产线效率"),
    ]

    for from_d, to_d, rel in default_links:
        engine.add_link(from_d, to_d, rel)

    return engine


__all__ = [
    "CausalChainEngine",
    "CausalLink",
    "EvidenceNode",
    "ReasoningPath",
    "create_enterprise_causal_chain",
]
