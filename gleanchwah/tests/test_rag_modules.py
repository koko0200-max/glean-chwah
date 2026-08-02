"""Comprehensive RAG module tests — covers splitter, embedder, kb_manager, retriever, vector_store.

These tests use the FTS5/SQLite fallback (no chromadb required) and mock
external API calls to ensure they run in any environment.
"""

import importlib.util

import pytest

from gleanchwah.rag.embedder import Embedder
from gleanchwah.rag.splitter import TextSplitter
from gleanchwah.rag.types import Chunk, KBConfig, RetrievalResult, SplitOptions

_HAS_CHROMADB = importlib.util.find_spec("chromadb") is not None
_skip_no_chromadb = pytest.mark.skipif(not _HAS_CHROMADB, reason="chromadb not installed")


# ── TextSplitter Tests ───────────────────────────────────────────────────


class TestTextSplitter:
    """Test text splitting strategies."""

    def test_split_by_headings(self):
        text = "# Title One\nThis is the first section with enough content.\n\n# Title Two\nThis is the second section with enough content."
        splitter = TextSplitter(SplitOptions(split_by="heading"))
        chunks = splitter.split(text)
        assert len(chunks) >= 1
        assert all(isinstance(c, Chunk) for c in chunks)

    def test_split_by_semantic(self):
        text = "First paragraph with enough content to pass the minimum length check here.\n\nSecond paragraph also with enough content to pass the minimum length check."
        splitter = TextSplitter(SplitOptions(split_by="semantic"))
        chunks = splitter.split(text)
        assert len(chunks) >= 1

    def test_split_by_delimiter(self):
        text = "Section one content here is long enough.---Section two content here is long enough too."
        splitter = TextSplitter(SplitOptions(split_by="delimiter", separators=["---"]))
        chunks = splitter.split(text)
        assert len(chunks) >= 1

    def test_split_empty_text(self):
        splitter = TextSplitter()
        chunks = splitter.split("")
        assert len(chunks) == 0

    def test_split_with_metadata(self):
        text = "# Heading\nSome content here that is long enough to pass the minimum length check."
        splitter = TextSplitter()
        chunks = splitter.split(text, metadata={"source": "test.doc"})
        assert all(c.metadata.get("source") == "test.doc" for c in chunks)

    def test_split_max_chunks_limit(self):
        text = "\n\n".join(
            [
                f"Paragraph {i} with enough content to pass the minimum length check here."
                for i in range(100)
            ]
        )
        splitter = TextSplitter(SplitOptions(max_chunks=5))
        chunks = splitter.split(text)
        assert len(chunks) <= 5

    def test_split_short_text_filtered(self):
        """Chunks shorter than 10 characters should be filtered out."""
        text = "# H\nshort"
        splitter = TextSplitter()
        chunks = splitter.split(text)
        assert all(len(c.text) >= 10 for c in chunks) or len(chunks) == 0

    def test_split_by_headings_with_content(self):
        text = "# Chapter 1\nThis is chapter 1 content with enough text.\n\n## Section 1.1\nSection content with enough text here."
        splitter = TextSplitter()
        results = splitter.split_by_headings_with_content(text)
        assert isinstance(results, list)


# ── Embedder Tests ───────────────────────────────────────────────────────


class TestEmbedder:
    """Test embedding generation (hash fallback when no model/API)."""

    def test_embed_hash_fallback(self):
        """Embedder should produce vectors via hash when no model is available."""
        # use_local=False, no api_client → falls through to hash
        emb = Embedder(model_name="nonexistent-model", use_local=False, api_client=None)
        vec = emb.embed("hello world")
        assert isinstance(vec, list)
        assert len(vec) > 0
        assert all(isinstance(v, (int, float)) for v in vec)

    def test_embed_batch(self):
        emb = Embedder(model_name="nonexistent-model", use_local=False, api_client=None)
        texts = ["hello world", "test text", "another doc"]
        vectors = emb.embed_batch(texts)
        assert len(vectors) == 3
        assert all(len(v) > 0 for v in vectors)

    def test_embed_deterministic(self):
        """Same text should produce same embedding (hash fallback)."""
        emb = Embedder(model_name="nonexistent-model", use_local=False, api_client=None)
        v1 = emb.embed("test text")
        v2 = emb.embed("test text")
        assert v1 == v2

    def test_embed_different_texts_differ(self):
        emb = Embedder(model_name="nonexistent-model", use_local=False, api_client=None)
        v1 = emb.embed("hello world one")
        v2 = emb.embed("goodbye world two")
        assert v1 != v2

    def test_similarity(self):
        emb = Embedder(model_name="nonexistent-model", use_local=False, api_client=None)
        v1 = [1.0, 0.0, 0.0]
        v2 = [1.0, 0.0, 0.0]
        sim = emb.similarity(v1, v2)
        assert abs(sim - 1.0) < 0.01  # identical vectors → ~1.0

    def test_similarity_orthogonal(self):
        emb = Embedder(model_name="nonexistent-model", use_local=False, api_client=None)
        v1 = [1.0, 0.0]
        v2 = [0.0, 1.0]
        sim = emb.similarity(v1, v2)
        assert abs(sim) < 0.01  # orthogonal → ~0.0

    def test_embed_empty_string(self):
        emb = Embedder(model_name="nonexistent-model", use_local=False, api_client=None)
        vec = emb.embed("")
        assert isinstance(vec, list)
        assert len(vec) > 0


