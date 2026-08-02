"""Search layer for code symbols: name, BM25, and simple semantic ranking."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from gleanchwah.codegraph.models import Symbol
from gleanchwah.codegraph.store import GraphStore

try:
    from rank_bm25 import BM25Okapi
except ImportError:  # pragma: no cover - optional dependency
    BM25Okapi = None


@dataclass
class SearchResult:
    symbol: Symbol
    score: float = 0.0
    rank: int = 0


class SymbolSearcher:
    """Hybrid search over symbols."""

    def __init__(self, store: GraphStore) -> None:
        self.store = store
        self._symbols: list[Symbol] = []
        self._bm25: Any = None
        self._tokenized: list[list[str]] = []
        self._reindex()

    def _reindex(self) -> None:
        self._symbols = [s for s in self.store.all_symbols() if s is not None]
        if BM25Okapi is None:
            self._bm25 = None
            return
        self._tokenized = [self._tokenize(self._search_text(s)) for s in self._symbols]
        if self._tokenized:
            self._bm25 = BM25Okapi(self._tokenized)
        else:
            self._bm25 = None

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return re.findall(r"[A-Za-z][a-z]*|[0-9]+", text.lower())

    @staticmethod
    def _search_text(symbol: Symbol) -> str:
        parts = [symbol.name, symbol.kind.value, symbol.file_path, symbol.docstring]
        return " ".join(str(p) for p in parts if p)

    def search(
        self,
        query: str,
        top_k: int = 10,
        kind: str | None = None,
        file_path: str | None = None,
    ) -> list[SearchResult]:
        """Return ranked symbol results."""
        query = query.strip()
        if not query:
            return []

        candidates = self._filter_candidates(kind, file_path)

        query_lower = query.lower()
        query_parts = query_lower.split(".")
        results = [
            SearchResult(symbol=sym, score=self._score_symbol(sym, query_lower, query_parts))
            for sym in candidates
        ]

        self._apply_bm25_reranking(query, results)

        results.sort(key=lambda r: r.score, reverse=True)
        top = results[:top_k]
        for idx, res in enumerate(top, start=1):
            res.rank = idx
        return top

    def _filter_candidates(self, kind: str | None, file_path: str | None) -> list[Symbol]:
        candidates = self._symbols
        if kind:
            candidates = [s for s in candidates if s.kind.value == kind]
        if file_path:
            candidates = [s for s in candidates if file_path in s.file_path]
        return candidates

    @staticmethod
    def _score_symbol(sym: Symbol, query_lower: str, query_parts: list[str]) -> float:
        score = 0.0
        name_lower = sym.name.lower()

        if name_lower == query_lower:
            score += 100.0
        elif query_lower in name_lower:
            score += 20.0

        if len(query_parts) > 1:
            if query_parts[-1] == name_lower:
                score += 40.0
            if all(part in sym.id.lower() for part in query_parts):
                score += 30.0

        if query_lower in sym.docstring.lower():
            score += 5.0
        if query_lower in sym.file_path.lower():
            score += 2.0
        return score

    def _apply_bm25_reranking(self, query: str, results: list[SearchResult]) -> None:
        if not self._bm25 or BM25Okapi is None:
            return
        query_tokens = self._tokenize(query)
        if not query_tokens:
            return
        bm25_scores = self._bm25.get_scores(query_tokens)
        for idx, res in enumerate(results):
            res.score += float(bm25_scores[idx]) * 0.5

    def fuzzy_search(self, query: str, top_k: int = 10) -> list[SearchResult]:
        """Fallback fuzzy search using token overlap."""
        query_tokens = set(self._tokenize(query))
        results: list[SearchResult] = []
        for sym in self._symbols:
            sym_tokens = set(self._tokenize(self._search_text(sym)))
            if not sym_tokens:
                continue
            overlap = len(query_tokens & sym_tokens) / max(len(query_tokens), 1)
            if overlap > 0:
                results.append(SearchResult(symbol=sym, score=overlap))
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    def reindex(self) -> None:
        """Rebuild index after graph mutations."""
        self._reindex()
