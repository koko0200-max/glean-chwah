"""DocParser — document parsing adapter (AGPL-isolated).

MinerU (magic_pdf) is AGPL-3.0 and its model weights must never be imported
into the GleanChwah process. This module therefore does NOT import magic_pdf.
Real MinerU parsing is delegated to the isolated client in
``gleanchwah.integrations.mineru_client`` (subprocess CLI or REST sidecar),
keeping all AGPL code out-of-process. Plain-text and fallback extraction run
in-process with no external dependencies.
"""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path
from typing import Any

from gleanchwah.config import _env_get
from gleanchwah.document.loader import DocLoader
from gleanchwah.document.types import DocumentResult

logger = logging.getLogger(__name__)

# Extensions that carry their own readable text and never need MinerU.
_TEXT_LIKE = {".txt", ".md", ".csv", ".json", ".html", ".xml"}


def _mineru_configured() -> bool:
    """Whether an isolated MinerU backend is configured (CLI binary or REST)."""
    import shutil

    mode = _env_get("GLEANCHWAH_MINERU_MODE", "cli").lower()
    if mode == "rest":
        # REST sidecar is assumed up when an explicit endpoint is configured.
        return bool(_env_get("GLEANCHWAH_MINERU_ENDPOINT", ""))
    # CLI mode requires the mineru binary on PATH.
    return shutil.which(_env_get("GLEANCHWAH_MINERU_BIN", "mineru")) is not None


