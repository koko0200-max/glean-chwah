"""CodeGraph — code intelligence layer for GleanChwah.

Provides symbol extraction, call-graph construction, process discovery,
impact analysis, and semantic search over code repositories.
"""

from __future__ import annotations

from gleanchwah.codegraph.models import (
    CodeGraphSnapshot,
    Relation,
    RelationType,
    Symbol,
    SymbolKind,
)
from gleanchwah.codegraph.store import GraphStore

try:
    from gleanchwah.codegraph.advanced_analysis import (
        AdvancedCodeAnalyzer,
        BlastRadiusReport,
        CircularDependency,
        LayerViolation,
        ModuleCoupling,
    )
    from gleanchwah.codegraph.impact_analyzer import ImpactAnalyzer
    from gleanchwah.codegraph.indexer import ProjectIndexer
    from gleanchwah.codegraph.process_discovery import ProcessDiscovery
except ImportError:  # pragma: no cover - networkx optional
    ProjectIndexer = None  # type: ignore[misc,assignment]
    ImpactAnalyzer = None  # type: ignore[misc,assignment]
    ProcessDiscovery = None  # type: ignore[misc,assignment]
    AdvancedCodeAnalyzer = None  # type: ignore[misc,assignment]
    BlastRadiusReport = None  # type: ignore[misc,assignment]
    CircularDependency = None  # type: ignore[misc,assignment]
    LayerViolation = None  # type: ignore[misc,assignment]
    ModuleCoupling = None  # type: ignore[misc,assignment]

__all__ = [
    "Symbol",
    "SymbolKind",
    "Relation",
    "RelationType",
    "CodeGraphSnapshot",
    "GraphStore",
    "ProjectIndexer",
    "ImpactAnalyzer",
    "ProcessDiscovery",
    "AdvancedCodeAnalyzer",
    "BlastRadiusReport",
    "CircularDependency",
    "LayerViolation",
    "ModuleCoupling",
]
