"""Ebook Parser — AZW3 / MOBI format metadata and text extraction.

Supports optional mobi library for full text extraction.
Graceful degradation returns file metadata only when library is unavailable.
"""

from __future__ import annotations

import logging
from datetime import UTC
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Optional dependencies ───────────────────────────────────────────────

_HAS_MOBI: bool = False

try:
    import mobi  # noqa: F401

    _HAS_MOBI = True
except ImportError:
    pass

SUPPORTED_EXTENSIONS: set[str] = {".azw3", ".azw", ".mobi", ".prc", ".kfx"}


# ── Magic bytes / header detection ──────────────────────────────────────

_MOBI_MAGICS: list[bytes] = [
    b"BOOKMOBI",
    b"TEXtREAd",
]


def _detect_ebook_format(file_path: Path) -> str | None:
    """Detect ebook format by reading the file header."""
    try:
        with open(file_path, "rb") as f:
            header = f.read(128)
        for magic in _MOBI_MAGICS:
            if magic in header:
                return "mobi"
        # AZW3/KFX are encrypted MOBI variants
        if file_path.suffix.lower() in (".azw3", ".azw", ".kfx"):
            return file_path.suffix.lower().lstrip(".")
    except Exception as _exc:
        pass
    return None


def _parse_with_mobi_library(file_path: Path) -> dict[str, Any] | None:
    """Use the mobi library for full metadata extraction."""
    if not _HAS_MOBI:
        return None

    try:
        from mobi import Mobi

        book = Mobi(str(file_path))
        book.parse()

        meta: dict[str, Any] = {
            "title": getattr(book, "title", ""),
            "author": getattr(book, "author", ""),
            "publisher": getattr(book, "publisher", ""),
            "language": getattr(book, "language", ""),
            "isbn": getattr(book, "isbn", ""),
            "publication_date": getattr(book, "publish_date", ""),
        }

        # Try to get cover image flag
        if hasattr(book, "has_images"):
            meta["has_images"] = book.has_images

        return {k: v for k, v in meta.items() if v}  # filter empty

    except Exception as exc:
        logger.debug("mobi library failed: %s", exc)
        return {"_mobi_library_error": str(exc)}


# ── Public API ──────────────────────────────────────────────────────────


def parse_ebook_metadata(file_path: str | Path) -> dict[str, Any]:
    """Extract metadata from an ebook file (.azw3, .mobi, .prc, .kfx).

    Attempts full extraction via the ``mobi`` library if installed;
    otherwise falls back to basic file stat metadata and format detection.

    Args:
        file_path: Path to the ebook file.

    Returns:
        Dict with keys: file_path, file_size_mb, format, modify_time,
        and optionally title/author/publisher if mobi library is available.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Ebook file not found: {path}")

    stat = path.stat()
    fmt = _detect_ebook_format(path)
    is_supported = path.suffix.lower() in SUPPORTED_EXTENSIONS

    result: dict[str, Any] = {
        "file_path": str(path),
        "file_size_mb": round(stat.st_size / (1024 * 1024), 2),
        "file_size_bytes": stat.st_size,
        "extension": path.suffix.lower(),
        "detected_format": fmt or "unknown",
        "is_supported_ebook": is_supported,
        "mobi_library_available": _HAS_MOBI,
    }

    # Add timestamps
    from datetime import datetime

    try:
        result["modify_time"] = datetime.fromtimestamp(stat.st_mtime, tz=UTC).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    except Exception as _exc:
        result["modify_time"] = "N/A"

    # Try mobi library
    if is_supported and _HAS_MOBI:
        mobi_meta = _parse_with_mobi_library(path)
        if mobi_meta:
            result.update(mobi_meta)
    elif is_supported and not _HAS_MOBI:
        result["_warning"] = (
            "mobi library not installed. Only basic file metadata available. "
            "Install with: pip install mobi"
        )
    elif not is_supported:
        result["_warning"] = (
            f"Unsupported ebook format: {path.suffix}. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    return result


def extract_ebook_text(file_path: str | Path) -> dict[str, Any]:
    """Extract full text content from an ebook file.

    Args:
        file_path: Path to the ebook file.

    Returns:
        Dict with 'metadata' and 'text' (or 'error' if extraction fails).

    Raises:
        ImportError: If mobi library is not installed.
        FileNotFoundError: If the file does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Ebook file not found: {path}")

    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported ebook format: {path.suffix}. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    if not _HAS_MOBI:
        raise ImportError(
            "mobi library is required for text extraction. Install with: pip install mobi"
        )

    meta = parse_ebook_metadata(path)

    try:
        from mobi import Mobi

        book = Mobi(str(path))
        book.parse()

        # Extract text content
        text = ""
        if hasattr(book, "read"):
            try:
                text = book.read()
            except Exception as _exc:
                pass

        if not text and hasattr(book, "records"):
            # Try to concatenate record texts
            parts: list[str] = []
            for record in getattr(book, "records", []):
                if hasattr(record, "text"):
                    parts.append(record.text)
            text = "\n".join(parts)

        return {
            "metadata": meta,
            "text": text,
            "text_length": len(text),
        }

    except Exception as exc:
        logger.error("Failed to extract ebook text: %s", exc)
        return {
            "metadata": meta,
            "text": "",
            "text_length": 0,
            "error": str(exc),
        }


def check_capabilities() -> dict[str, bool]:
    """Return availability of ebook parsing dependencies."""
    return {
        "mobi_library": _HAS_MOBI,
        "format_detection": True,  # Always available via magic bytes
        "basic_metadata": True,  # Always available via os.stat
    }


def get_supported_formats() -> list[str]:
    """Return list of supported ebook file extensions."""
    return sorted(SUPPORTED_EXTENSIONS)


__all__ = [
    "check_capabilities",
    "ebook_check_capabilities",
    "extract_ebook_text",
    "get_supported_formats",
    "parse_ebook_metadata",
]

# Backward-compatible alias
ebook_check_capabilities = check_capabilities
