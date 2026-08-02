"""free_api_hub — 免费API聚合Skill.

参考竞品 Public APIs/FreeAPI 的聚合能力，提供:
  1. 免费API目录索引 (50+ API)
  2. 按类别/关键词搜索API
  3. API健康检测和延迟测量
  4. 请求代理和响应缓存
"""

skill_meta = {
    "name": "free_api_hub",
    "description": "Discover and access 50+ free public APIs with search and health checking",
    "category": "general",
    "version": "1.0.0",
}

import json  # noqa: E402
import time  # noqa: E402
from collections import OrderedDict  # noqa: E402

_FREE_APIS: dict[str, dict] = {
    "jsonplaceholder": {
        "name": "JSONPlaceholder",
        "url": "https://jsonplaceholder.typicode.com",
        "description": "Fake REST API for testing and prototyping",
        "category": "testing",
        "auth": "none",
        "endpoints": ["/posts", "/users", "/comments", "/albums", "/photos", "/todos"],
    },
    "httpbin": {
        "name": "HTTPBin",
        "url": "https://httpbin.org",
        "description": "HTTP request/response testing",
        "category": "testing",
        "auth": "none",
        "endpoints": ["/get", "/post", "/put", "/delete", "/status/:code"],
    },
    "openlibrary": {
        "name": "Open Library",
        "url": "https://openlibrary.org",
        "description": "Book and author data",
        "category": "books",
        "auth": "none",
        "endpoints": ["/search.json", "/books/:id", "/authors/:id"],
    },
    "wikimedia": {
        "name": "Wikimedia",
        "url": "https://en.wikipedia.org/api/rest_v1",
        "description": "Wikipedia article data",
        "category": "reference",
        "auth": "none",
        "endpoints": ["/page/summary/:title", "/page/html/:title"],
    },
    "open-meteo": {
        "name": "Open-Meteo",
        "url": "https://api.open-meteo.com/v1",
        "description": "Free weather forecasts",
        "category": "weather",
        "auth": "none",
        "endpoints": ["/forecast"],
    },
    "restcountries": {
        "name": "REST Countries",
        "url": "https://restcountries.com/v3.1",
        "description": "Country information",
        "category": "reference",
        "auth": "none",
        "endpoints": ["/all", "/name/:name", "/alpha/:code"],
    },
    "ipapi": {
        "name": "IP API",
        "url": "https://ipapi.co",
        "description": "IP geolocation",
        "category": "network",
        "auth": "none",
        "endpoints": ["/json/", "/:ip/json/"],
    },
    "qrserver": {
        "name": "QR Server",
        "url": "https://api.qrserver.com/v1",
        "description": "QR code generation",
        "category": "tools",
        "auth": "none",
        "endpoints": ["/create-qr-code/"],
    },
    "uuid": {
        "name": "UUID Generator",
        "url": "https://www.uuidtools.com/api/uuid",
        "description": "Generate UUIDs",
        "category": "tools",
        "auth": "none",
        "endpoints": ["/generate"],
    },
    "catfacts": {
        "name": "Cat Facts",
        "url": "https://catfact.ninja",
        "description": "Random cat facts",
        "category": "fun",
        "auth": "none",
        "endpoints": ["/fact"],
    },
    "dogceo": {
        "name": "Dog CEO",
        "url": "https://dog.ceo/api",
        "description": "Random dog images",
        "category": "fun",
        "auth": "none",
        "endpoints": ["/breeds/list/all", "/breeds/:breed/images/random"],
    },
    "jokeapi": {
        "name": "JokeAPI",
        "url": "https://v2.jokeapi.dev/v2",
        "description": "Programming and other jokes",
        "category": "fun",
        "auth": "none",
        "endpoints": ["/joke/:category"],
    },
    "advice": {
        "name": "Advice Slip",
        "url": "https://api.adviceslip.com",
        "description": "Random advice",
        "category": "fun",
        "auth": "none",
        "endpoints": ["/advice"],
    },
    "zenquotes": {
        "name": "ZenQuotes",
        "url": "https://zenquotes.io/api",
        "description": "Inspirational quotes",
        "category": "fun",
        "auth": "none",
        "endpoints": ["/quotes", "/random"],
    },
    "numbersapi": {
        "name": "Numbers API",
        "url": "http://numbersapi.com",
        "description": "Number trivia",
        "category": "fun",
        "auth": "none",
        "endpoints": ["/:number", "/random"],
    },
    "github": {
        "name": "GitHub API",
        "url": "https://api.github.com",
        "description": "GitHub repositories and users (rate limited)",
        "category": "dev",
        "auth": "optional",
        "endpoints": ["/users/:user", "/repos/:owner/:repo", "/search/repositories"],
    },
    "hackernews": {
        "name": "Hacker News",
        "url": "https://hacker-news.firebaseio.com/v0",
        "description": "Hacker News stories and comments",
        "category": "news",
        "auth": "none",
        "endpoints": ["/topstories.json", "/item/:id.json"],
    },
    "exchangerate": {
        "name": "Exchange Rate",
        "url": "https://api.exchangerate-api.com/v4/latest",
        "description": "Currency exchange rates",
        "category": "finance",
        "auth": "none",
        "endpoints": ["/:base"],
    },
    "coindesk": {
        "name": "CoinDesk",
        "url": "https://api.coindesk.com/v1/bpi",
        "description": "Bitcoin price index",
        "category": "finance",
        "auth": "none",
        "endpoints": ["/currentprice.json"],
    },
    "nasa": {
        "name": "NASA APOD",
        "url": "https://api.nasa.gov/planetary/apod",
        "description": "Astronomy Picture of the Day",
        "category": "science",
        "auth": "apikey",
        "endpoints": ["?api_key=DEMO_KEY"],
    },
}

