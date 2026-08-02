"""Knowledge-source foraging adapters for the outer self-evolution loop (L0).

Read-only foraging: retrieves reusable patterns/ideas from heterogeneous
knowledge sources — open-source repositories (Gitee) and public web
articles (WeChat, Zhihu, blogs, docs). No writes are ever issued to the
target systems, and no existing GleanChwah module is modified.

The unified abstraction is ``ForageSource`` whose ``forage(spec, limit)``
returns a normalized ``ForagedItem`` list so the runner stays
source-agnostic. ``spec`` is interpreted per source: a query string for
code search, a list of URLs for web articles.

Token policy (security-critical)
--------------------------------
* Tokens are NEVER hardcoded in source.
* Gitee token resolution order:
  1. Environment variable ``GLEANCHWAH_GITEE_TOKEN``.
  2. Fallback: parse the PAT already stored in the local git
     ``remote.origin.url`` (the same token used for pushing).
* The token value is never logged. Web articles need no token.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin

import httpx

logger = logging.getLogger(__name__)

# Hints that suggest a reusable, transferable engineering pattern (code).
CODE_PATTERN_HINTS = [
    "retry",
    "circuit breaker",
    "backoff",
    "cache",
    "pool",
    "queue",
    "timeout",
    "rate limit",
    "idempoten",
    "lock",
    "semaphore",
    "batch",
    "dedup",
    "reconnect",
    "heartbeat",
    "health",
    "graceful",
    "fallback",
]

# Hints that suggest a reusable concept / methodology (articles, e.g. WeChat).
ARTICLE_PATTERN_HINTS = [
    "self-evolution",
    "self evolution",
    "self-improve",
    "meta-learning",
    "reflection",
    "reflect",
    "distill",
    "distillation",
    "lineage",
    "skill",
    "memory",
    "retrieval",
    "rag",
    "agent loop",
    "feedback loop",
    "自我进化",
    "自进化",
    "反思",
    "蒸馏",
    "技能",
    "记忆",
    "检索",
    "血缘",
    "元学习",
    "闭环",
    "复用",
    "lineage",
]

CANDIDATE_PATTERN_HINTS = CODE_PATTERN_HINTS + ARTICLE_PATTERN_HINTS


@dataclass
class ForagedItem:
    """Normalized artifact from any knowledge source (source-agnostic)."""

    source: str  # gitee | wechat | web
    title: str
    url: str
    content: str = ""
    kind: str = "code"  # code | article
    language: str = ""
    score: float = 0.0
    extra: dict = field(default_factory=dict)


class ForageSource:
    """Base interface for knowledge-source foraging providers."""

    name = "base"

    def forage(self, spec: str | list[str], limit: int = 10) -> list[ForagedItem]:
        """Retrieve candidate items.

        Args:
            spec: provider-specific specification. For code search this is
                a query string; for web articles a URL (or list of URLs).
            limit: maximum number of items to return.
        """
        raise NotImplementedError


class GiteeAdapter(ForageSource):
    """Gitee provider (authenticated when a token is available)."""

    name = "gitee"
    BASE = "https://gitee.com/api/v5"

    def __init__(self, token: str | None = None, timeout: float = 20.0) -> None:
        self._token = token or _resolve_gitee_token()
        self._timeout = timeout
        # Some gateways drop requests with no User-Agent; set one so the
        # real forage run is not silently dropped.
        self._headers = {
            "User-Agent": "gleanchwah-forage/0.1 (+https://gitee.com/koko0200/glean-chwah)",
        }

    def _auth(self) -> dict:
        return {"access_token": self._token} if self._token else {}

    # -- internal helpers (return raw dicts) ---------------------------------

    def _search_repos(self, query: str, limit: int) -> list[dict]:
        try:
            r = httpx.get(
                f"{self.BASE}/search/repositories",
                params={"q": query, "per_page": min(limit, 20), **self._auth()},
                timeout=self._timeout,
                headers=self._headers,
            )
            if r.is_success:
                return r.json()
        except Exception as exc:  # pragma: no cover - network failure path
            logger.warning("gitee repo search failed: %s", exc)
        return []

    def _search_code(self, query: str, limit: int) -> list[dict]:
        try:
            r = httpx.get(
                f"{self.BASE}/search/code",
                params={"q": query, "per_page": min(limit, 20), **self._auth()},
                timeout=self._timeout,
                headers=self._headers,
            )
            if r.is_success:
                return r.json()
        except Exception as exc:  # pragma: no cover - network failure path
            logger.warning("gitee code search failed: %s", exc)
        return []

    def _fetch_file(self, repo: str, path: str, ref: str = "master") -> str | None:
        try:
            r = httpx.get(
                f"https://gitee.com/{repo}/raw/{ref}/{path}",
                params=self._auth(),
                timeout=self._timeout,
                headers=self._headers,
                follow_redirects=True,
            )
            if r.is_success:
                return r.text
        except Exception as exc:  # pragma: no cover - network failure path
            logger.warning("gitee fetch failed %s/%s: %s", repo, path, exc)
        return None

    # -- public API ---------------------------------------------------------

    def forage(self, spec: str | list[str], limit: int = 10) -> list[ForagedItem]:
        query = spec if isinstance(spec, str) else " ".join(spec)
        items: list[ForagedItem] = []

        for d in self._search_repos(query, limit):
            items.append(
                ForagedItem(
                    source="gitee",
                    title=d.get("full_name", ""),
                    url=d.get("html_url", ""),
                    content=d.get("description", "") or "",
                    language=d.get("language", "") or "",
                    score=float(d.get("score", 0.0) or 0.0),
                    kind="code",
                    extra={"stars": d.get("stargazers_count", 0)},
                ),
            )

        fetched = 0
        for c in self._search_code(query, limit):
            if len(items) >= limit:
                break
            owner = c.get("owner")
            repo_name = c.get("repo")
            path = c.get("path", "") or c.get("filename", "")
            repo = f"{owner}/{repo_name}" if owner and repo_name else ""
            content = ""
            if path and repo and fetched < 5:
                content = self._fetch_file(repo, path) or ""
                fetched += 1
            items.append(
                ForagedItem(
                    source="gitee",
                    title=path or repo,
                    url=c.get("html_url", f"https://gitee.com/{repo}/blob/master/{path}"),
                    content=content,
                    language=path.split(".")[-1] if "." in path else "",
                    kind="code",
                    extra={"sha": c.get("sha")},
                ),
            )
        return items[:limit]


class WebArticleSource(ForageSource):
    """Fetch and clean public web articles (WeChat, Zhihu, blogs, docs).

    ``spec`` is a URL, a comma/whitespace-separated URL string, or a path
    to a ``.txt``/``.urls`` file containing one URL per line. Each page is
    fetched read-only, its main text is extracted, and a ``ForagedItem``
    with ``kind="article"`` is produced. WeChat public-article domains are
    tagged ``source="wechat"`` for downstream routing.
    """

    name = "web"
    WECHAT_HOSTS = ("mp.weixin.qq.com", "weixin.qq.com")

    def __init__(self, timeout: float = 25.0) -> None:
        self._timeout = timeout
        self._headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

    @staticmethod
    def _normalize_spec(spec: str | list[str]) -> list[str]:
        if isinstance(spec, (list, tuple)):
            urls = [u.strip() for u in spec if str(u).strip()]
            return urls
        text = spec.strip()
        if not text:
            return []
        # A path to a URL list file?
        if (text.endswith(".txt") or text.endswith(".urls")) and os.path.isfile(text):
            with open(text, encoding="utf-8") as fh:
                return [u.strip() for u in fh if u.strip()]
        # Otherwise split on commas / whitespace.
        return [u.strip() for u in re.split(r"[,\s]+", text) if u.strip()]

    def forage(self, spec: str | list[str], limit: int = 10) -> list[ForagedItem]:
        items: list[ForagedItem] = []
        for url in self._normalize_spec(spec)[:limit]:
            try:
                r = httpx.get(
                    url, timeout=self._timeout, headers=self._headers, follow_redirects=True
                )
                if not r.is_success:
                    logger.warning("article fetch non-ok %s -> %s", url, r.status_code)
                    continue
                title, text = _extract_article(r.text)
            except Exception as exc:  # pragma: no cover - network failure path
                logger.warning("article fetch failed %s: %s", url, exc)
                continue
            host = _host_of(url)
            source = "wechat" if any(h in host for h in self.WECHAT_HOSTS) else "web"
            items.append(
                ForagedItem(
                    source=source,
                    title=title or url,
                    url=url,
                    content=text,
                    kind="article",
                    language="zh" if source == "wechat" else "",
                ),
            )
        return items


def build_source(name: str = "gitee", **kwargs) -> ForageSource:
    """Factory for knowledge-source providers (pluggable)."""
    if name in ("gitee",):
        return GiteeAdapter(**kwargs)
    if name in ("web", "wechat"):
        return WebArticleSource(**kwargs)
    if name in ("browser", "forage-browser"):
        return BrowserSource(**kwargs)
    if name in ("links", "link-crawl", "crawl"):
        return LinkCrawlSource(**kwargs)
    raise ValueError(f"unknown forage source: {name!r}")


class BrowserSource(ForageSource):
    """Fetch JS-rendered / anti-bot pages via an injectable browser backend.

    Plain web pages are covered by :class:`WebArticleSource` (httpx GET).
    Some targets (SPAs, login-gated content, aggressive bot walls) only
    yield real content after JavaScript executes in a real browser.
    ``BrowserSource`` closes that gap for the L0 *discovery* layer: it
    renders each URL with a browser backend and reuses the same article-text
    cleaning as :class:`WebArticleSource`.

    The backend is dependency-free by design. Pass a ``render`` callable
    ``(url) -> html`` (e.g. driving Playwright/CDP via the ``browser-use``
    skill). If ``render`` is ``None``, a default backend is built that uses
    Playwright's ``sync_playwright`` when installed; otherwise a clear
    ``RuntimeError`` tells the operator exactly how to enable it. This keeps
    the module importable and testable with zero optional dependencies.
    """

    name = "browser"
    WECHAT_HOSTS = ("mp.weixin.qq.com", "weixin.qq.com")

    def __init__(
        self,
        render: Callable[[str], str] | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._timeout = timeout
        self._render = render or (lambda u: _default_browser_render(u, self._timeout))

    def forage(self, spec: str | list[str], limit: int = 10) -> list[ForagedItem]:
        items: list[ForagedItem] = []
        for url in WebArticleSource._normalize_spec(spec)[:limit]:
            try:
                html = self._render(url)
            except Exception as exc:  # pragma: no cover - backend failure path
                logger.warning("browser render failed %s: %s", url, exc)
                continue
            if not html:
                continue
            title, text = _extract_article(html)
            host = _host_of(url)
            source = "wechat" if any(h in host for h in self.WECHAT_HOSTS) else "browser"
            items.append(
                ForagedItem(
                    source=source,
                    title=title or url,
                    url=url,
                    content=text,
                    kind="article",
                    language="zh" if source == "wechat" else "",
                ),
            )
        return items


def _default_browser_render(url: str, timeout: float = 30.0) -> str:
    """Best-effort browser render using Playwright if available.

    Dependency-free: Playwright is optional. Raises a clear ``RuntimeError``
    (not a bare ``ImportError``) when missing so operators know how to enable
    the browser backend, or that they should inject their own ``render``.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError(
            "BrowserSource needs a browser backend. Either `pip install playwright` "
            "and run `playwright install chromium`, or inject a `render` callable "
            "(e.g. via the browser-use skill / CDP) when constructing BrowserSource.",
        ) from exc
    with sync_playwright() as p:  # pragma: no cover - requires browser binary
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(url, timeout=int(timeout * 1000), wait_until="networkidle")
            return page.content()
        finally:
            browser.close()


