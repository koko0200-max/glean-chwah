"""image_processing - OCR, format conversion, thumbnails for images."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "image_processing",
    "description": "OCR, format conversion, thumbnail generation for images",
    "category": "media",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Process images for OCR, format conversion, or thumbnail generation.

    Actions:
      - ocr: Extract text from image(s) using Tesseract or EasyOCR
      - convert: Convert image format (e.g. PNG → JPG)
      - thumbnail: Generate a thumbnail (max width/height)
      - info: Get image metadata

    Args:
      - path (str): Path to the image file
      - action (str): ocr, convert, thumbnail, info
      - output_path (str): Output path (for convert/thumbnail)
      - format (str): Target format (for convert, e.g. "jpeg", "png")
      - max_width (int): Max width in pixels (for thumbnail, default 300)
      - max_height (int): Max height in pixels (for thumbnail, default 300)
      - languages (list): OCR language codes (default ["en"])
    """
    path = args.get("path", "")
    action = args.get("action", "info")
    logger = context.get("logger")

    if not path or not os.path.exists(path):
        return f"❌ Image not found: {path}"

    if logger:
        logger.debug("image_processing: action=%s path=%s", action, path)

    try:
        if action == "ocr":
            languages = args.get("languages", ["en"])
            return await _ocr_image(path, languages, logger)
        elif action == "convert":
            output_path = args.get("output_path", "")
            target_format = args.get("format", "jpeg")
            return _convert_image(path, output_path, target_format, logger)
        elif action == "thumbnail":
            output_path = args.get("output_path", "")
            max_w = int(args.get("max_width", 300))
            max_h = int(args.get("max_height", 300))
            return _generate_thumbnail(path, output_path, max_w, max_h, logger)
        elif action == "info":
            return _image_info(path, logger)
        else:
            return f"❌ Unknown action '{action}'"
    except Exception as e:
        return f"❌ image_processing error: {e}"


def _ensure_pil() -> bool:
    try:
        from PIL import Image  # noqa: F401

        return True
    except ImportError:
        return False


async def _ocr_image(path: str, languages: list[str], logger: Any) -> str:
    """Extract text from image. Try EasyOCR first, then Tesseract."""
    # Try EasyOCR
    try:
        import easyocr

        reader = easyocr.Reader(languages, gpu=False)
        results = reader.readtext(path, detail=0)
        text = "\n".join(results)
        if text.strip():
            return f"📝 OCR result:\n{text}"
        return "📝 OCR: No text found in image."
    except ImportError:
        if logger:
            logger.debug("image_processing: easyocr not available, trying tesseract")

    # Try Tesseract via pytesseract
    try:
        import pytesseract

        if _ensure_pil():
            from PIL import Image as PILImage

            img = PILImage.open(path)
            lang_str = "+".join(languages)
            text = pytesseract.image_to_string(img, lang=lang_str)
            if text.strip():
                return f"📝 OCR result (Tesseract):\n{text}"
            return "📝 OCR: No text found in image."
        else:
            return "❌ PIL/Pillow not installed. Run: pip install Pillow"
    except ImportError:
        return (
            "❌ No OCR engine available. Install one:\n"
            "  pip install easyocr  (recommended)\n"
            "  or: pip install pytesseract && apt-get install tesseract-ocr"
        )


def _convert_image(path: str, output_path: str, target_format: str, logger: Any) -> str:
    if not _ensure_pil():
        return "❌ PIL/Pillow not installed. Run: pip install Pillow"

    from PIL import Image as PILImage

    if not output_path:
        base = Path(path).stem
        target_format = target_format.lower().replace("jpg", "jpeg")
        output_path = str(Path(path).parent / f"{base}.{target_format}")

    try:
        img: PILImage.Image = PILImage.open(path)
        fmt = target_format.upper()
        if fmt == "JPG":
            fmt = "JPEG"

        # Convert RGBA to RGB for JPEG
        if fmt == "JPEG" and img.mode == "RGBA":
            background = PILImage.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            img = background

        img.save(output_path, format=fmt)
        return f"✅ Converted {path} → {output_path}"
    except Exception as e:
        return f"❌ Conversion error: {e}"


def _generate_thumbnail(path: str, output_path: str, max_w: int, max_h: int, logger: Any) -> str:
    if not _ensure_pil():
        return "❌ PIL/Pillow not installed. Run: pip install Pillow"

    from PIL import Image as PILImage

    if not output_path:
        output_path = str(Path(path).parent / f"{Path(path).stem}_thumb{Path(path).suffix}")

    try:
        img = PILImage.open(path)
        img.thumbnail((max_w, max_h))
        img.save(output_path)
        new_size = os.path.getsize(output_path)
        return f"✅ Thumbnail saved to {output_path} ({new_size} bytes)"
    except Exception as e:
        return f"❌ Thumbnail error: {e}"


def _image_info(path: str, logger: Any) -> str:
    if not _ensure_pil():
        # Fallback: use os.stat to at least get size
        stat = os.stat(path)
        return (
            f"📸 Image: {path}\n"
            f"   Size: {stat.st_size} bytes\n"
            f"   (Install Pillow for detailed metadata)"
        )

    from PIL import Image as PILImage

    try:
        img = PILImage.open(path)
        info = [
            f"📸 Image: {path}",
            f"   Dimensions: {img.width} × {img.height} px",
            f"   Format: {img.format}",
            f"   Mode: {img.mode}",
            f"   Size: {os.path.getsize(path)} bytes",
        ]
        # Try to get EXIF
        try:
            exif = getattr(img, "_getexif", lambda: None)()
            if exif:
                if 271 in exif:
                    info.append(f"   Make: {exif[271]}")
                if 272 in exif:
                    info.append(f"   Model: {exif[272]}")
                if 36867 in exif:
                    info.append(f"   Date: {exif[36867]}")
        except Exception as _exc:
            logger.debug("Non-critical error in image_processing", exc_info=True)
        return "\n".join(info)
    except Exception as e:
        return f"❌ Error reading image info: {e}"
