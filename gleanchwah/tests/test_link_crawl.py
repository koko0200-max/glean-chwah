"""Offline tests for LinkCrawlSource (L0 frontier / site discovery)."""

from gleanchwah.learning.forage.oss_adapter import (
    LinkCrawlSource,
    build_source,
)

A = "https://docs.example.com/a"
B = "https://docs.example.com/b"
C = "https://docs.example.com/c"
X = "https://other.com/x"

PAGES = {
    A: (
        "<html><head><title>Page A</title></head><body><p>alpha</p>"
        '<a href="/b">B</a><a href="/c">C</a>'
        '<a href="https://other.com/x">X</a></body></html>'
    ),
    B: (
        '<html><head><title>Page B</title></head><body><p>beta</p><a href="/a">A</a></body></html>'
    ),
    C: "<html><head><title>Page C</title></head><body><p>gamma</p></body></html>",
    X: "<html><head><title>Page X</title></head><body><p>cross</p></body></html>",
}


def _fake_fetch():
    def _f(url):
        if url not in PAGES:
            raise RuntimeError(f"no page {url}")
        return PAGES[url]

    return _f


def test_forages_seed_and_same_domain_links():
    src = LinkCrawlSource(fetch=_fake_fetch(), max_depth=1, max_pages=12)
    items = src.forage(A, limit=10)
    urls = {it.url for it in items}
    assert {A, B, C} <= urls  # seed + same-domain /b, /c
    assert X not in urls  # cross-domain filtered by same_domain
    titles = {it.title for it in items}
    assert "Page A" in titles and "Page B" in titles and "Page C" in titles
    depths = {it.url: it.extra.get("depth") for it in items}
    assert depths[A] == 0 and depths[B] == 1 and depths[C] == 1


def test_max_depth_zero_only_seed():
    src = LinkCrawlSource(fetch=_fake_fetch(), max_depth=0)
    items = src.forage(A, limit=10)
    assert [it.url for it in items] == [A]


def test_path_filter():
    src = LinkCrawlSource(fetch=_fake_fetch(), max_depth=1, path_filter=r"/b")
    items = src.forage(A, limit=10)
    urls = {it.url for it in items}
    assert B in urls and C not in urls  # only /b matches the filter


def test_fetch_failure_skipped():
    def flaky(url):
        if url == B:
            raise RuntimeError("boom")
        return PAGES.get(url, "")

    src = LinkCrawlSource(fetch=flaky, max_depth=1, max_pages=12)
    items = src.forage(A, limit=10)
    urls = {it.url for it in items}
    assert A in urls and C in urls and B not in urls


def test_dedup_no_double_fetch():
    seen: list[str] = []

    def tracking(url):
        seen.append(url)
        return PAGES.get(url, "")

    src = LinkCrawlSource(fetch=tracking, max_depth=2, max_pages=12)
    src.forage(A, limit=10)
    # B links back to A; A is already visited, so A is never fetched twice.
    assert seen.count(A) == 1


def test_factory_alias():
    assert isinstance(build_source("links"), LinkCrawlSource)
    assert isinstance(build_source("link-crawl"), LinkCrawlSource)
    assert isinstance(build_source("crawl"), LinkCrawlSource)