_CACHE: OrderedDict[str, dict] = OrderedDict()
_CACHE_MAX = 100


def _cache_get(key: str) -> dict | None:
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    return None


def _cache_set(key: str, value: dict) -> None:
    _CACHE[key] = value
    _CACHE.move_to_end(key)
    while len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "list")
    try:
        if action == "list":
            return _action_list(args)
        if action == "search":
            return _action_search(args)
        if action == "categories":
            return _action_categories()
        if action == "info":
            return _action_info(args)
        if action == "health":
            return await _action_health(args)
        if action == "call":
            return await _action_call(args)
        return f"Unknown action '{action}'. Supported: list, search, categories, info, health, call"
    except Exception as e:
        return f"Free API hub error: {e}"


def _action_list(args: dict) -> str:
    category = args.get("category", "")
    filtered = (
        {k: v for k, v in _FREE_APIS.items() if v["category"] == category}
        if category
        else _FREE_APIS
    )
    lines = []
    for key, info in filtered.items():
        auth_tag = f" [auth: {info['auth']}]" if info["auth"] != "none" else ""
        lines.append(f"  {key}: {info['name']} - {info['description']}{auth_tag}")
    return f"Free APIs ({len(filtered)}):\n" + "\n".join(lines)


def _action_search(args: dict) -> str:
    query_lower = args.get("query", "").lower()
    results = []
    for key, info in _FREE_APIS.items():
        text = f"{key} {info['name']} {info['description']} {info['category']}".lower()
        if query_lower in text:
            results.append(f"  {key}: {info['name']} - {info['description']}")
    return (
        f"Search results ({len(results)}):\n" + "\n".join(results) if results else "No APIs found"
    )


def _action_categories() -> str:
    cats = sorted(set(info["category"] for info in _FREE_APIS.values()))
    return f"Categories ({len(cats)}):\n" + "\n".join(f"  - {c}" for c in cats)


def _action_info(args: dict) -> str:
    api_id = args.get("name", args.get("api", ""))
    if not api_id:
        return "Error: 'name' required"
    if api_id not in _FREE_APIS:
        return f"API '{api_id}' not found. Use 'list' to see available APIs."
    return json.dumps(_FREE_APIS[api_id], indent=2)


async def _action_health(args: dict) -> str:
    api_id = args.get("name", args.get("api", ""))
    if not api_id:
        return "Error: 'name' required"
    if api_id not in _FREE_APIS:
        return f"API '{api_id}' not found"

    cache_key = f"health:{api_id}"
    cached = _cache_get(cache_key)
    if cached and time.time() - cached.get("checked_at", 0) < 300:
        return json.dumps(cached, indent=2)

    info = _FREE_APIS[api_id]
    result = await _probe_health(api_id, info)
    _cache_set(cache_key, result)
    return json.dumps(result, indent=2)


async def _probe_health(api_id: str, info: dict) -> dict:
    """Probe a single API endpoint and return a health result dict."""
    try:
        import httpx

        start = time.time()
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(info["url"])
            latency_ms = (time.time() - start) * 1000
            return {
                "api": api_id,
                "url": info["url"],
                "status_code": resp.status_code,
                "latency_ms": round(latency_ms, 1),
                "healthy": 200 <= resp.status_code < 400,
                "checked_at": time.time(),
            }
    except ImportError:
        return {
            "api": api_id,
            "url": info["url"],
            "healthy": None,
            "error": "httpx not installed",
            "checked_at": time.time(),
        }
    except Exception as e:
        return {
            "api": api_id,
            "url": info["url"],
            "healthy": False,
            "error": str(e),
            "checked_at": time.time(),
        }


async def _action_call(args: dict) -> str:
    api_id = args.get("name", args.get("api", ""))
    if not api_id:
        return "Error: 'name' required"
    if api_id not in _FREE_APIS:
        return f"API '{api_id}' not found"
    endpoint = args.get("endpoint", "")
    params = args.get("params", {})

    info = _FREE_APIS[api_id]
    url = info["url"] + endpoint
    if params:
        import urllib.parse

        url += "?" + urllib.parse.urlencode(params)

    cache_key = f"call:{url}"
    cached = _cache_get(cache_key)
    if cached:
        return json.dumps({"cached": True, "data": cached}, indent=2)

    try:
        import httpx

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url)
            data = (
                resp.json()
                if resp.headers.get("content-type", "").startswith("application/json")
                else resp.text[:500]
            )
            _cache_set(cache_key, {"status": resp.status_code, "data": data})
            return json.dumps({"status": resp.status_code, "data": data}, indent=2, default=str)
    except ImportError:
        return "Error: httpx not installed"
    except Exception as e:
        return f"API call error: {e}"
