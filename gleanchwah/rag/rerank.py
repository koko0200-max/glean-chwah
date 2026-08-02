"""Lexical re-ranking for RAG (§5.4).

Used as a dependency-free fallback when a cross-encoder reranker is not
available.  Re-ranks fused chunks by lexical overlap with the query while
preserving the original fusion score as a tie-breaker / baseline.
"""

from __future__ import annotations

import re

from gleanchwah.rag.types import Chunk


class LexicalReranker:
    """Re-rank chunks by lexical overlap with the query."""

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        tokens: set[str] = set()
        for char in text:
            if "\u4e00" <= char <= "\u9fff":
                tokens.add(char)
            elif char.isalnum():
                tokens.add(char.lower())
        for cw in re.findall(r"[\u4e00-\u9fff]+", text):
            if len(cw) > 1:
                tokens.update([cw, cw[:2], cw[-2:]])
        return tokens

    def rerank(
        self,
        query: str,
        chunks: list[Chunk],
        top_k: int | None = None,
    ) -> list[Chunk]:
        if not chunks:
            return chunks
        q_tokens = self._tokenize(query)
        for c in chunks:
            overlap = len(q_tokens & self._tokenize(c.text))
            # Additive: keep original fusion score, boost by lexical overlap.
            c.score = float(c.score) + float(overlap)
        chunks.sort(key=lambda c: c.score, reverse=True)
        return chunks[:top_k] if top_k else chunks