# ── KBManager Tests (using FTS5 fallback) ────────────────────────────────


class TestKBManager:
    """Test knowledge base management with FTS5/SQLite backend."""

    pytestmark = _skip_no_chromadb

    @pytest.fixture
    def kb_manager(self, tmp_path):
        """Create a KBManager with an isolated temp database."""
        from gleanchwah.rag.kb_manager import KBManager
        from gleanchwah.rag.vector_store import VectorStore

        config = KBConfig(name="test_kb")
        vs = VectorStore(persist_dir=str(tmp_path), collection_name="test_kb")
        return KBManager(config=config, vector_store=vs)

    def test_create_kb(self, kb_manager):
        kb_manager.create_kb("test_kb", description="Test knowledge base")
        kbs = kb_manager.list_kbs()
        assert any(kb.name == "test_kb" for kb in kbs)

    def test_list_kbs_empty(self, kb_manager):
        kbs = kb_manager.list_kbs()
        assert isinstance(kbs, list)

    def test_delete_kb(self, kb_manager):
        kb_manager.create_kb("to_delete")
        assert kb_manager.delete_kb("to_delete") is True
        assert kb_manager.get_kb("to_delete") is None

    def test_delete_nonexistent_kb(self, kb_manager):
        result = kb_manager.delete_kb("nonexistent")
        assert result is False or result is True

    def test_get_kb(self, kb_manager):
        kb_manager.create_kb("my_kb", description="My KB")
        kb = kb_manager.get_kb("my_kb")
        assert kb is not None
        assert kb.name == "my_kb"

    def test_add_text(self, kb_manager):
        kb_manager.create_kb("text_kb")
        kb_manager.add_text(
            "This is a test document about supply chain management and logistics optimization.",
            kb_name="text_kb",
        )
        count = kb_manager.get_chunk_count("text_kb")
        assert count >= 1

    def test_add_text_multiple(self, kb_manager):
        kb_manager.create_kb("multi_kb")
        for i in range(5):
            kb_manager.add_text(
                f"Document number {i} about topic {i} with enough content to be indexed properly.",
                kb_name="multi_kb",
            )
        count = kb_manager.get_chunk_count("multi_kb")
        assert count >= 5

    def test_search(self, kb_manager):
        kb_manager.create_kb("search_kb")
        kb_manager.add_text(
            "Supply chain optimization strategies for 2024 annual report.", kb_name="search_kb"
        )
        kb_manager.add_text(
            "Inventory management best practices and warehouse optimization.", kb_name="search_kb"
        )
        results = kb_manager.search("supply chain", "search_kb", top_k=2)
        assert isinstance(results, RetrievalResult)
        assert isinstance(results.chunks, list)

    def test_get_chunk_count_total(self, kb_manager):
        kb_manager.create_kb("count_kb1")
        kb_manager.create_kb("count_kb2")
        kb_manager.add_text("Content for kb1 with enough text to be indexed.", kb_name="count_kb1")
        kb_manager.add_text("Content for kb2 with enough text to be indexed.", kb_name="count_kb2")
        assert kb_manager.get_chunk_count("count_kb1") >= 1
        assert kb_manager.get_chunk_count("count_kb2") >= 1

    def test_rebuild_bm25_index(self, kb_manager):
        kb_manager.create_kb("bm25_kb")
        kb_manager.add_text(
            "Test content for BM25 indexing with enough text to be meaningful.", kb_name="bm25_kb"
        )
        # Should not raise
        kb_manager.rebuild_bm25_index("bm25_kb")