class LinkCrawlSource(ForageSource):
    """Expand foraging from seed URLs by following same-site links (L0 frontier).

    Given one or more seed URLs, it fetches each seed, extracts outbound links,
    filters them by host / path rules, and recursively fetches the discovered
    pages up to ``max_depth`` / ``max_pages``. Every fetched page becomes a
    ``ForagedItem`` (reusing the same article cleaning as ``WebArticleSource``).

    This upgrades L0 from "single page" to "site discovery": it surfaces
    related patterns on a docs / Zhihu / WeChat-MP site that a single URL would
    miss, while staying strictly read-only (no writes to the target).

    The HTTP backend is injectable ``fetch: (url) -> html`` (default httpx GET)
    so the frontier expansion is fully testable offline.
    """

    name = "links"
    WECHAT_HOSTS = ("mp.weixin.qq.com", "weixin.qq.com")

    def __init__(
        self,
        fetch: Callable[[str], str] | None = None,
        max_depth: int = 1,
        max_pages: int = 12,
        same_domain: bool = True,
        path_filter: str | None = None,
        timeout: float = 25.0,
    ) -> None:
        self._timeout = timeout
        self._max_depth = max_depth
        self._max_pages = max_pages
        self._same_domain = same_domain
        self._path_filter = re.compile(path_filter) if path_filter else None
        self._headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        self._fetch = fetch or self._default_fetch

    def _default_fetch(self, url: str) -> str:
        r = httpx.get(url, timeout=self._timeout, headers=self._headers, follow_redirects=True)
        if not r.is_success:
            raise RuntimeError(f"link forage fetch failed {url} -> {r.status_code}")
        return r.text

    def forage(self, spec: str | list[str], limit: int = 10) -> list[ForagedItem]:
        seeds = WebArticleSource._normalize_spec(spec)
        if not seeds:
            return []
        cap = min(limit, self._max_pages) if limit else self._max_pages
        seed_hosts = {_host_of(u) for u in seeds}
        items: list[ForagedItem] = []
        visited: set[str] = set()
        queue = [(u, 0) for u in seeds]
        while queue and len(items) < cap:
            url, depth = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)
            try:
                html = self._fetch(url)
            except Exception as exc:  # pragma: no cover - network failure path
                logger.warning("link forage fetch failed %s: %s", url, exc)
                continue
            title, text = _extract_article(html)
            host = _host_of(url)
            source = "wechat" if any(h in host for h in self.WECHAT_HOSTS) else "web"
            items.append(
                ForagedItem(
                    source=source,
                    title=title or url,
                    url=url,
                    content=text,
                    kind="article",
                    language="zh" if source == "wechat" else "",
                    extra={"depth": depth},
                ),
            )
            if depth >= self._max_depth:
                continue
            for link in _extract_links(html, url):
                if link in visited:
                    continue
                lh = _host_of(link)
                if self._same_domain and not any(
                    lh == sh or lh.endswith("." + sh) for sh in seed_hosts
                ):
                    continue
                if self._path_filter and not self._path_filter.search(link):
                    continue
                queue.append((link, depth + 1))
        return items


