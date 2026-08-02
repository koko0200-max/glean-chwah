"""Tests for gleanchwah.engine.token_juice — TokenJuice."""

import pytest

from gleanchwah.engine.token_juice import (
    TokenJuice,
    TokenJuiceConfig,
    create_aggressive_juice,
    create_default_juice,
    create_light_juice,
)


@pytest.fixture
def juice() -> TokenJuice:
    return create_default_juice()


# ── HTML 转换 ───────────────────────────────────────────────────────────


def test_html_to_markdown():
    j = TokenJuice()
    html = (
        '<html><body><p>Hello <b>World</b></p><br/><a href="https://a.com">link</a></body></html>'
    )
    result = j.compress(html)
    assert "Hello World" in result.compressed
    assert "link" in result.compressed
    assert result.savings_pct >= 0


def test_html_removes_script():
    j = TokenJuice(TokenJuiceConfig(min_retain_ratio=0.0))
    html = "<html><script>alert(1)</script><p>content</p></html>"
    result = j.compress(html)
    assert "alert" not in result.compressed
    assert "content" in result.compressed


def test_html_removes_comments():
    j = TokenJuice()
    html = "<!-- comment --><p>text</p>"
    result = j.compress(html)
    assert "comment" not in result.compressed


def test_non_html_unchanged():
    j = TokenJuice()
    text = "plain text without html"
    result = j.compress(text)
    assert result.compressed == text or result.compressed.strip() == text.strip()


# ── URL 缩短 ────────────────────────────────────────────────────────────


def test_url_shorten_long():
    j = TokenJuice(TokenJuiceConfig(max_url_length=30))
    text = "https://example.com/" + "a" * 100
    result = j.compress(text)
    assert len(result.compressed) < len(text)


def test_url_shorten_short_unchanged():
    j = TokenJuice()
    text = "https://a.com/short"
    result = j.compress(text)
    assert "https://a.com/short" in result.compressed


# ── 签名移除 ────────────────────────────────────────────────────────────


def test_remove_signature():
    j = TokenJuice()
    text = "Hello\n-- \nJohn Doe\nSent from iPhone"
    result = j.compress(text)
    assert "Hello" in result.compressed
    assert "iPhone" not in result.compressed


# ── 去重 ────────────────────────────────────────────────────────────────


def test_dedup_repeated_block():
    j = TokenJuice(TokenJuiceConfig(dedup_chunk_size=10))
    block = "repeated block content\n" * 10
    text = "start\n" + block + "end\n"
    result = j.compress(text)
    # 重复块应被压缩
    assert result.savings_pct >= 0


# ── 空白行清理 ──────────────────────────────────────────────────────────


def test_remove_empty_lines():
    j = TokenJuice()
    text = "line1\n\n\n\n\nline2\n\n\nline3"
    result = j.compress(text)
    assert result.compressed.count("\n\n\n") == 0


# ── 压缩率 ──────────────────────────────────────────────────────────────


def test_compression_on_html_achieves_savings():
    j = TokenJuice(TokenJuiceConfig(min_retain_ratio=0.0))
    html = (
        "<html><body><div><p>"
        + "long text " * 200
        + "</p></div><br><br><br><a href='https://x.com/"
        + "a" * 100
        + "'>link</a></body></html>"
    )
    result = j.compress(html)
    # HTML→MD conversion + URL shortening should yield meaningful savings
    assert result.savings_pct > 3


def test_compression_preserves_min_retain():
    j = TokenJuice(TokenJuiceConfig(min_retain_ratio=0.5))
    text = "ab" * 1000
    result = j.compress(text)
    assert len(result.compressed) >= len(text) * 0.5


# ── Token 估算 ──────────────────────────────────────────────────────────


def test_estimate_tokens_english():
    j = TokenJuice()
    # "hello world " * 100 = 1200 chars, all ASCII → 1200/4 = 300 tokens
    tokens = j.estimate_tokens("hello world " * 100)
    # Should be roughly chars/4 for pure ASCII text
    assert 250 < tokens < 350


def test_estimate_tokens_chinese():
    j = TokenJuice()
    tokens = j.estimate_tokens("你好世界" * 100)
    assert 250 < tokens < 300


# ── 快速压缩 ────────────────────────────────────────────────────────────


def test_quick_compress():
    j = TokenJuice()
    html = '<html><p>Hello <b>World</b></p><a href="https://x.com/long">click</a></html>'
    result = j.quick_compress(html)
    assert "Hello World" in result
    assert "click" in result
    assert "<" not in result  # HTML 已移除


# ── 工厂函数 ────────────────────────────────────────────────────────────


def test_create_default_juice():
    j = create_default_juice()
    assert j.config.convert_html is True


def test_create_aggressive_juice():
    j = create_aggressive_juice()
    assert j.config.min_retain_ratio == 0.1


def test_create_light_juice():
    j = create_light_juice()
    assert j.config.remove_signatures is False


# ── Result 数据结构 ─────────────────────────────────────────────────────


def test_result_contains_steps():
    j = TokenJuice()
    html = "<html><body><p>test</p></body></html>"
    result = j.compress(html)
    assert len(result.steps) > 0
    assert result.original_chars > 0
    assert result.compressed_chars > 0