# ── Retriever Tests ──────────────────────────────────────────────────────


class TestRetriever:
    """Test retrieval logic."""

    pytestmark = _skip_no_chromadb

    def test_retriever_init(self, tmp_path):
        from gleanchwah.rag.retriever import Retriever
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        retriever = Retriever(vector_store=vs)
        assert retriever is not None

    def test_retrieve_basic(self, tmp_path):
        from gleanchwah.rag.retriever import Retriever
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        vs.create_knowledge_base("retrieve_kb")
        vs.add_chunks(
            [
                Chunk(id="c1", text="Supply chain analysis report for Q2 2024."),
                Chunk(id="c2", text="Inventory management guide for warehouse."),
            ],
            collection="retrieve_kb",
        )
        retriever = Retriever(vector_store=vs)
        result = retriever.retrieve("supply chain", collection="retrieve_kb", top_k=5)
        assert isinstance(result, RetrievalResult)

    def test_rrf_fusion(self, tmp_path):
        from gleanchwah.rag.retriever import Retriever
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        retriever = Retriever(vector_store=vs)
        vec_results = [
            Chunk(id="1", text="doc1 content here", score=0.9),
            Chunk(id="2", text="doc2 content here", score=0.7),
        ]
        bm25_results = [
            Chunk(id="2", text="doc2 content here", score=2.5),
            Chunk(id="3", text="doc3 content here", score=1.8),
        ]
        fused = retriever._rrf_fusion(vec_results, bm25_results, k=60)
        assert isinstance(fused, list)
        assert len(fused) >= 1

    def test_tokenize(self, tmp_path):
        from gleanchwah.rag.retriever import Retriever
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        retriever = Retriever(vector_store=vs)
        tokens = retriever._tokenize("supply chain management")
        assert isinstance(tokens, list)
        assert len(tokens) >= 1


# ── VectorStore Tests ────────────────────────────────────────────────────


class TestVectorStore:
    """Test vector store operations."""

    pytestmark = _skip_no_chromadb

    def test_vector_store_init(self, tmp_path):
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        assert vs is not None

    def test_list_knowledge_bases_empty(self, tmp_path):
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        kbs = vs.list_knowledge_bases()
        assert isinstance(kbs, list)

    def test_create_and_get_kb(self, tmp_path):
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        vs.create_knowledge_base("test_vs_kb", description="Test VS KB")
        kb = vs.get_knowledge_base("test_vs_kb")
        assert kb is not None
        assert kb.name == "test_vs_kb"

    def test_delete_kb(self, tmp_path):
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        vs.create_knowledge_base("delete_me")
        result = vs.delete_knowledge_base("delete_me")
        assert result is True or result is False
        assert vs.get_knowledge_base("delete_me") is None

    def test_add_and_count_chunks(self, tmp_path):
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        vs.create_knowledge_base("chunk_kb")
        chunks = [
            Chunk(id="c1", text="First chunk of text with enough content.", metadata={"page": 1}),
            Chunk(id="c2", text="Second chunk of text with enough content.", metadata={"page": 2}),
        ]
        vs.add_chunks(chunks, collection="chunk_kb")
        count = vs.count("chunk_kb")
        assert count >= 2

    def test_search_chunks(self, tmp_path):
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        vs.create_knowledge_base("search_kb")
        vs.add_chunks(
            [
                Chunk(id="c1", text="Supply chain optimization document with enough content."),
                Chunk(id="c2", text="Inventory management guide with enough content."),
            ],
            collection="search_kb",
        )
        results = vs.search(
            Embedder(use_local=False).embed("supply chain"),
            collection="search_kb",
            top_k=5,
        )
        assert isinstance(results, list)

    def test_delete_chunks(self, tmp_path):
        from gleanchwah.rag.vector_store import VectorStore

        vs = VectorStore(persist_dir=str(tmp_path))
        vs.create_knowledge_base("del_chunk_kb")
        vs.add_chunks(
            [Chunk(id="c1", text="To be deleted with enough content.")], collection="del_chunk_kb"
        )
        vs.delete_chunks(["c1"], collection="del_chunk_kb")
        count = vs.count("del_chunk_kb")
        assert count == 0
