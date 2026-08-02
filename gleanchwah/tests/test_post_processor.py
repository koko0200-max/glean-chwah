"""测试 gleanchwah.document.post_processor — AI 文档后处理。"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from gleanchwah.document.post_processor import (
    DOCTYPE_PATTERNS,
    FIELD_PROMPTS,
    PostProcessor,
)
from gleanchwah.document.types import DocType, DocumentResult, PostProcessResult


@pytest.fixture
def sample_result():
    """创建示例文档解析结果。"""
    return DocumentResult(
        text="报价单\n供应商名称：某某科技有限公司\n报价日期：2024-01-15\n总金额：¥50,000",
    )


@pytest.fixture
def processor():
    """创建无 LLM 的 PostProcessor。"""
    return PostProcessor(llm_client=None)


# ── 初始化 ────────────────────────────────────────────────────────────────


def test_create_processor():
    """测试创建 PostProcessor。"""
    pp = PostProcessor()
    assert pp.llm is None
    assert pp.model == "deepseek-chat"


def test_create_processor_with_llm():
    """测试创建带 LLM 客户端的 PostProcessor。"""
    mock_llm = MagicMock()
    pp = PostProcessor(llm_client=mock_llm, model="gpt-4")
    assert pp.llm is mock_llm
    assert pp.model == "gpt-4"


# ── 文档分类 ──────────────────────────────────────────────────────────────


def test_classify_quotation(processor):
    """测试分类报价单文档。"""
    result = DocumentResult(text="报价单 供应商 单价 金额 合计")
    pp_result = processor.process(result)
    assert pp_result.doc_type == DocType.QUOTATION


def test_classify_policy(processor):
    """测试分类政策文档。"""
    result = DocumentResult(text="管理办法 实施细则 通知 规定 政策")
    pp_result = processor.process(result)
    assert pp_result.doc_type == DocType.POLICY


def test_classify_technical(processor):
    """测试分类技术文档。"""
    result = DocumentResult(text="技术参数 产品规格 工艺 标准")
    pp_result = processor.process(result)
    assert pp_result.doc_type == DocType.TECHNICAL


def test_classify_general_when_no_match(processor):
    """测试无匹配时分类为 general。"""
    result = DocumentResult(text="这是一段普通文本")
    pp_result = processor.process(result)
    assert pp_result.doc_type == DocType.GENERAL


def test_classify_with_override_type(processor):
    """测试手动指定文档类型。"""
    result = DocumentResult(text="随便什么内容")
    pp_result = processor.process(result, doc_type=DocType.CONTRACT)
    assert pp_result.doc_type == DocType.CONTRACT


def test_classify_highest_score_wins(processor):
    """测试多类型匹配时选分数最高的。"""
    text = "报价单 技术 参数 单价 金额"  # 既有报价又有技术
    result = DocumentResult(text=text)
    pp_result = processor.process(result)
    assert pp_result.doc_type in [DocType.QUOTATION, DocType.TECHNICAL]


# ── 字段提取（关键词模式）──────────────────────────────────────────────────


def test_extract_fields_keyword_mode(processor):
    """测试关键词模式字段提取（quotation 类型）。"""
    result = DocumentResult(text="供应商名称：某某公司\n报价日期：2024-01-15\n总金额：50000")
    pp_result = processor.process(result, doc_type=DocType.QUOTATION)
    assert len(pp_result.fields) > 0
    # 验证至少有一个字段被提取
    values = [f.value for f in pp_result.fields if f.value]
    assert len(values) > 0


def test_extract_fields_no_match(processor):
    """测试无匹配字段时为空白。"""
    result = DocumentResult(text="完全不相关的文本内容")
    pp_result = processor.process(result, doc_type=DocType.REPORT)
    # 所有字段应为空
    for field in pp_result.fields:
        assert field.confidence == 0.0


# ── 摘要 ──────────────────────────────────────────────────────────────────


def test_summarize_simple_short_text(processor):
    """测试短文本摘要（直接返回原文）。"""
    short_text = "这是一段很短的文字。"
    result = DocumentResult(text=short_text)
    pp_result = processor.process(result)
    assert len(pp_result.summary) <= len(short_text) + 10


def test_summarize_simple_long_text(processor):
    """测试长文本摘要（提取首段）。"""
    long_text = (
        "第一段有意义的内容足够长，这里需要超过二十个字符才能被识别为有效段落。\n\n"
        + "第二段内容。" * 30
        + "\n\n第三段内容相对较短。"
    )
    result = DocumentResult(text=long_text)
    pp_result = processor.process(result)
    assert len(pp_result.summary) > 0
    assert len(pp_result.summary) < len(long_text)


# ── 标签提取 ──────────────────────────────────────────────────────────────


def test_extract_tags_with_doctype(processor):
    """测试标签提取包含文档类型。"""
    result = DocumentResult(text="供应链管理 物流 库存")
    pp_result = processor.process(result)
    assert pp_result.doc_type in pp_result.tags or len(pp_result.tags) > 0


def test_extract_tags_not_exceeding_limit(processor):
    """测试标签数量不超过上限。"""
    result = DocumentResult(text="供应链 财务 制造 HR IT 系统 数据 技术")
    pp_result = processor.process(result)
    assert len(pp_result.tags) <= 8


# ── DOCTYPE_PATTERNS ───────────────────────────────────────────────────────


def test_doctype_patterns_complete():
    """测试 DOCTYPE_PATTERNS 包含所有文档类型。"""
    required = {
        DocType.QUOTATION,
        DocType.POLICY,
        DocType.TECHNICAL,
        DocType.REPORT,
        DocType.INVOICE,
        DocType.CONTRACT,
    }
    assert required.issubset(set(DOCTYPE_PATTERNS.keys()))


# ── FIELD_PROMPTS ──────────────────────────────────────────────────────────


def test_field_prompts_match_doctypes():
    """测试 FIELD_PROMPTS 与 DOCTYPE_PATTERNS 密钥一致。"""
    for doc_type in DOCTYPE_PATTERNS:
        assert doc_type in FIELD_PROMPTS, f"{doc_type} 缺少字段定义"


# ── LLM 失败回退 ──────────────────────────────────────────────────────────


def test_llm_failure_falls_back_to_keyword():
    """测试 LLM 失败时回退到关键词提取。"""
    mock_llm = MagicMock()
    mock_llm.chat.completions.create.side_effect = RuntimeError("LLM unavailable")

    pp = PostProcessor(llm_client=mock_llm)
    result = DocumentResult(text="供应商名称：某某公司")
    pp_result = pp.process(result, doc_type=DocType.QUOTATION)
    # 应该成功完成（使用关键词回退），而不是抛出异常
    assert isinstance(pp_result, PostProcessResult)
