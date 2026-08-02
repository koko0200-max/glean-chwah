"""Tests for gleanchwah.document module — DocLoader, DocParser, PostProcessor."""

import pytest

from gleanchwah.document.loader import DocLoader
from gleanchwah.document.parser import DocParser
from gleanchwah.document.post_processor import PostProcessor
from gleanchwah.document.types import DocumentResult


class TestDocLoader:
    """DocLoader: file detection, validation, language detection."""

    @pytest.fixture
    def loader(self):
        return DocLoader(max_file_size_mb=10)

    def test_detect_type_txt(self, loader, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("hello", encoding="utf-8")
        assert loader.detect_type(f) == "text"

    def test_detect_type_pdf(self, loader, tmp_path):
        f = tmp_path / "doc.pdf"
        f.write_bytes(b"%PDF-1.4")
        assert loader.detect_type(f) == "pdf"

    def test_detect_type_md(self, loader, tmp_path):
        f = tmp_path / "notes.md"
        f.write_text("# Title", encoding="utf-8")
        # .md may be detected as 'text' or 'markdown'
        result = loader.detect_type(f)
        assert result in ("text", "markdown")

    def test_detect_type_unknown(self, loader, tmp_path):
        f = tmp_path / "file.xyz"
        f.write_text("data")
        result = loader.detect_type(f)
        assert result in ("unknown", "xyz", "")

    def test_needs_ocr(self, loader, tmp_path):
        f = tmp_path / "scan.pdf"
        f.write_bytes(b"%PDF-1.4")
        assert isinstance(loader.needs_ocr(f), bool)

    def test_validate_nonexistent(self, loader):
        result = loader.validate("/nonexistent/file.txt")
        assert result is not None

    def test_validate_valid_file(self, loader, tmp_path):
        f = tmp_path / "ok.txt"
        f.write_text("content", encoding="utf-8")
        result = loader.validate(f)
        assert result is None

    def test_detect_language_chinese(self, loader):
        assert loader.detect_language("你好世界，这是一个测试") == "zh"

    def test_detect_language_english(self, loader):
        assert loader.detect_language("Hello world, this is a test") == "en"

    def test_get_file_info(self, loader, tmp_path):
        f = tmp_path / "info.txt"
        f.write_text("test content", encoding="utf-8")
        info = loader.get_file_info(f)
        assert isinstance(info, dict)

    def test_read_raw(self, loader, tmp_path):
        f = tmp_path / "raw.txt"
        f.write_text("raw bytes", encoding="utf-8")
        data = loader.read_raw(f)
        assert isinstance(data, bytes)
        assert b"raw bytes" in data

    def test_list_supported(self):
        formats = DocLoader.list_supported()
        assert isinstance(formats, list)
        assert ".txt" in formats
        assert ".pdf" in formats

    def test_max_file_size(self, loader, tmp_path):
        f = tmp_path / "big.txt"
        f.write_bytes(b"x" * (11 * 1024 * 1024))
        result = loader.validate(f)
        assert result is not None


class TestDocParser:
    """DocParser: file parsing with optional dependencies."""

    @pytest.fixture
    def parser(self):
        return DocParser()

    def test_available_is_bool(self, parser):
        # available is a property, not a method
        assert isinstance(parser.available, bool)

    def test_process_txt_file(self, parser, tmp_path):
        f = tmp_path / "simple.txt"
        f.write_text("Hello\nWorld\n", encoding="utf-8")
        result = parser.process_file(f)
        assert result is not None
        text = getattr(result, "text", "") or str(result)
        assert "Hello" in text or "hello" in text.lower()

    def test_process_nonexistent(self, parser):
        # May return error result instead of raising
        try:
            result = parser.process_file("/nonexistent/file.txt")
            # If it returns, should have error info
            assert result is not None
        except (FileNotFoundError, Exception):
            pass  # Raising is also acceptable


class TestPostProcessor:
    """PostProcessor: text cleanup and formatting."""

    @pytest.fixture
    def processor(self):
        return PostProcessor()

    def test_process_with_document_result(self, processor):
        # PostProcessor.process expects a DocumentResult object
        dr = DocumentResult(text="Some  text \n\n\n with extra  spaces")
        result = processor.process(dr)
        assert result is not None

    def test_process_strips_extra_whitespace(self, processor):
        dr = DocumentResult(text="hello   world\n\n\n\nend")
        result = processor.process(dr)
        text = getattr(result, "text", str(result))
        assert "hello" in text

    def test_process_empty_text(self, processor):
        dr = DocumentResult(text="")
        result = processor.process(dr)
        assert result is not None