class DocParser:
    """Document parser powered by MinerU.

    Args:
        use_ocr: Force OCR mode even for text-based PDFs.
        lang: Default language hint.
        max_pages: Max pages to process (0 = unlimited).
    """

    def __init__(
        self,
        use_ocr: bool = False,
        lang: str = "zh",
        max_pages: int = 0,
    ) -> None:
        self.use_ocr = use_ocr
        self.lang = lang
        self.max_pages = max_pages
        self.loader = DocLoader()

    @property
    def available(self) -> bool:
        """Whether an isolated MinerU backend is configured (no in-process AGPL code)."""
        return _mineru_configured()

    def process_file(self, file_path: str | Path) -> DocumentResult:
        """Parse a file using MinerU (or simulation).

        Args:
            file_path: Path to the document file.

        Returns:
            A DocumentResult with parsed content.
        """
        start = time.monotonic()
        error = self.loader.validate(file_path)
        if error:
            return DocumentResult(error=error, duration_ms=0)

        file_info = self.loader.get_file_info(file_path)
        doc_type = file_info["doc_type"]

        ext = Path(file_path).suffix.lower()
        # Text-like files are extracted in-process (no AGPL concern). For every
        # other type, use the isolated MinerU backend when configured; otherwise
        # fall back to lightweight in-process extraction.
        if ext in _TEXT_LIKE or not self.available:
            result = self._parse_simulated(file_path, file_info)
        else:
            result = self._parse_via_client(file_path, file_info)

        result.duration_ms = (time.monotonic() - start) * 1000
        result.doc_type = doc_type
        return result

    def _parse_via_client(self, file_path: str | Path, info: dict[str, Any]) -> DocumentResult:
        """Parse using the isolated MinerU client (subprocess CLI or REST sidecar)."""
        result = DocumentResult()
        try:
            from gleanchwah.integrations.mineru_client import get_mineru_client

            client = get_mineru_client()
            parsed = asyncio.run(client.parse(str(file_path), lang=self.lang))
            result.markdown = parsed.markdown
            result.text = self._strip_markdown(parsed.markdown)
            result.pages = int((parsed.metadata or {}).get("pages", 0) or 0)
            result.word_count = len(result.text)
            meta = dict(parsed.metadata or {})
            meta.setdefault("engine", "mineru")
            meta.setdefault("file_name", info["name"])
            if "mode" not in meta:
                meta["mode"] = "isolated"
            lang = meta.get("lang") or ""
            result.language = lang or self.loader.detect_language(result.text)
            result.metadata = meta
            # Structured tables/formulas live inside the MinerU markdown output;
            # the isolated client surfaces them via ParsedDocument.json when the
            # backend provides it. We keep this adapter markdown-focused to avoid
            # coupling to MinerU's internal layout schema.
        except Exception as e:  # noqa: BLE001
            logger.error("MinerU (isolated) parsing failed: %s", e)
            result.error = f"MinerU error: {e}"
        return result

    def _parse_simulated(
        self,
        file_path: str | Path,
        info: dict[str, Any],
    ) -> DocumentResult:
        """Simulated parsing for environments without MinerU."""
        result = DocumentResult()
        try:
            raw = self.loader.read_raw(file_path)
            ext = Path(file_path).suffix.lower()

            if ext in (".txt", ".md", ".csv", ".json", ".html", ".xml"):
                text = raw.decode("utf-8", errors="replace")
                result.text = text
                result.markdown = f"```\n{text[:100000]}\n```" if len(text) > 100000 else text
            elif ext in (".png", ".jpg", ".jpeg", ".tiff", ".bmp"):
                result.text = f"[Image file: {info['name']}]"
                result.markdown = f"![{info['name']}]({info['path']})"
            else:
                # PDF / Office — attempt text extraction with PyMuPDF / python-docx
                text = self._extract_text_fallback(file_path, ext)
                result.text = text
                result.markdown = text

            result.pages = 1
            result.word_count = len(result.text)
            result.language = self.loader.detect_language(result.text)
            result.metadata = {
                "engine": "simulated",
                "file_name": info["name"],
            }

        except Exception as e:
            logger.error("Simulated parsing failed: %s", e)
            result.error = f"Parsing error: {e}"

        return result

    def _extract_text_fallback(
        self,
        file_path: str | Path,
        ext: str,
    ) -> str:
        """Fallback text extraction for PDF/Office files."""
        text = ""
        try:
            if ext == ".pdf":
                import pymupdf  # PyMuPDF

                doc = pymupdf.open(str(file_path))
                for page in doc:
                    text += f"\n--- Page {page.number + 1} ---\n"
                    text += page.get_text()
                doc.close()
            elif ext in (".docx", ".doc"):
                import docx

                doc = docx.Document(str(file_path))
                text = "\n".join(p.text for p in doc.paragraphs)
            elif ext in (".pptx", ".ppt"):
                from pptx import Presentation

                prs = Presentation(str(file_path))
                for slide in prs.slides:
                    for shape in slide.shapes:
                        if hasattr(shape, "text"):
                            text += shape.text + "\n"
            elif ext in (".xlsx", ".xls"):
                import openpyxl

                wb = openpyxl.load_workbook(str(file_path), read_only=True)
                for sheet in wb.sheetnames:
                    ws = wb[sheet]
                    text += f"\n--- {sheet} ---\n"
                    for row in ws.iter_rows(values_only=True):
                        text += "\t".join(str(c or "") for c in row) + "\n"
        except ImportError:
            text = (
                f"[{ext.upper()} file — install PyMuPDF, python-docx, "
                f"python-pptx, openpyxl for full extraction]"
            )
        except Exception as e:
            logger.warning("Fallback extraction failed for %s: %s", ext, e)
            text = f"[Could not extract text from {ext} file]"
        return text

    @staticmethod
    def _strip_markdown(md: str) -> str:
        """Strip markdown formatting to get plain text."""
        import re

        text = re.sub(r"!\[.*?\]\(.*?\)", "", md)  # images
        text = re.sub(r"\[([^\]]+)\]\(.*?\)", r"\1", text)  # links
        text = re.sub(r"#{1,6}\s+", "", text)  # headings
        text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)  # bold
        text = re.sub(r"\*([^*]+)\*", r"\1", text)  # italic
        text = re.sub(r"`{1,3}[^`]*`{1,3}", "", text)  # inline code
        text = re.sub(r"```[\s\S]*?```", "", text)  # code blocks
        text = re.sub(r"[-*+]\s+", "", text)  # list markers
        text = re.sub(r"\n{3,}", "\n\n", text)  # normalize blank lines
        return text.strip()
