"""api_call - Make HTTP requests (GET/POST/PUT/DELETE) to arbitrary URLs."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

skill_meta = {
    "name": "api_call",
    "description": "Make HTTP GET/POST/PUT/DELETE requests to any URL",
    "category": "network",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Make an HTTP API call.

    Args:
      - url (str): Request URL (required)
      - method (str): HTTP method — GET, POST, PUT, DELETE, PATCH (default GET)
      - headers (dict): HTTP headers
      - body (dict|str): Request body (JSON dict or raw string)
      - params (dict): URL query parameters
      - timeout (int): Request timeout in seconds (default 30)
    """
    url = args.get("url", "")
    method = args.get("method", "GET").upper()
    headers = args.get("headers", {})
    body = args.get("body")
    params = args.get("params")
    timeout = int(args.get("timeout", 30))
    logger = context.get("logger")

    if not url:
        return "❌ No URL provided."

    if logger:
        logger.debug("api_call: %s %s", method, url)

    try:
        return await _http_request(url, method, headers, body, params, timeout, logger)
    except ImportError:
        return _http_request_urllib(url, method, headers, body, params, timeout, logger)
    except Exception as e:
        return f"❌ API call error: {e}"


async def _http_request(
    url: str,
    method: str,
    headers: dict[str, str],
    body: Any,
    params: dict[str, Any] | None,
    timeout: int,
    logger: Any,
) -> str:
    """Try httpx first (async), fall back to urllib."""
    try:
        import httpx
    except ImportError:
        raise ImportError("httpx not available") from None

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        # Prepare body
        json_body = None
        text_body = None
        if body:
            if isinstance(body, dict):
                json_body = body
                if "Content-Type" not in {k.lower(): v for k, v in headers.items()}:
                    headers["Content-Type"] = "application/json"
            else:
                text_body = str(body)

        # Query params
        request_params = {}
        if params:
            request_params = params if isinstance(params, dict) else {}

        response = await client.request(
            method=method,
            url=url,
            headers=headers,
            params=request_params,
            json=json_body,
            content=text_body,
        )

        return _format_response(response.status_code, response.headers, response.text, logger)


def _http_request_urllib(
    url: str,
    method: str,
    headers: dict,
    body: Any,
    params: dict | None,
    timeout: int,
    logger: Any,
) -> str:
    """Fallback: use urllib (synchronous)."""
    import urllib.parse
    import urllib.request

    # Query params
    if params:
        url_parts = list(urllib.parse.urlparse(url))
        existing = dict(urllib.parse.parse_qsl(url_parts[4]))
        existing.update(params)
        url_parts[4] = urllib.parse.urlencode(existing)
        url = urllib.parse.urlunparse(url_parts)

    data_bytes = None
    if body:
        if isinstance(body, dict):
            data_bytes = json.dumps(body).encode("utf-8")
            if "Content-Type" not in {k.lower(): k for k in headers}:
                headers["Content-Type"] = "application/json"
        else:
            data_bytes = str(body).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=data_bytes,
        headers=headers or {},
        method=method,
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body_text = resp.read().decode("utf-8", errors="replace")
            return _format_response(resp.status, dict(resp.headers), body_text, logger)
    except urllib.error.HTTPError as e:
        body_text = e.read().decode("utf-8", errors="replace")
        return _format_response(e.code, dict(e.headers), body_text, logger)
    except urllib.error.URLError as e:
        return f"❌ URL error: {e.reason}"


def _format_response(status: int, headers: Mapping[str, str], body_text: str, logger: Any) -> str:
    content_type = ""
    for k, v in headers.items():
        if k.lower() == "content-type":
            content_type = v
            break

    # Truncate body
    max_body = 8000
    if len(body_text) > max_body:
        body_text = body_text[:max_body] + "\n... (truncated)"

    status_icon = "✅" if 200 <= status < 300 else "⚠️" if 300 <= status < 400 else "❌"
    lines = [
        f"{status_icon} HTTP {status}",
        f"   Content-Type: {content_type}",
        f"   Size: {len(body_text)} chars",
        "",
    ]

    # Try to pretty-print JSON
    try:
        parsed = json.loads(body_text)
        lines.append(json.dumps(parsed, indent=2, ensure_ascii=False)[:6000])
    except (json.JSONDecodeError, ValueError):
        lines.append(body_text[:4000])

    return "\n".join(lines)
