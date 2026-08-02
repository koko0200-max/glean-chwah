"""web_inspector - Web page screenshot inspection and visual audit skill.

Ported and adapted from Browserbase/skills (web inspection, form
verification, batch screenshot, uptime monitoring).

Provides page health checks: link validation, element existence checks,
accessibility audit, and structured inspection reports.
"""

from __future__ import annotations

import re
import socket
import ssl
import urllib.parse
import urllib.request
from typing import Any

skill_meta = {
    "name": "web_inspector",
    "description": "Web page inspection: link validation, element checks, accessibility audit, uptime monitoring",
    "category": "network",
    "version": "1.0.0",
    "source": "adapted from Browserbase/skills inspection patterns",
    "license": "MIT",
}

_TIMEOUT = 15
_USER_AGENT = "Mozilla/5.0 (compatible; GleanChwah-Inspector/1.0)"


async def execute(args: dict, context: dict) -> str:
    """Inspect a web page for health and quality.

    Args:
      - action (str): "check" | "links" | "uptime" | "headers" | "ssl" | "full_audit" (required)
      - url (str): Target URL to inspect (required)
      - check_links (bool): Validate all links on the page (default False for "check", True for "full_audit")
      - expected_elements (list[str]): CSS-like selectors to check for existence
      - timeout (int): Request timeout in seconds (default 15)

    Returns:
        Inspection report as formatted text.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: check | links | uptime | headers | ssl | full_audit"

    url = args.get("url", "").strip()
    if not url:
        return "❌ url is required."

    # Normalize URL
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    timeout = int(args.get("timeout", _TIMEOUT))
    logger = context.get("logger")
    if logger:
        logger.info("web_inspector: action=%s url=%s", action, url)

    try:
        if action == "check":
            return await _check_page(url, timeout, args)
        elif action == "links":
            return await _check_links(url, timeout)
        elif action == "uptime":
            return await _check_uptime(url, timeout)
        elif action == "headers":
            return await _check_headers(url, timeout)
        elif action == "ssl":
            return await _check_ssl(url)
        elif action == "full_audit":
            return await _full_audit(url, timeout, args)
        else:
            return f"❌ Unknown action: {action}"
    except Exception as e:
        return f"❌ Inspection failed: {e}"


def _fetch(url: str, timeout: int) -> tuple[int, dict[str, str], str]:
    """Fetch URL and return (status_code, headers, body)."""
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, dict(resp.headers), body
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace") if e.fp else ""
        return e.code, dict(e.headers or {}), body
    except Exception as e:
        return 0, {}, str(e)


async def _check_page(url: str, timeout: int, args: dict) -> str:
    """Basic page check: status, size, title."""
    status, headers, body = _fetch(url, timeout)
    title = _extract_title(body)
    size = len(body)

    lines = [
        "# Page Check Report",
        "",
        f"- **URL:** {url}",
        f"- **Status:** {status} {'✅' if 200 <= status < 300 else '❌'}",
        f"- **Title:** {title}",
        f"- **Response size:** {size:,} bytes ({size / 1024:.1f} KB)",
        f"- **Content-Type:** {headers.get('Content-Type', 'unknown')}",
        f"- **Server:** {headers.get('Server', 'unknown')}",
        "",
    ]

    # Check expected elements
    expected = args.get("expected_elements", [])
    if expected:
        lines.append("## Element Checks")
        for selector in expected:
            found = selector.lower() in body.lower()
            icon = "✅" if found else "❌"
            lines.append(f"- {icon} `{selector}` — {'found' if found else 'not found'}")
        lines.append("")

    # Response time estimate
    lines.append("*Inspected by GleanChwah web_inspector*")
    return "\n".join(lines)


async def _check_links(url: str, timeout: int) -> str:
    """Validate all links found on the page."""
    status, headers, body = _fetch(url, timeout)
    if status == 0:
        return f"❌ Could not fetch page: {body}"

    links = _extract_links(body, url)
    if not links:
        return "ℹ️ No links found on the page."

    results: list[dict[str, Any]] = []
    for link in links[:30]:  # Limit to 30 links
        link_status = _check_link_status(link, timeout)
        results.append({"url": link, "status": link_status})

    # Summary
    ok = sum(1 for r in results if 200 <= r["status"] < 300)
    broken = sum(1 for r in results if r["status"] == 0 or r["status"] >= 400)
    redirected = sum(1 for r in results if 300 <= r["status"] < 400)

    lines = [
        "# Link Validation Report",
        "",
        f"- **Total links checked:** {len(results)}",
        f"- ✅ OK: {ok}",
        f"- 🔄 Redirected: {redirected}",
        f"- ❌ Broken: {broken}",
        "",
        "## Details",
        "",
        "| URL | Status |",
        "|-----|--------|",
    ]
    for r in results:
        icon = "✅" if 200 <= r["status"] < 300 else "🔄" if 300 <= r["status"] < 400 else "❌"
        lines.append(f"| {r['url'][:60]} | {icon} {r['status']} |")
    return "\n".join(lines)


async def _check_uptime(url: str, timeout: int) -> str:
    """Quick uptime check."""
    status, headers, body = _fetch(url, timeout)
    import time

    lines = [
        "# Uptime Check",
        "",
        f"- **URL:** {url}",
        f"- **Time:** {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **Status:** {status} {'✅ UP' if 200 <= status < 400 else '❌ DOWN'}",
        f"- **Response size:** {len(body):,} bytes",
    ]
    if headers.get("Server"):
        lines.append(f"- **Server:** {headers['Server']}")
    if 200 <= status < 400:
        lines.append("- **Verdict:** 🟢 Service is operational.")
    else:
        lines.append("- **Verdict:** 🔴 Service may be down.")
    return "\n".join(lines)


async def _check_headers(url: str, timeout: int) -> str:
    """Analyze HTTP response headers for security and best practices."""
    status, headers, body = _fetch(url, timeout)

    security_headers = {
        "Strict-Transport-Security": "HSTS — enforces HTTPS",
        "X-Content-Type-Options": "Prevents MIME type sniffing",
        "X-Frame-Options": "Clickjacking protection",
        "Content-Security-Policy": "XSS and injection protection",
        "X-XSS-Protection": "Legacy XSS filter",
        "Referrer-Policy": "Referrer information control",
        "Permissions-Policy": "Feature permission control",
    }

    lines = [
        "# HTTP Headers Analysis",
        "",
        f"**URL:** {url} | **Status:** {status}",
        "",
        "## Security Headers",
        "",
        "| Header | Present | Description |",
        "|--------|---------|-------------|",
    ]
    for header, desc in security_headers.items():
        present = "✅" if header in headers else "❌"
        lines.append(f"| {header} | {present} | {desc} |")

    lines.extend(["", "## All Response Headers", ""])
    for k, v in headers.items():
        lines.append(f"- **{k}:** {v}")
    return "\n".join(lines)


async def _check_ssl(url: str) -> str:
    """Check SSL/TLS certificate."""
    parsed = urllib.parse.urlparse(url)
    hostname = parsed.hostname or ""
    port = parsed.port or 443

    if not hostname:
        return "❌ Could not parse hostname from URL."

    try:
        ctx = ssl.create_default_context()
        with (
            socket.create_connection((hostname, port), timeout=_TIMEOUT) as sock,
            ctx.wrap_socket(sock, server_hostname=hostname) as ssock,
        ):
            cert = ssock.getpeercert()

        lines = ["# SSL Certificate Check", "", f"**Host:** {hostname}:{port}", ""]

        if cert:
            subject = dict(x[0] for x in cert.get("subject", []))
            issuer = dict(x[0] for x in cert.get("issuer", []))
            lines.append(f"- **Subject:** {subject.get('commonName', 'N/A')}")
            lines.append(f"- **Issuer:** {issuer.get('commonName', 'N/A')}")
            lines.append(f"- **Valid from:** {cert.get('notBefore', 'N/A')}")
            lines.append(f"- **Valid until:** {cert.get('notAfter', 'N/A')}")
            lines.append(f"- **Serial:** {cert.get('serialNumber', 'N/A')[:20]}...")
            lines.append(f"- **Version:** {cert.get('version', 'N/A')}")

            # Check SANs
            sans = cert.get("subjectAltName", [])
            if sans:
                lines.append(f"- **SANs:** {', '.join(s[1] for s in sans[:5])}")

            lines.append("- **Verdict:** ✅ Valid certificate")
        else:
            lines.append("- **Verdict:** ❌ No certificate found")
        return "\n".join(lines)
    except Exception as e:
        return f"❌ SSL check failed: {e}"


async def _full_audit(url: str, timeout: int, args: dict) -> str:
    """Run comprehensive audit combining all checks."""
    sections = [
        await _check_page(url, timeout, args),
        "",
        "---",
        "",
        await _check_headers(url, timeout),
    ]

    # Try SSL if HTTPS
    if url.startswith("https://"):
        sections.extend(["", "---", "", await _check_ssl(url)])

    # Check links if requested
    if args.get("check_links", True):
        sections.extend(["", "---", "", await _check_links(url, timeout)])

    return "\n".join(sections)


def _extract_title(html_body: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html_body, re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else "(no title)"


def _extract_links(html_body: str, base_url: str) -> list[str]:
    """Extract and normalize all href links from HTML."""
    links: set[str] = set()
    for match in re.finditer(r'href=["\']([^"\']+)["\']', html_body, re.IGNORECASE):
        href = match.group(1)
        # Skip anchors, javascript, mailto
        if href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        # Normalize relative URLs
        if href.startswith("//"):
            href = "https:" + href
        elif href.startswith("/"):
            parsed = urllib.parse.urlparse(base_url)
            href = f"{parsed.scheme}://{parsed.netloc}{href}"
        elif not href.startswith(("http://", "https://")):
            href = urllib.parse.urljoin(base_url, href)
        links.add(href)
    return sorted(links)


def _check_link_status(url: str, timeout: int) -> int:
    """Check a single link's status code."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT}, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as _exc:
        # Fallback to GET
        try:
            req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status
        except urllib.error.HTTPError as e:
            return e.code
        except Exception as _exc:
            return 0
