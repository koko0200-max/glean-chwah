"""Multimodal input gateway for GleanChwah.

Routes heterogeneous inputs (text / image / audio / document) to the
appropriate adapter and returns a normalized text representation that can
be fed into the UnifiedAgent pipeline.

All adapters degrade gracefully when their optional dependencies are missing.
"""

from __future__ import annotations

from gleanchwah.multimodal.gateway import (
    Modality,
    MultimodalResult,
    classify_path,
    process_bytes,
    process_file,
)

__all__ = ["Modality", "MultimodalResult", "process_file", "process_bytes", "classify_path"]
