"""Document pipeline type definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TableData:
    """Extracted table data."""

    html: str = ""
    caption: str = ""
    rows: int = 0
    cols: int = 0
    page: int = 0


@dataclass
class FormulaData:
    """Extracted formula."""

    latex: str = ""
    description: str = ""
    page: int = 0


@dataclass
class ExtractedImage:
    """Extracted image with description."""

    page: int = 0
    index: int = 0
    path: str = ""
    caption: str = ""


@dataclass
class DocumentResult:
    """Result of document parsing."""

    text: str = ""
    markdown: str = ""
    tables: list[TableData] = field(default_factory=list)
    formulas: list[FormulaData] = field(default_factory=list)
    images: list[ExtractedImage] = field(default_factory=list)
    pages: int = 0
    word_count: int = 0
    language: str = "zh"
    doc_type: str = "unknown"
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    duration_ms: float = 0.0


@dataclass
class ExtractionField:
    """A single extracted key-value field."""

    name: str = ""
    value: str = ""
    confidence: float = 0.0


@dataclass
class PostProcessResult:
    """Result of AI post-processing."""

    doc_type: str = "unknown"
    fields: list[ExtractionField] = field(default_factory=list)
    summary: str = ""
    tags: list[str] = field(default_factory=list)
    raw_text: str = ""


class DocType:
    """Document type constants."""

    QUOTATION = "quotation"
    POLICY = "policy"
    TECHNICAL = "technical_doc"
    REPORT = "report"
    INVOICE = "invoice"
    CONTRACT = "contract"
    GENERAL = "general"


class ParseMethod:
    """Document parse method constants."""

    AUTO = "auto"
    MINERU = "mineru"
    SIMPLE = "simple"
    OCR = "ocr"


@dataclass
class ParseResult:
    """Result of document parsing (alias for DocumentResult)."""

    text: str = ""
    markdown: str = ""
    pages: int = 0
    doc_type: str = "unknown"
    error: str | None = None
    duration_ms: float = 0.0
    tables: list[TableData] = field(default_factory=list)
    formulas: list[FormulaData] = field(default_factory=list)
    images: list[ExtractedImage] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