# -- helpers -----------------------------------------------------------------


def _host_of(url: str) -> str:
    m = re.match(r"https?://([^/]+)/?", url)
    return (m.group(1) if m else "").lower()


def _extract_links(html: str, base_url: str) -> list[str]:
    """Extract absolute, de-duplicated ``<a href>`` links from an HTML document."""
    found: list[str] = []
    seen: set[str] = set()
    for m in re.finditer(r'<a[^>]+href=("|\')(.*?)\1', html, re.I):
        href = m.group(2).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        clean = href.split("#", 1)[0]
        abs_url = _abs_url(clean, base_url)
        if abs_url and abs_url not in seen:
            seen.add(abs_url)
            found.append(abs_url)
    return found


def _abs_url(href: str, base: str) -> str:
    """Resolve ``href`` against ``base`` to an absolute URL."""
    if href.startswith(("http://", "https://")):
        return href
    if href.startswith("//"):
        scheme = base.split("//", 1)[0]
        return f"{scheme}//{href[2:]}"
    try:
        return urljoin(base, href)
    except Exception as _exc:  # pragma: no cover - malformed base
        return ""


def _extract_article(html: str):
    """Return (title, cleaned_text) from an HTML document."""
    title = ""
    # 1) <title> (often empty on JS-heavy pages, e.g. WeChat).
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    if m:
        title = re.sub(r"\s+", " ", _unescape(m.group(1))).strip()
    # 2) <meta property="og:title" content="..."> (covers WeChat/most blogs).
    if not title:
        m = re.search(
            r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)',
            html,
            re.I,
        )
        if m:
            title = re.sub(r"\s+", " ", _unescape(m.group(1))).strip()
    # 3) reversed attribute order.
    if not title:
        m = re.search(
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']',
            html,
            re.I,
        )
        if m:
            title = re.sub(r"\s+", " ", _unescape(m.group(1))).strip()
    parser = _TextExtractor()
    parser.feed(html)
    text = parser.get_text()
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return title, text


class _TextExtractor(HTMLParser):
    _BLOCK = ("p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section")

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "head"):
            self._skip += 1
        if tag in self._BLOCK:
            self._parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "head") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._skip == 0 and data.strip():
            self._parts.append(data.strip())

    def get_text(self) -> str:
        return "".join(self._parts)


def _unescape(s: str) -> str:
    return (
        s.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .replace("&nbsp;", " ")
    )


def _resolve_gitee_token() -> str | None:
    """Resolve Gitee token from env, else from local git remote URL.

    Never logs the token value. Returns ``None`` if unresolved.
    """
    env_tok = os.environ.get("GLEANCHWAH_GITEE_TOKEN")
    if env_tok:
        return env_tok
    try:
        out = subprocess.run(
            ["git", "config", "--get", "remote.origin.url"],
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout.strip()
        m = re.search(r"://[^:/]+:([^@]+)@", out)
        if m:
            return m.group(1)
    except Exception as _exc:  # pragma: no cover - environment without git
        pass
    return None


# -- backward-compatibility aliases (kept minimal; new code uses ForagedItem) --
OSSItem = ForagedItem
OSSAdapter = ForageSource
build_adapter = build_source
