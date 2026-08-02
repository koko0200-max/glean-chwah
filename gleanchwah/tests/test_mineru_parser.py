"""Tests for gleanchwah.document.mineru_parser — MinerU 可选集成。

测试策略：
- 可用路径：用 unittest.mock 向 sys.modules 注入假的 mineru，使 MinerUParser
  探测为可用；再用 monkeypatch 替换 _run_mineru（唯一与 mineru 交互的入口），
  写入伪造 Markdown，验证解析结果与元数据。
- 降级路径：确保 mineru 不在 sys.modules，验证不可用异常，以及 parse_document
  自动回退到既有 DocParser。
- 不依赖真实 mineru、网络、LLM 或 chromadb。
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from gleanchwah.document.mineru_parser import (
    MinerUParser,
    MinerUUnavailableError,
    parse_document,
)
from gleanchwah.document.types import DocumentResult

# 伪造的 Markdown 产物，包含标题、表格与公式，便于断言提取逻辑
FAKE_MARKDOWN = (
    "# 文档标题\n\n"
    "这是一段示例文本。\n\n"
    "| 列A | 列B |\n| --- | --- |\n| 1 | 2 |\n| 3 | 4 |\n\n"
    "块级公式：\n\n$$E = mc^2$$\n\n"
    "行内公式 $a^2 + b^2 = c^2$ 结束。\n"
)


def _write_fake_markdown(pdf_bytes, out_dir, name):
    """模拟 MinerU 在 out_dir 下生成 <stem>.md。"""
    stem = Path(name).stem
    (Path(out_dir) / f"{stem}.md").write_text(FAKE_MARKDOWN, encoding="utf-8")


def _write_fake_markdown_with_pages(pdf_bytes, out_dir, name):
    """模拟 MinerU 同时生成 images 目录（用于页数探测）。"""
    stem = Path(name).stem
    img_dir = Path(out_dir) / stem / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    (img_dir / "page_1.png").write_bytes(b"")
    (img_dir / "page_2.png").write_bytes(b"")
    (img_dir / "page_3.png").write_bytes(b"")
    (Path(out_dir) / f"{stem}.md").write_text(FAKE_MARKDOWN, encoding="utf-8")


@pytest.fixture
def fake_mineru(monkeypatch):
    """向 sys.modules 注入假的 mineru，使探测可用。"""
    fake = MagicMock()
    monkeypatch.setitem(sys.modules, "mineru", fake)
    yield fake
    monkeypatch.delitem(sys.modules, "mineru", raising=False)


@pytest.fixture
def real_pdf(tmp_path):
    f = tmp_path / "demo.pdf"
    f.write_bytes(b"%PDF-1.4 fake content")
    return f


@pytest.fixture
def real_txt(tmp_path):
    f = tmp_path / "demo.txt"
    f.write_text("Hello\nWorld\n", encoding="utf-8")
    return f


class TestMinerUParserAvailable:
    """MinerU 可用时的解析行为（mock 注入）。"""

    def test_is_available_true(self, fake_mineru):
        p = MinerUParser()
        assert p.is_available() is True
        assert p.available is True

    def test_parse_returns_markdown_and_metadata(self, fake_mineru, real_pdf, monkeypatch):
        p = MinerUParser(backend="auto")
        monkeypatch.setattr(MinerUParser, "_run_mineru", staticmethod(_write_fake_markdown))
        result = p.parse(real_pdf)
        assert isinstance(result, DocumentResult)
        assert result.error is None
        assert "文档标题" in result.markdown
        assert result.metadata.get("engine") == "mineru"
        assert result.metadata.get("backend") == "auto"

    def test_parse_extracts_tables_and_formulas(self, fake_mineru, real_pdf, monkeypatch):
        p = MinerUParser()
        monkeypatch.setattr(MinerUParser, "_run_mineru", staticmethod(_write_fake_markdown))
        result = p.parse(real_pdf)
        # 一个 Markdown 表格块
        assert len(result.tables) == 1
        assert result.tables[0].cols == 2
        # 一个块级 $$ 公式 + 一个行内 $ 公式
        assert len(result.formulas) == 2

    def test_parse_counts_pages_from_images(self, fake_mineru, real_pdf, monkeypatch):
        p = MinerUParser()
        monkeypatch.setattr(
            MinerUParser, "_run_mineru", staticmethod(_write_fake_markdown_with_pages)
        )
        result = p.parse(real_pdf)
        assert result.pages == 3
        assert result.metadata.get("page_count") == 3

    def test_backend_maps_to_parse_method(self, fake_mineru):
        assert MinerUParser("vlm")._parse_method() == "vlm"
        assert MinerUParser("unknown_backend")._parse_method() == "auto"


class TestMinerUParserUnavailable:
    """MinerU 不可用时的降级与异常行为。"""

    def test_is_available_false(self, monkeypatch):
        monkeypatch.setattr(MinerUParser, "_probe", lambda self: False)
        p = MinerUParser()
        assert p.is_available() is False
        assert p.available is False

    def test_parse_raises_when_unavailable(self, monkeypatch, real_pdf):
        monkeypatch.setattr(MinerUParser, "_probe", lambda self: False)
        p = MinerUParser()
        with pytest.raises(MinerUUnavailableError):
            p.parse(real_pdf)


class TestParseDocumentFallback:
    """parse_document 的优先/降级路由。"""

    def test_fallback_to_builtin_parser(self, monkeypatch, real_txt):
        # 确保 mineru 不可用，触发降级
        monkeypatch.setattr(MinerUParser, "_probe", lambda self: False)
        result = parse_document(real_txt, prefer_mineru=True)
        assert isinstance(result, DocumentResult)
        assert "Hello" in result.text

    def test_prefer_mineru_true_uses_mineru(self, fake_mineru, real_pdf, monkeypatch):
        monkeypatch.setattr(MinerUParser, "_run_mineru", staticmethod(_write_fake_markdown))
        result = parse_document(real_pdf, prefer_mineru=True)
        assert isinstance(result, DocumentResult)
        assert result.metadata.get("engine") == "mineru"
        assert "文档标题" in result.markdown

    def test_prefer_mineru_false_uses_builtin(self, fake_mineru, real_txt, monkeypatch):
        # 即便 mineru 可用，prefer_mineru=False 也应走内置 parser
        result = parse_document(real_txt, prefer_mineru=False)
        assert isinstance(result, DocumentResult)
        assert "Hello" in result.text
