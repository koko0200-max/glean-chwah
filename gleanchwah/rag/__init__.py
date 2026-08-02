"""RAG — Knowledge management and retrieval-augmented generation.

Core components:
- kb_manager: End-to-end knowledge base lifecycle
- vector_store: Chroma-backed vector storage
- embedder: Text embedding (local BGE / API / hash fallback)
- splitter: Intelligent document chunking
- retriever: Hybrid search (vector + BM25 + re-ranking)
- types: Shared type definitions
- knowledge_graph: Cross-domain knowledge graph generation / visualization
"""

from gleanchwah.rag.agentic import (
    AdaptiveRouter,
    AgenticRAG,
    AgenticResult,
    QueryDecomposer,
    ReasoningChain,
    RouteDecision,
    Strategy,
)
from gleanchwah.rag.embedder import Embedder
from gleanchwah.rag.hypergraph import HypergraphStore, retrieve_augmented
from gleanchwah.rag.kb_manager import KBManager
from gleanchwah.rag.knowledge_graph import (
    GraphEdge,
    GraphNode,
    KnowledgeGraph,
    create_pipe_manufacturing_graph,
)
from gleanchwah.rag.retriever import Retriever
from gleanchwah.rag.splitter import TextSplitter
from gleanchwah.rag.types import (
    Chunk,
    KBConfig,
    KnowledgeBase,
    RetrievalResult,
    SplitOptions,
)
from gleanchwah.rag.vector_store import VectorStore

__all__ = [
    "AdaptiveRouter",
    "AgenticRAG",
    "AgenticResult",
    "Chunk",
    "Embedder",
    "GraphEdge",
    "GraphNode",
    "HypergraphStore",
    "KBConfig",
    "KBManager",
    "KnowledgeBase",
    "KnowledgeGraph",
    "QueryDecomposer",
    "ReasoningChain",
    "RetrievalResult",
    "Retriever",
    "RouteDecision",
    "SplitOptions",
    "Strategy",
    "TextSplitter",
    "VectorStore",
    "create_pipe_manufacturing_graph",
    "retrieve_augmented",
]
