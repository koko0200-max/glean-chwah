"""DocumentPipeline 测试 — B12 文档处理全链路。"""

from __future__ import annotations

from pathlib import Path

from gleanchwah.document.pipeline import DocumentPipeline, DocumentResult


class TestDocumentPipeline:
    def test_supported_formats(self):
        pipe = DocumentPipeline()
        assert ".pdf" in pipe.supported_formats
        assert ".txt" in pipe.supported_formats
        assert ".md" in pipe.supported_formats

    def test_process_txt(self, tmp_path: Path):
        f = tmp_path / "test.txt"
        f.write_text("Hello world", encoding="utf-8")
        pipe = DocumentPipeline()
        result = pipe.process(f)
        assert result.text == "Hello world"
        assert len(result.errors) == 0

    def test_process_md(self, tmp_path: Path):
        f = tmp_path / "test.md"
        f.write_text("# Title\n\nContent", encoding="utf-8")
        pipe = DocumentPipeline()
        result = pipe.process(f)
        assert "Title" in result.text

    def test_process_html(self, tmp_path: Path):
        f = tmp_path / "test.html"
        f.write_text("<html><body><p>Hello</p></body></html>", encoding="utf-8")
        pipe = DocumentPipeline()
        result = pipe.process(f)
        assert "Hello" in result.text

    def test_process_csv(self, tmp_path: Path):
        f = tmp_path / "test.csv"
        f.write_text("a,b,c\n1,2,3", encoding="utf-8")
        pipe = DocumentPipeline()
        result = pipe.process(f)
        assert "a,b,c" in result.text

    def test_process_nonexistent(self):
        pipe = DocumentPipeline()
        result = pipe.process("nonexistent.txt")
        assert len(result.errors) > 0
        assert "not found" in result.errors[0]

    def test_process_unsupported(self, tmp_path: Path):
        f = tmp_path / "test.xyz"
        f.write_text("data")
        pipe = DocumentPipeline()
        result = pipe.process(f)
        assert len(result.errors) > 0
        assert "Unsupported" in result.errors[0]

    def test_chunking(self, tmp_path: Path):
        f = tmp_path / "test.txt"
        f.write_text("x" * 1000, encoding="utf-8")
        pipe = DocumentPipeline(chunk_size=100, chunk_overlap=10)
        result = pipe.process(f)
        assert len(result.chunks) > 1
        assert all("text" in c for c in result.chunks)

    def test_chunking_small_text(self, tmp_path: Path):
        f = tmp_path / "test.txt"
        f.write_text("short", encoding="utf-8")
        pipe = DocumentPipeline(chunk_size=512)
        result = pipe.process(f)
        assert len(result.chunks) == 1

    def test_batch_process(self, tmp_path: Path):
        f1 = tmp_path / "a.txt"
        f2 = tmp_path / "b.txt"
        f1.write_text("content a")
        f2.write_text("content b")
        pipe = DocumentPipeline()
        results = pipe.batch_process([f1, f2])
        assert len(results) == 2

    def test_metadata(self, tmp_path: Path):
        f = tmp_path / "test.txt"
        f.write_text("Hello")
        pipe = DocumentPipeline()
        result = pipe.process(f)
        assert result.metadata["format"] == ".txt"
        assert result.metadata["size_bytes"] > 0

    def test_document_result_defaults(self):
        result = DocumentResult(source="test")
        assert result.text == ""
        assert result.pages == 0
        assert result.chunks == []
        assert result.errors == []
