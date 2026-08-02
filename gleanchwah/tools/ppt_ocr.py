"""PPT/PPTX Image OCR Extraction.

Extracts embedded images from PowerPoint slides and optionally performs OCR.
Graceful degradation when optional OCR dependencies are not installed.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Optional dependencies ───────────────────────────────────────────────

_HAS_PPTX: bool = False
_HAS_PYTESSERACT: bool = False
_HAS_OCR: bool = False

try:
    from pptx import Presentation  # noqa: F401
    from pptx.util import Inches  # noqa: F401

    _HAS_PPTX = True
except ImportError:
    pass

try:
    import pytesseract  # noqa: F401
    from PIL import Image  # noqa: F401

    _HAS_PYTESSERACT = True
except ImportError:
    pass

_HAS_OCR = _HAS_PPTX and _HAS_PYTESSERACT


# ── Public API ──────────────────────────────────────────────────────────


def extract_images_from_pptx(
    pptx_path: str | Path,
    output_dir: str | Path | None = None,
    image_format: str = "png",
) -> list[dict[str, Any]]:
    """Extract all embedded images from a PowerPoint file.

    Args:
        pptx_path: Path to .pptx file.
        output_dir: Directory to save extracted images. Uses temp dir if None.
        image_format: Output format ('png' or 'jpg').

    Returns:
        List of dicts: {'slide_index': int, 'image_index': int,
                         'saved_path': str, 'content_type': str}.

    Raises:
        ImportError: If python-pptx is not installed.
        FileNotFoundError: If the file does not exist.
    """
    if not _HAS_PPTX:
        raise ImportError(
            "python-pptx is required for image extraction. "
            "Install with: pip install python-pptx Pillow"
        )

    import io

    from PIL import Image
    from pptx import Presentation

    path = Path(pptx_path)
    if not path.exists():
        raise FileNotFoundError(f"PPTX file not found: {path}")

    if output_dir is None:
        output_dir = Path(tempfile.gettempdir()) / f"{path.stem}_images"
    else:
        output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)

    prs = Presentation(str(path))
    results: list[dict[str, Any]] = []

    for slide_idx, slide in enumerate(prs.slides, start=1):
        img_idx = 0
        for shape in slide.shapes:
            if shape.shape_type == 13:  # MSO_SHAPE_TYPE.PICTURE
                img_idx += 1
                image = shape.image
                content_type = (
                    image.content_type.split("/")[-1]
                    if "/" in image.content_type
                    else image.content_type
                )
                ext = (
                    content_type if content_type in ("png", "jpeg", "gif", "bmp") else image_format
                )
                if ext == "jpeg":
                    ext = "jpg"

                saved_name = f"slide{slide_idx:03d}_img{img_idx:02d}.{ext}"
                saved_path = output_dir / saved_name

                try:
                    # Convert to target format if needed
                    img_bytes = io.BytesIO(image.blob)
                    pil_img = Image.open(img_bytes)
                    if pil_img.mode in ("RGBA", "P"):
                        pil_img = pil_img.convert("RGB")
                    pil_img.save(str(saved_path), format=ext.upper())
                    results.append(
                        {
                            "slide_index": slide_idx,
                            "image_index": img_idx,
                            "saved_path": str(saved_path),
                            "content_type": image.content_type,
                            "size_bytes": len(image.blob),
                        }
                    )
                    logger.debug(
                        "Extracted slide %d image %d: %s (%d bytes)",
                        slide_idx,
                        img_idx,
                        saved_name,
                        len(image.blob),
                    )
                except Exception as exc:
                    logger.warning(
                        "Failed to extract slide %d image %d: %s", slide_idx, img_idx, exc
                    )

    return results


def ocr_images(
    image_paths: list[str | Path],
    lang: str = "chi_sim+eng",
) -> list[dict[str, Any]]:
    """Run OCR on a list of images using Tesseract.

    Args:
        image_paths: List of image file paths.
        lang: Tesseract language string (e.g., 'chi_sim+eng', 'eng').

    Returns:
        List of dicts: {'file_path': str, 'text': str, 'confidence': float}.

    Raises:
        ImportError: If pytesseract is not installed.
    """
    if not _HAS_PYTESSERACT:
        raise ImportError(
            "pytesseract and Pillow are required for OCR. "
            "Install with: pip install pytesseract Pillow"
        )

    import pytesseract
    from PIL import Image

    results: list[dict[str, Any]] = []
    for img_path in image_paths:
        p = Path(img_path)
        if not p.exists():
            logger.warning("Image not found, skipping: %s", p)
            continue

        try:
            img = Image.open(str(p))
            text = pytesseract.image_to_string(img, lang=lang)
            # Confidence is available via image_to_data
            data = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT)
            conf_values = [int(c) for c in data.get("conf", []) if c != "-1"]
            avg_conf = round(sum(conf_values) / len(conf_values), 2) if conf_values else 0.0

            results.append(
                {
                    "file_path": str(p),
                    "text": text.strip(),
                    "confidence": avg_conf,
                }
            )
            logger.debug("OCR done: %s (confidence=%.1f)", p.name, avg_conf)
        except Exception as exc:
            logger.error("OCR failed for %s: %s", p, exc)
            results.append(
                {
                    "file_path": str(p),
                    "text": "",
                    "confidence": 0.0,
                    "error": str(exc),
                }
            )

    return results


def extract_and_ocr_pptx(
    pptx_path: str | Path,
    lang: str = "chi_sim+eng",
) -> dict[str, Any]:
    """Full pipeline: extract images from PPTX and run OCR.

    Args:
        pptx_path: Path to .pptx file.
        lang: Tesseract language string.

    Returns:
        Dict with 'images_extracted', 'ocr_results', 'capabilities'.
    """
    capabilities = {
        "pptx_extraction": _HAS_PPTX,
        "ocr": _HAS_PYTESSERACT,
    }

    if not _HAS_PPTX:
        return {
            "images_extracted": [],
            "ocr_results": [],
            "capabilities": capabilities,
            "warning": (
                "python-pptx is not installed. Install with: pip install python-pptx Pillow"
            ),
        }

    images = extract_images_from_pptx(pptx_path)
    paths = [img["saved_path"] for img in images]

    ocr_results: list[dict[str, Any]] = []
    if _HAS_PYTESSERACT and paths:
        ocr_results = ocr_images(paths, lang=lang)
    elif paths:
        ocr_results = [
            {"file_path": p, "text": "[OCR not available]", "confidence": 0.0} for p in paths
        ]

    return {
        "images_extracted": images,
        "ocr_results": ocr_results,
        "capabilities": capabilities,
        "total_images": len(images),
    }


def check_capabilities() -> dict[str, bool]:
    """Return availability of PPT/OCR dependencies."""
    return {
        "python_pptx": _HAS_PPTX,
        "pytesseract": _HAS_PYTESSERACT,
        "full_ocr_pipeline": _HAS_OCR,
    }


__all__ = [
    "check_capabilities",
    "extract_and_ocr_pptx",
    "extract_images_from_pptx",
    "ocr_images",
    "ppt_check_capabilities",
]

# Backward-compatible alias
ppt_check_capabilities = check_capabilities
