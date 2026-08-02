"""DocLoader — file detection, format identification, and preprocessing.

Handles:
- File type detection (PDF, Office, images, text)
- Language auto-detection
- OCR necessity determination
- Large document sliding-window splitting
"""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Supported file types with their MIME categories
SUPPORTED_EXTENSIONS: dict[str, str] = {
    # PDF
    ".pdf": "pdf",
    # Office
    ".docx": "office",
    ".doc": "office",
    ".pptx": "office",
    ".ppt": "office",
    ".xlsx": "office",
    ".xls": "office",
    # Images (need OCR)
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".tiff": "image",
    ".tif": "image",
    ".bmp": "image",
    # Text
    ".txt": "text",
    ".md": "text",
    ".csv": "text",
    ".json": "text",
    ".html": "text",
    ".htm": "text",
    ".xml": "text",
}

# Extensions that typically require OCR (scanned/images)
OCR_EXTENSIONS: set[str] = {".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp"}


class DocLoader:
    """File loader and preprocessor for document pipeline."""

    def __init__(self, max_file_size_mb: int = 100) -> None:
        self.max_file_size_mb = max_file_size_mb

    def detect_type(self, file_path: str | Path) -> str:
        """Detect document type category."""
        ext = Path(file_path).suffix.lower()
        if ext in SUPPORTED_EXTENSIONS:
            return SUPPORTED_EXTENSIONS[ext]
        # Fallback to MIME
        mime, _ = mimetypes.guess_type(str(file_path))
        if mime:
            if "pdf" in mime:
                return "pdf"
            if "image" in mime:
                return "image"
            if "word" in mime or "document" in mime:
                return "office"
            if "text" in mime:
                return "text"
        return "unknown"

    def needs_ocr(self, file_path: str | Path) -> bool:
        """Determine if OCR is needed."""
        ext = Path(file_path).suffix.lower()
        return ext in OCR_EXTENSIONS

    def validate(self, file_path: str | Path) -> str | None:
        """Validate file before processing. Returns error message or None."""
        path = Path(file_path)
        if not path.exists():
            return f"File not found: {file_path}"
        if not path.is_file():
            return f"Not a file: {file_path}"
        size_mb = path.stat().st_size / (1024 * 1024)
        if size_mb > self.max_file_size_mb:
            return f"File too large: {size_mb:.1f}MB (max {self.max_file_size_mb}MB)"
        ext = path.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            return f"Unsupported file type: {ext}"
        return None

    def detect_language(self, text: str) -> str:
        """Simple language detection based on character distribution."""
        if not text.strip():
            return "unknown"
        chinese_chars = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        total = len(text.strip())
        ratio = chinese_chars / total if total > 0 else 0
        if ratio > 0.1:
            return "zh"
        # Check for other scripts
        latin = sum(1 for c in text if c.isascii() and c.isalpha())
        latin_ratio = latin / total if total > 0 else 0
        if latin_ratio > 0.5:
            return "en"
        return "mixed"

    def get_file_info(self, file_path: str | Path) -> dict[str, Any]:
        """Get file metadata."""
        path = Path(file_path)
        stat = path.stat()
        return {
            "name": path.name,
            "path": str(path.absolute()),
            "size_bytes": stat.st_size,
            "size_mb": stat.st_size / (1024 * 1024),
            "extension": path.suffix.lower(),
            "doc_type": self.detect_type(file_path),
            "needs_ocr": self.needs_ocr(file_path),
            "modified_at": stat.st_mtime,
        }

    def read_raw(self, file_path: str | Path) -> bytes:
        """Read raw file bytes."""
        with open(file_path, "rb") as f:
            return f.read()

    @staticmethod
    def list_supported() -> list[str]:
        """List all supported file extensions."""
        return sorted(SUPPORTED_EXTENSIONS.keys())
