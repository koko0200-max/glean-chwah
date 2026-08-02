"""UnifiedEmbedder 测试 — D3 统一嵌入。"""

from __future__ import annotations

from gleanchwah.rag.unified_embedder import UnifiedEmbedder


class TestUnifiedEmbedder:
    def test_embed_text(self):
        emb = UnifiedEmbedder()
        vec = emb.embed("hello world", modality="text")
        assert len(vec) == 128
        assert all(0.0 <= v <= 1.0 for v in vec)

    def test_embed_code(self):
        emb = UnifiedEmbedder()
        vec = emb.embed("def foo(): pass", modality="code")
        assert len(vec) == 128

    def test_embed_table_dict(self):
        emb = UnifiedEmbedder()
        vec = emb.embed({"key": "value"}, modality="table")
        assert len(vec) == 128

    def test_embed_table_list(self):
        emb = UnifiedEmbedder()
        vec = emb.embed([1, 2, 3], modality="table")
        assert len(vec) == 128

    def test_embed_image(self):
        emb = UnifiedEmbedder()
        vec = emb.embed("image_data", modality="image")
        assert len(vec) == 128

    def test_embed_unknown_modality_fallback(self):
        emb = UnifiedEmbedder()
        vec = emb.embed("test", modality="unknown")
        assert len(vec) == 128

    def test_hash_embed_deterministic(self):
        vec1 = UnifiedEmbedder._hash_embed("test")
        vec2 = UnifiedEmbedder._hash_embed("test")
        assert vec1 == vec2

    def test_hash_embed_different_inputs(self):
        vec1 = UnifiedEmbedder._hash_embed("test1")
        vec2 = UnifiedEmbedder._hash_embed("test2")
        assert vec1 != vec2

    def test_similarity_identical(self):
        emb = UnifiedEmbedder()
        vec = emb.embed("test")
        assert emb.similarity(vec, vec) > 0.99

    def test_similarity_orthogonal(self):
        emb = UnifiedEmbedder()
        vec1 = [1.0, 0.0, 0.0]
        vec2 = [0.0, 1.0, 0.0]
        assert abs(emb.similarity(vec1, vec2)) < 0.01

    def test_similarity_empty(self):
        emb = UnifiedEmbedder()
        assert emb.similarity([], []) == 0.0

    def test_similarity_different_lengths(self):
        emb = UnifiedEmbedder()
        assert emb.similarity([1.0], [1.0, 2.0]) == 0.0
