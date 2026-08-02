"""DocumentPipeline — B12 文档处理全链路。

借鉴 MinerU / Docling 的文档处理全链路：
加载 → 解析 → 后处理 → 结构化 → 索引 → 检索。

**惰性加载** — optional deps，不增加核心体积。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class DocumentResult:
    """文档处理结果。"""

    source: str
    text: str = ""
    pages: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    chunks: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class DocumentPipeline:
    """文档处理全链路。

    Usage::

        pipe = DocumentPipeline()
        result = pipe.process("document.pdf")
        print(result.text[:100])
    """

    def __init__(
        self,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        enable_ocr: bool = False,
    ) -> None:
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._enable_ocr = enable_ocr
        self._supported_formats = {".pdf", ".docx", ".doc", ".txt", ".md", ".html", ".csv"}

    @property
    def supported_formats(self) -> set[str]:
        return set(self._supported_formats)

    def process(self, file_path: str | Path) -> DocumentResult:
        """处理文档：加载 → 解析 → 分块。"""
        path = Path(file_path)
        result = DocumentResult(source=str(path))

        if not path.exists():
            result.errors.append(f"File not found: {path}")
            return result

        if path.suffix.lower() not in self._supported_formats:
            result.errors.append(f"Unsupported format: {path.suffix}")
            return result

        text = self._load(path, result)
        if not text:
            return result

        result.text = text
        result.chunks = self._chunk(text)
        result.metadata["format"] = path.suffix
        result.metadata["size_bytes"] = path.stat().st_size
        return result

    def _load(self, path: Path, result: DocumentResult) -> str:
        """加载文档内容。"""
        suffix = path.suffix.lower()
        try:
            if suffix in {".txt", ".md"}:
                return path.read_text(encoding="utf-8")
            if suffix == ".html":
                return self._load_html(path)
            if suffix == ".csv":
                return self._load_csv(path)
            if suffix in {".pdf", ".docx", ".doc"}:
                return self._load_binary(path, result)
        except Exception as e:
            result.errors.append(f"Load failed: {e}")
            logger.warning("Load failed for %s: %s", path, e)
        return ""

    def _load_html(self, path: Path) -> str:
        """简单 HTML 文本提取。"""
        content = path.read_text(encoding="utf-8")
        import re

        text = re.sub(r"<[^>]+>", "", content)
        return text.strip()

    def _load_csv(self, path: Path) -> str:
        """CSV 文本提取。"""
        return path.read_text(encoding="utf-8")

    def _load_binary(self, path: Path, result: DocumentResult) -> str:
        """二进制文档惰性加载（PDF/DOCX）。"""
        try:
            if path.suffix.lower() == ".pdf":
                return self._load_pdf(path, result)
            if path.suffix.lower() in {".docx", ".doc"}:
                return self._load_docx(path, result)
        except ImportError as e:
            result.errors.append(f"Optional dependency missing: {e}")
            logger.info("Install optional deps: pip install %s", self._get_optional_deps(path))
        return ""

    def _load_pdf(self, path: Path, result: DocumentResult) -> str:
        """PDF 加载（惰性依赖 PyPDF2/pdfplumber）。"""
        try:
            import pdfplumber  # type: ignore[import-not-found]

            text_parts: list[str] = []
            with pdfplumber.open(path) as pdf:
                result.pages = len(pdf.pages)
                for page in pdf.pages:
                    text_parts.append(page.extract_text() or "")
            return "\n".join(text_parts)
        except ImportError:
            try:
                from PyPDF2 import PdfReader  # type: ignore[import-not-found]

                reader = PdfReader(str(path))
                result.pages = len(reader.pages)
                return "\n".join(page.extract_text() or "" for page in reader.pages)
            except ImportError:
                raise ImportError("pdfplumber or PyPDF2") from None

    def _load_docx(self, path: Path, result: DocumentResult) -> str:
        """DOCX 加载（惰性依赖 python-docx）。"""
        from docx import Document  # type: ignore[import-not-found]

        doc = Document(str(path))
        result.pages = 1
        return "\n".join(para.text for para in doc.paragraphs)

    def _chunk(self, text: str) -> list[dict[str, Any]]:
        """将文本分块。"""
        if not text:
            return []
        chunks: list[dict[str, Any]] = []
        start = 0
        chunk_id = 0
        while start < len(text):
            end = min(start + self._chunk_size, len(text))
            chunk_text = text[start:end]
            chunks.append(
                {
                    "id": chunk_id,
                    "text": chunk_text,
                    "start": start,
                    "end": end,
                },
            )
            chunk_id += 1
            if end >= len(text):
                break
            start = end - self._chunk_overlap
        return chunks

    @staticmethod
    def _get_optional_deps(path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return "pdfplumber"
        if suffix in {".docx", ".doc"}:
            return "python-docx"
        return ""

    def batch_process(self, file_paths: list[str | Path]) -> list[DocumentResult]:
        """批量处理文档。"""
        return [self.process(fp) for fp in file_paths]


__all__ = ["DocumentResult", "DocumentPipeline"]
