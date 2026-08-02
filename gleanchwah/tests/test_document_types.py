"""测试 gleanchwah.document.types — 文档处理类型定义。"""

from __future__ import annotations

from gleanchwah.document.types import (
    DocType,
    DocumentResult,
    ExtractedImage,
    ExtractionField,
    ParseMethod,
    ParseResult,
    PostProcessResult,
    TableData,
)

# ── DocType ────────────────────────────────────────────────────────────────


def test_doc_type_values():
    """测试 DocType 包含所有文档类型。"""
    dtypes = {v for v in DocType.__dict__.values() if isinstance(v, str)}
    expected = {"quotation", "policy", "technical_doc", "report", "invoice", "contract", "general"}
    assert expected.issubset(dtypes)


# ── DocumentResult ─────────────────────────────────────────────────────────


def test_document_result_creation():
    """测试创建 DocumentResult。"""
    result = DocumentResult(
        text="测试文档内容",
        metadata={"pages": 5},
    )
    assert result.text == "测试文档内容"
    assert result.metadata["pages"] == 5


def test_document_result_defaults():
    """测试 DocumentResult 默认值。"""
    result = DocumentResult(text="content")
    assert result.metadata == {}
    assert result.pages == 0


# ── PostProcessResult ─────────────────────────────────────────────────────


def test_post_process_result_creation():
    """测试创建 PostProcessResult。"""
    pp = PostProcessResult(raw_text="原始文本")
    assert pp.raw_text == "原始文本"
    assert pp.doc_type == "unknown"
    assert pp.fields == []
    assert pp.summary == ""
    assert pp.tags == []


def test_post_process_result_with_fields():
    """测试 PostProcessResult 包含提取字段。"""
    field = ExtractionField(name="供应商", value="某某公司", confidence=0.9)
    pp = PostProcessResult(
        raw_text="text",
        doc_type=DocType.QUOTATION,
        fields=[field],
        summary="报价摘要",
        tags=["供应链", "财务"],
    )
    assert pp.doc_type == DocType.QUOTATION
    assert len(pp.fields) == 1
    assert pp.fields[0].value == "某某公司"
    assert pp.summary == "报价摘要"
    assert pp.tags == ["供应链", "财务"]


# ── ExtractionField ─────────────────────────────────────────────────────


def test_extraction_field_creation():
    """测试创建 ExtractionField。"""
    field = ExtractionField(name="报价日期", value="2024-01-15", confidence=0.85)
    assert field.name == "报价日期"
    assert field.value == "2024-01-15"
    assert field.confidence == 0.85


def test_extraction_field_defaults():
    """测试 ExtractionField 默认值。"""
    field = ExtractionField(name="金额")
    assert field.value == ""
    assert field.confidence == 0.0


# ── ParseResult ────────────────────────────────────────────────────────────


def test_parse_result_creation():
    """测试创建 ParseResult。"""
    result = ParseResult(
        text="解析后文本",
        pages=10,
        tables=[TableData(html="<table></table>")],
        images=[ExtractedImage(page=1), ExtractedImage(page=2), ExtractedImage(page=3)],
    )
    assert result.text == "解析后文本"
    assert result.pages == 10
    assert len(result.tables) == 1
    assert len(result.images) == 3


def test_parse_result_defaults():
    """测试 ParseResult 默认值。"""
    result = ParseResult(text="text")
    assert result.pages == 0
    assert len(result.tables) == 0
    assert len(result.images) == 0


# ── ParseMethod ────────────────────────────────────────────────────────────


def test_parse_method_values():
    """测试 ParseMethod 包含所有解析方法。"""
    methods = {v for v in ParseMethod.__dict__.values() if isinstance(v, str)}
    expected = {"mineru", "auto", "simple", "ocr"}
    assert expected.issubset(methods)
