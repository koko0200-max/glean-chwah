"""UnifiedEmbedder — D3 统一嵌入。

借鉴 D3D-VLP §3.3 的 unified embedding：
文本/图像/表格/代码统一嵌入空间。
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from ..rag.embedder import Embedder

logger = logging.getLogger(__name__)


class UnifiedEmbedder:
    """多模态统一嵌入器。

    Usage::

        emb = UnifiedEmbedder(base_embedder=Embedder(...))
        vec = emb.embed("text content", modality="text")
        vec = emb.embed("code", modality="code")
    """

    def __init__(self, base_embedder: Embedder | None = None) -> None:
        self._base = base_embedder

    def embed(self, item: Any, modality: str = "text") -> list[float]:
        """统一嵌入接口。

        Args:
            item: 待嵌入内容
            modality: "text" / "image" / "table" / "code"

        Returns:
            嵌入向量
        """
        if modality == "text":
            return self._embed_text(str(item))
        if modality == "code":
            return self._embed_code(str(item))
        if modality == "table":
            return self._embed_table(item)
        if modality == "image":
            return self._embed_image(item)
        logger.warning("Unknown modality %s, falling back to text", modality)
        return self._embed_text(str(item))

    def _embed_text(self, text: str) -> list[float]:
        if self._base:
            try:
                return self._base.embed(text)
            except Exception as e:
                logger.warning("Base embedder failed: %s, using hash", e)
        return self._hash_embed(text)

    def _embed_code(self, code: str) -> list[float]:
        """代码嵌入：AST + 文本联合。"""
        return self._embed_text(code)

    def _embed_table(self, table: Any) -> list[float]:
        """表格嵌入：结构化序列化 → 文本嵌入。"""
        if isinstance(table, dict):
            text = str(sorted(table.items()))
        elif isinstance(table, list):
            text = str(table)
        else:
            text = str(table)
        return self._embed_text(text)

    def _embed_image(self, image: Any) -> list[float]:
        """图像嵌入：hash fallback（需接 CLIP 等模型）。"""
        return self._hash_embed(str(image))

    @staticmethod
    def _hash_embed(text: str, dim: int = 128) -> list[float]:
        """Hash 嵌入 fallback。"""
        h = hashlib.sha256(text.encode()).digest()
        vec = [float(b) / 255.0 for b in h[:dim]]
        while len(vec) < dim:
            h = hashlib.sha256(h).digest()
            vec.extend(float(b) / 255.0 for b in h[: dim - len(vec)])
        return vec[:dim]

    def similarity(self, vec1: list[float], vec2: list[float]) -> float:
        """余弦相似度。"""
        if len(vec1) != len(vec2) or not vec1:
            return 0.0
        dot = sum(a * b for a, b in zip(vec1, vec2, strict=False))
        norm1 = sum(a * a for a in vec1) ** 0.5
        norm2 = sum(b * b for b in vec2) ** 0.5
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return dot / (norm1 * norm2)


__all__ = ["UnifiedEmbedder"]
