"""web_search - Search the web via HTTP GET requests."""

from __future__ import annotations

from typing import Any

skill_meta = {
    "name": "web_search",
    "description": "Search the web using HTTP requests",
    "category": "network",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Perform a web search.

    Args:
      - query (str): Search query string (required)
      - count (int): Number of results to return (default 5)
      - engine (str): Search engine to use: "duckduckgo" (default)
    """
    query = args.get("query", "")
    count = int(args.get("count", 5))
    engine = args.get("engine", "duckduckgo")

    if not query:
        return "❌ No search query provided."

    logger = context.get("logger")
    if logger:
        logger.debug("web_search: query=%s count=%d engine=%s", query, count, engine)

    try:
        if engine == "duckduckgo":
            return await _duckduckgo_search(query, count, logger)
        else:
            return f"❌ Unsupported search engine: {engine}"
    except Exception as e:
        return f"❌ Web search error: {e}"


async def _duckduckgo_search(query: str, count: int, logger: Any) -> str:
    import json
    import urllib.parse
    import urllib.request

    params = urllib.parse.urlencode({"q": query, "format": "json", "no_html": "1"})
    url = f"https://api.duckduckgo.com/?{params}"

    if logger:
        logger.debug("web_search: requesting %s", url)

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "GleanChwah/1.0", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return f"❌ Search API request failed: {e}"

    results = []

    # Abstract / Answer
    abstract = data.get("Abstract", "")
    if abstract:
        source = data.get("AbstractSource", "")
        results.append(f"📝 **{source}**: {abstract[:500]}")

    # Related topics
    related = data.get("RelatedTopics", [])
    for item in related[:count]:
        if "Text" in item:
            text = item["Text"]
            url_result = item.get("FirstURL", "")
            results.append(f"🔗 [{text}]({url_result})" if url_result else f"• {text}")
        elif "Topics" in item:
            for sub in item["Topics"][: max(1, count - len(results))]:
                text = sub.get("Text", "")
                url_result = sub.get("FirstURL", "")
                results.append(f"🔗 [{text}]({url_result})" if url_result else f"• {text}")

    if not results:
        return f"🔍 No results found for '{query}'."

    output = [f"## Search Results: {query}", ""] + results
    return "\n".join(output[: count + 5])
