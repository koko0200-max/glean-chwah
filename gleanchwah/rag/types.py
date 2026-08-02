"""RAG type definitions — knowledge base, chunks, retrieval."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Chunk:
    """A single text chunk with metadata."""

    id: str = ""
    text: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    embedding: list[float] | None = None
    score: float = 0.0


@dataclass
class KnowledgeBase:
    """A named knowledge base."""

    name: str = ""
    description: str = ""
    chunk_count: int = 0
    created_at: str = ""
    updated_at: str = ""
    config: dict[str, Any] = field(default_factory=dict)


@dataclass
class KBConfig:
    """Knowledge base configuration."""

    name: str = "default"
    chunk_size: int = 500
    chunk_overlap: int = 50
    embedding_model: str = "BAAI/bge-small-zh-v1.5"
    use_hybrid_search: bool = True
    top_k: int = 5
    rerank: bool = True


@dataclass
class RetrievalResult:
    """Result of a retrieval query."""

    chunks: list[Chunk] = field(default_factory=list)
    query: str = ""
    total_time_ms: float = 0.0
    method: str = "hybrid"


@dataclass
class SplitOptions:
    """Options for text splitting."""

    chunk_size: int = 500
    chunk_overlap: int = 50
    split_by: str = "heading"  # heading | semantic | delimiter
    separators: list[str] = field(default_factory=lambda: ["\n\n", "\n", "。", ".", " "])
    max_chunks: int = 1000
