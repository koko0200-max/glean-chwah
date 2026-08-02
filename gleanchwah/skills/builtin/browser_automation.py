"""browser_automation - Basic browser automation via Playwright."""

from __future__ import annotations

import asyncio
from typing import Any

skill_meta = {
    "name": "browser_automation",
    "description": "Basic browser automation: screenshots, page navigation, content extraction",
    "category": "network",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Perform browser automation tasks.

    Actions:
      - screenshot: Capture a screenshot of a URL
      - html: Get full HTML of a page
      - text: Extract readable text from a page
      - click: Click an element identified by selector
      - type: Type text into an element

    Args:
      - url (str): Page URL
      - action (str): screenshot, html, text, click, type
      - selector (str): CSS selector for element interaction
      - text (str): Text to type (for type action)
      - output_path (str): Where to save screenshot (optional)
      - wait_ms (int): Milliseconds to wait after page load (default 2000)
    """
    url = args.get("url", "")
    action = args.get("action", "screenshot")
    selector = args.get("selector", "")
    text = args.get("text", "")
    output_path = args.get("output_path", "")
    wait_ms = int(args.get("wait_ms", 2000))
    logger = context.get("logger")

    if not url:
        return "❌ No URL provided."

    if logger:
        logger.debug("browser_automation: url=%s action=%s", url, action)

    try:
        return await _playwright_action(url, action, selector, text, output_path, wait_ms, logger)
    except ImportError:
        return "❌ playwright not installed. Run: pip install playwright && playwright install chromium"
    except Exception as e:
        return f"❌ Browser automation error: {e}"


async def _playwright_action(
    url: str,
    action: str,
    selector: str,
    text: str,
    output_path: str,
    wait_ms: int,
    logger: Any,
) -> str:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return "❌ playwright not installed. Run: pip install playwright && playwright install chromium"

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(wait_ms / 1000)  # Wait for dynamic content

            if action == "screenshot":
                out = output_path or "/tmp/gleanchwah_screenshot.png"
                await page.screenshot(path=out, full_page=True)
                return f"✅ Screenshot saved to {out}"

            elif action == "html":
                html = await page.content()
                return f"📄 Page HTML ({len(html)} chars):\n{html[:5000]}" + (
                    "\n..." if len(html) > 5000 else ""
                )

            elif action == "text":
                page_text = await page.inner_text("body")
                return f"📝 Page text:\n{page_text[:5000]}" + (
                    "\n..." if len(page_text) > 5000 else ""
                )

            elif action == "click":
                if not selector:
                    return "❌ 'selector' is required for click action."
                await page.click(selector)
                await asyncio.sleep(1)
                return f"✅ Clicked element: {selector}"

            elif action == "type":
                if not selector or not text:
                    return "❌ 'selector' and 'text' are required for type action."
                await page.fill(selector, text)
                return f"✅ Typed '{text[:50]}' into {selector}"

            else:
                return f"❌ Unknown action: {action}"

        finally:
            await browser.close()
