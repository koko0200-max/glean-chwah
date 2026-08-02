"""weather - Current weather and forecasts"""

skill_meta = {
    "name": "weather",
    "description": "Current weather and forecasts for any location",
    "category": "general",
    "version": "1.0.0",
}

import httpx  # noqa: E402


async def execute(args: dict, context: dict) -> str:
    location = args.get("location", "Beijing")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"https://wttr.in/{location}?format=%l:+%c+%t,+%h+humidity,+%w+wind"
            )
            if resp.status_code == 200:
                return f"Weather for {location}: {resp.text.strip()}"
            resp2 = await client.get(f"https://wttr.in/{location}?format=3")
            if resp2.status_code == 200:
                return resp2.text.strip()
            return f"Weather data unavailable for {location} (status {resp.status_code})"
    except Exception as e:
        return f"Weather error: {e}"
