"""Specialist agents that operate in parallel within the GWT loop.

Each Specialist is responsible for a narrow cognitive domain.  They receive
broadcast content from the global workspace and return a structured result.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

from gleanchwah.gwt.models import ContentType, SpecialistResult, WorkspaceContent


class Specialist(ABC):
    """Base class for a GWT specialist."""

    specialist_id: str = "base"
    name: str = "Base Specialist"
    domain_keywords: tuple[str, ...] = ()
    max_latency_ms: float = 100.0

    def __init__(self) -> None:
        self.activated_count = 0

    @property
    def domain_signature(self) -> str:
        return self.specialist_id

    def relevance(self, content: WorkspaceContent) -> float:
        """Return 0..1 relevance score for a piece of workspace content."""
        text = " ".join(str(v) for v in content.payload.values() if v is not None)
        text = text.lower()
        matches = sum(1 for kw in self.domain_keywords if kw in text)
        # Scale so that 3 keyword hits already yields strong relevance.
        base = min(1.0, matches / 3.0)
        if content.content_type == ContentType.USER_QUERY and base > 0:
            base = min(1.0, base * 1.15)
        return base

    @abstractmethod
    async def process(
        self,
        content: list[WorkspaceContent],
        context: dict[str, Any],
    ) -> SpecialistResult:
        """Process broadcast content and return a result."""

    def _result(
        self,
        output: dict[str, Any],
        confidence: float = 0.5,
        latency_ms: float = 0.0,
    ) -> SpecialistResult:
        return SpecialistResult(
            specialist_id=self.specialist_id,
            specialist_name=self.name,
            confidence=max(0.0, min(1.0, confidence)),
            output=output,
            latency_ms=latency_ms,
        )


class CodeSpecialist(Specialist):
    """Handles code understanding, search, and impact analysis."""

    specialist_id = "code"
    name = "Code Specialist"
    domain_keywords = (
        "code",
        "function",
        "class",
        "method",
        "refactor",
        "bug",
        "exception",
        "trace",
        "call",
        "依赖",
        "影响",
        "执行流",
    )

    def __init__(self, codegraph_queries: Any | None = None) -> None:
        super().__init__()
        self.codegraph_queries = codegraph_queries

    async def process(
        self,
        content: list[WorkspaceContent],
        context: dict[str, Any],
    ) -> SpecialistResult:
        started = time.perf_counter()
        query = self._extract_query(content)
        symbols = []
        if self.codegraph_queries is not None and query:
            try:
                search = getattr(self.codegraph_queries, "search", None)
                if callable(search):
                    symbols = search(query, top_k=5)
            except Exception as exc:  # noqa: BLE001
                return self._result(
                    {
                        "query": query,
                        "error": str(exc),
                        "symbols": [],
                    },
                    confidence=0.2,
                    latency_ms=self._elapsed(started),
                )
        output = {
            "query": query,
            "symbols": symbols,
            "recommendation": self._recommend(query, symbols),
        }
        return self._result(output, confidence=0.75, latency_ms=self._elapsed(started))

    def _extract_query(self, content: list[WorkspaceContent]) -> str:
        for item in content:
            q = item.payload.get("query") or item.payload.get("text") or ""
            if q:
                return str(q)
        return ""

    def _recommend(self, query: str, symbols: list[Any]) -> str:
        if not query:
            return "No query provided."
        if symbols:
            return f"Found {len(symbols)} relevant symbols; inspect impact before editing."
        return "No matching symbols found; consider indexing the project."

    @staticmethod
    def _elapsed(started: float) -> float:
        return (time.perf_counter() - started) * 1000


class DocSpecialist(Specialist):
    """Handles documentation, notes, and knowledge base retrieval."""

    specialist_id = "doc"
    name = "Documentation Specialist"
    domain_keywords = (
        "doc",
        "document",
        "readme",
        "note",
        "wiki",
        "explain",
        "说明",
        "文档",
        "注释",
    )

    async def process(
        self,
        content: list[WorkspaceContent],
        context: dict[str, Any],
    ) -> SpecialistResult:
        started = time.perf_counter()
        query = self._extract_query(content)
        output = {
            "query": query,
            "doc_fragments": context.get("doc_fragments", []),
            "suggestion": (
                "Search memory and code comments for related documentation."
                if query
                else "Await documentation request."
            ),
        }
        return self._result(output, confidence=0.6, latency_ms=self._elapsed(started))

    def _extract_query(self, content: list[WorkspaceContent]) -> str:
        for item in content:
            q = item.payload.get("query") or item.payload.get("text") or ""
            if q:
                return str(q)
        return ""

    @staticmethod
    def _elapsed(started: float) -> float:
        return (time.perf_counter() - started) * 1000


class PlannerSpecialist(Specialist):
    """Breaks a problem into actionable sub-tasks."""

    specialist_id = "planner"
    name = "Planner Specialist"
    domain_keywords = (
        "plan",
        "step",
        "task",
        "todo",
        "roadmap",
        "schedule",
        "implement",
        "怎么",
        "如何",
        "步骤",
    )

    async def process(
        self,
        content: list[WorkspaceContent],
        context: dict[str, Any],
    ) -> SpecialistResult:
        started = time.perf_counter()
        query = self._extract_query(content)
        steps = []
        if query:
            steps = [
                "Clarify intent and constraints",
                "Retrieve relevant code/docs context",
                "Draft candidate changes",
                "Validate with tests and impact analysis",
                "Commit and sync",
            ]
        output = {
            "query": query,
            "steps": steps,
            "estimated_cycles": max(1, len(steps)),
        }
        return self._result(output, confidence=0.7, latency_ms=self._elapsed(started))

    def _extract_query(self, content: list[WorkspaceContent]) -> str:
        for item in content:
            q = item.payload.get("query") or item.payload.get("text") or ""
            if q:
                return str(q)
        return ""

    @staticmethod
    def _elapsed(started: float) -> float:
        return (time.perf_counter() - started) * 1000


class ReviewSpecialist(Specialist):
    """Critiques candidate outputs for safety, consistency, and quality."""

    specialist_id = "review"
    name = "Review Specialist"
    domain_keywords = (
        "review",
        "check",
        "risk",
        "safe",
        "test",
        "quality",
        "lint",
        "风险",
        "检查",
        "测试",
    )

    async def process(
        self,
        content: list[WorkspaceContent],
        context: dict[str, Any],
    ) -> SpecialistResult:
        started = time.perf_counter()
        query = self._extract_query(content)
        concerns = []
        if "refactor" in query.lower() or "重构" in query:
            concerns.append("Ensure impact analysis covers transitive callers.")
        if "delete" in query.lower() or "删除" in query:
            concerns.append("Verify no remaining references before removal.")
        if not concerns:
            concerns.append("Continue monitoring for edge cases.")
        output = {
            "query": query,
            "concerns": concerns,
            "risk_level": "medium" if concerns else "low",
        }
        return self._result(output, confidence=0.65, latency_ms=self._elapsed(started))

    def _extract_query(self, content: list[WorkspaceContent]) -> str:
        for item in content:
            q = item.payload.get("query") or item.payload.get("text") or ""
            if q:
                return str(q)
        return ""

    @staticmethod
    def _elapsed(started: float) -> float:
        return (time.perf_counter() - started) * 1000
