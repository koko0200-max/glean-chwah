"""Multimodal gateway — classify and convert inputs to normalized text.

Adapters:
    - text   : passthrough
    - image  : OCR via ``image_processing`` skill (EasyOCR / Tesseract)
    - audio  : STT via ``gleanchwah.speech.STT`` (whisper / speech_recognition)
    - vision : vision skill caption (falls back to OCR when not available)
    - doc    : extract text from pdf/docx (best-effort)
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tiff", ".webp"}
_AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".flac"}
_DOC_EXT = {".pdf", ".docx", ".html", ".htm"}


class Modality:
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VISION = "vision"
    DOC = "doc"


@dataclass
class MultimodalResult:
    modality: str
    text: str
    meta: dict[str, Any] = field(default_factory=dict)

    def to_prompt(self) -> str:
        """Return a prompt-friendly representation."""
        if self.modality == Modality.TEXT:
            return self.text
        label = {
            Modality.IMAGE: "图片内容(OCR)",
            Modality.AUDIO: "语音转写(STT)",
            Modality.VISION: "视觉理解",
            Modality.DOC: "文档内容",
        }.get(self.modality, self.modality)
        return f"[{label}]\n{self.text}"


def classify_path(path: str | Path) -> str:
    """Infer modality from a file extension."""
    ext = Path(path).suffix.lower()
    if ext in _IMAGE_EXT:
        return Modality.IMAGE
    if ext in _AUDIO_EXT:
        return Modality.AUDIO
    if ext in _DOC_EXT:
        return Modality.DOC
    return Modality.TEXT


async def process_file(path: str | Path, *, languages: list[str] | None = None) -> MultimodalResult:
    """Process a file and return normalized text."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"input not found: {p}")
    modality = classify_path(p)
    languages = languages or ["zh", "en"]

    if modality == Modality.TEXT:
        return MultimodalResult(Modality.TEXT, p.read_text(encoding="utf-8", errors="ignore"))

    if modality == Modality.IMAGE:
        return await _ocr(p, languages)

    if modality == Modality.AUDIO:
        return await _stt(p)

    if modality == Modality.DOC:
        return await _doc(p)

    # default
    return MultimodalResult(Modality.TEXT, p.read_text(encoding="utf-8", errors="ignore"))


def process_bytes(
    data: bytes, modality: str, *, filename: str = "input", languages: list[str] | None = None
) -> MultimodalResult:
    """Process raw bytes of a known modality (synchronous wrapper)."""
    tmp = Path(f"./_mm_{filename}")
    try:
        tmp.write_bytes(data)
        return asyncio.run(process_file(tmp, languages=languages or ["zh", "en"]))
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                logger.debug("multimodal: could not clean temp file", exc_info=True)


async def _ocr(path: Path, languages: list[str]) -> MultimodalResult:
    try:
        from gleanchwah.skills.builtin.image_processing import _ocr_image

        text = await _ocr_image(str(path), languages, logger)
        return MultimodalResult(Modality.IMAGE, text, {"path": str(path), "languages": languages})
    except Exception as e:  # pragma: no cover - optional deps
        logger.warning("multimodal OCR failed: %s", e)
        return MultimodalResult(Modality.IMAGE, f"[OCR 不可用: {e}]", {"error": str(e)})


async def _stt(path: Path) -> MultimodalResult:
    try:
        from gleanchwah.speech import STT

        stt = STT()
        text = await stt.transcribe(str(path))
        return MultimodalResult(Modality.AUDIO, text or "[STT 未识别到内容]", {"path": str(path)})
    except Exception as e:  # pragma: no cover - optional deps
        logger.warning("multimodal STT failed: %s", e)
        return MultimodalResult(Modality.AUDIO, f"[STT 不可用: {e}]", {"error": str(e)})


async def _doc(path: Path) -> MultimodalResult:
    ext = path.suffix.lower()
    if ext == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
            return MultimodalResult(Modality.DOC, text, {"pages": len(reader.pages)})
        except ImportError:
            return MultimodalResult(
                Modality.DOC, "[PDF 解析需要 pypdf]", {"error": "pypdf missing"}
            )
        except Exception as e:  # pragma: no cover
            return MultimodalResult(Modality.DOC, f"[PDF 解析失败: {e}]", {"error": str(e)})
    if ext == ".docx":
        try:
            import docx

            doc = docx.Document(str(path))
            text = "\n".join(p.text for p in doc.paragraphs)
            return MultimodalResult(Modality.DOC, text, {"paragraphs": len(doc.paragraphs)})
        except ImportError:
            return MultimodalResult(
                Modality.DOC, "[DOCX 解析需要 python-docx]", {"error": "docx missing"}
            )
        except Exception as e:  # pragma: no cover
            return MultimodalResult(Modality.DOC, f"[DOCX 解析失败: {e}]", {"error": str(e)})
    # plain text / markdown / html
    text = path.read_text(encoding="utf-8", errors="ignore")
    return MultimodalResult(Modality.DOC, text, {"path": str(path)})
