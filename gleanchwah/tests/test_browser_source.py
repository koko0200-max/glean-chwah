"""Tests for the browser-backed forage source (P1 — L0 discovery layer)."""

from __future__ import annotations

from gleanchwah.learning.forage.oss_adapter import (
    BrowserSource,
    _default_browser_render,
    build_source,
)


def _html(title: str, body: str) -> str:
    return (
        f"<html><head><title>{title}</title>"
        f'<meta property="og:title" content="{title}"></head>'
        f"<body><script>skip()</script><p>{body}</p></body></html>"
    )


def test_browser_source_renders_and_cleans() -> None:
    def fake_render(url: str) -> str:
        return _html("Rendered Page", "real content after JS")

    src = BrowserSource(render=fake_render)
    items = src.forage("https://example.com/spa", limit=1)
    assert len(items) == 1
    it = items[0]
    assert it.source == "browser"
    assert it.kind == "article"
    assert it.title == "Rendered Page"
    assert "real content after JS" in it.content
    # script text must be stripped.
    assert "skip()" not in it.content


def test_browser_source_wechat_host_detection() -> None:
    def fake_render(url: str) -> str:
        return _html("微信文", "正文")

    src = BrowserSource(render=fake_render)
    items = src.forage("https://mp.weixin.qq.com/s/abc", limit=1)
    assert items[0].source == "wechat"
    assert items[0].language == "zh"


def test_browser_source_skips_on_render_failure() -> None:
    def fake_render(url: str) -> str:
        raise RuntimeError("browser crashed")

    src = BrowserSource(render=fake_render)
    assert src.forage("https://example.com/x", limit=1) == []
    # empty render result is also skipped.
    assert BrowserSource(render=lambda u: "").forage("https://e/x") == []


def test_browser_source_normalizes_url_list() -> None:
    seen = {}

    def fake_render(url: str) -> str:
        seen[url] = _html("T", "body")
        return seen[url]

    src = BrowserSource(render=fake_render)
    items = src.forage("https://a.com/1, https://a.com/2", limit=5)
    assert {i.url for i in items} == {"https://a.com/1", "https://a.com/2"}
    assert len(items) == 2


def test_build_source_browser() -> None:
    src = build_source("browser", render=lambda u: "<html></html>")
    assert isinstance(src, BrowserSource)
    # alias works too.
    assert isinstance(build_source("forage-browser", render=lambda u: ""), BrowserSource)


def test_default_render_requires_backend() -> None:
    # If Playwright is not importable, the default backend must raise a
    # clear RuntimeError (not a bare ImportError).
    try:
        import playwright  # noqa: F401
    except ImportError:
        import pytest

        with pytest.raises(RuntimeError):
            _default_browser_render("https://example.com")
    # If Playwright IS installed we don't launch a real browser here.
