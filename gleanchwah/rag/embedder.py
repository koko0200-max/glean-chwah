"""Embedder — text embedding engine.

Supports:
1. BGE models via sentence-transformers (local, CPU-friendly)
2. LLM API-based embeddings (remote)
3. Simple hash-based embeddings (zero-dependency fallback)
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

logger = logging.getLogger(__name__)


class Embedder:
    """Text embedding engine.

    Args:
        model_name: HuggingFace model name (e.g. BAAI/bge-small-zh-v1.5).
        use_local: Use local sentence-transformers (True) or API (False).
        api_client: OpenAI-compatible API client (for API mode).
        api_model: Model name for API embedding.
        dimension: Embedding dimension override.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-small-zh-v1.5",
        use_local: bool = True,
        api_client: Any = None,
        api_model: str = "text-embedding-3-small",
        dimension: int = 384,
    ) -> None:
        self.model_name = model_name
        self.use_local = use_local
        self.api_client = api_client
        self.api_model = api_model
        self.dimension = dimension
        self._model = None
        self._loaded = False

    def _load_local_model(self) -> bool:
        """Lazy-load local sentence-transformers model."""
        if self._loaded:
            return True
        try:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(
                self.model_name,
                device="cpu",
                local_files_only=False,
            )
            self._loaded = True
            logger.debug("Loaded embedding model: %s", self.model_name)
            return True
        except Exception as e:
            logger.warning(
                "Failed to load local model '%s': %s. Falling back to hash.",
                self.model_name,
                e,
            )
            return False

    def embed(self, text: str) -> list[float]:
        """Embed a single text string."""
        if self.use_local and self._load_local_model() and self._model is not None:
            vec = self._model.encode(text, normalize_embeddings=True).tolist()
            return vec[: self.dimension]

        if self.api_client is not None:
            return self._embed_via_api(text)

        return self._embed_via_hash(text)

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts."""
        if not texts:
            return []

        if self.use_local and self._load_local_model() and self._model is not None:
            vecs = self._model.encode(
                texts,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            return [v[: self.dimension].tolist() for v in vecs]

        return [self.embed(t) for t in texts]

    def _embed_via_api(self, text: str) -> list[float]:
        """Embed using remote API."""
        try:
            response = self.api_client.embeddings.create(
                model=self.api_model,
                input=text,
            )
            return response.data[0].embedding[: self.dimension]
        except Exception as e:
            logger.warning("API embedding failed: %s. Using hash.", e)
            return self._embed_via_hash(text)

    @staticmethod
    def _embed_via_hash(text: str, dim: int = 384) -> list[float]:
        """Zero-dependency hash-based embedding fallback."""
        h = hashlib.sha256(text.encode("utf-8")).hexdigest()
        # Repeat hash to ensure enough characters
        h_full = (h * ((dim * 2) // len(h) + 1))[: dim * 2]
        vec = []
        for i in range(dim):
            chunk = h_full[i * 2 : i * 2 + 2]
            val = int(chunk, 16) / 255.0
            vec.append(val * 2 - 1)  # Normalize to [-1, 1]
        return vec

    def similarity(self, a: list[float], b: list[float]) -> float:
        """Compute cosine similarity between two vectors."""
        import math

        dot = sum(x * y for x, y in zip(a, b))  # noqa: B905
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(y * y for y in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)
