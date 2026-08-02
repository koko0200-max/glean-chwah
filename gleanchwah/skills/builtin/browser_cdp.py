"""browser_cdp - 通过 Chrome DevTools Protocol 连接真实 Chrome。

参考 bb-browser 的思想："你的浏览器就是 API"。我们不启动无头浏览器，而是连接
用户已经登录、带有完整会话的真实 Chrome（默认调试端口 http://127.0.0.1:9222）。
这样拾遗可以操作用户已登录的网页（如后台、社交账号），复用真实身份。

能力分层：
- HTTP-only（始终可用）：list_tabs（GET /json）查看/选取标签页。
- 实时 CDP（需 websocket）：attach/navigate/evaluate/screenshot/get_html。
- 降级模式：当 websockets / websocket-client 均不可用时，自动退化为
  HTTP-only，实时命令显式报错并提示"能力受限"。

websocket 库为可选依赖：通过 try/except import 探测，不新增任何硬依赖。
"""

from __future__ import annotations

import base64
import json
import logging
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_DEVTOOLS_URL: str = "http://127.0.0.1:9222"

skill_meta = {
    "name": "browser_cdp",
    "description": "Drive your real, logged-in Chrome via Chrome DevTools Protocol",
    "category": "network",
    "version": "1.0.0",
}


class _SyncCDP:
    """统一同步 CDP 收发接口，屏蔽 websocket-client / websockets 差异。"""

    def __init__(self, ws_lib: str, conn: Any, timeout: float) -> None:
        self._lib = ws_lib
        self._conn = conn
        self._timeout = timeout

    def send(self, payload: str) -> None:
        if self._lib == "websocket_client":
            self._conn.send(payload)
        else:
            import asyncio

            asyncio.run(self._conn.send(payload))

    def recv(self) -> str:
        if self._lib == "websocket_client":
            return self._conn.recv()
        import asyncio

        return asyncio.run(self._conn.recv())

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception as _exc:
            pass


class CDPBrowser:
    """连接本机真实 Chrome 的调试端口。"""

    def __init__(self, devtools_url: str = DEFAULT_DEVTOOLS_URL, timeout: float = 10.0) -> None:
        self._base = devtools_url.rstrip("/")
        self._timeout = timeout
        self._ws: _SyncCDP | None = None
        self._ws_url: str | None = None
        self._tab_id: str | None = None
        self._ws_lib: str | None = None
        self._try_load_ws()

    def _try_load_ws(self) -> None:
        """探测可用的 websocket 库；两者皆无则降级。"""
        try:
            import websockets  # type: ignore[import-untyped]  # noqa: F401

            self._ws_lib = "websockets"
        except ImportError:
            try:
                import websocket  # websocket-client  # type: ignore[import-untyped]  # noqa: F401

                self._ws_lib = "websocket_client"
            except ImportError:
                self._ws_lib = None
                logger.info("browser_cdp: no websocket lib available, HTTP-only degraded mode")

    @property
    def ws_available(self) -> bool:
        """是否具备实时 CDP（websocket）能力。"""
        return self._ws_lib is not None

    @staticmethod
    def launch_hint() -> str:
        """返回启动 Chrome 调试模式的命令提示文本。"""
        return (
            "启动已登录的真实 Chrome 调试模式：\n"
            "  Windows: chrome.exe --remote-debugging-port=9222 "
            "--user-data-dir=<你的Profile目录>\n"
            "  macOS:   /Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome "
            "--remote-debugging-port=9222\n"
            "  Linux:   google-chrome --remote-debugging-port=9222\n"
            "注意：勿使用 --headless，否则丢失登录态。"
        )

    # ── HTTP 接口（始终可用） ─────────────────────────────────────────────

    def list_tabs(self) -> list[dict[str, Any]]:
        """GET /json 返回所有已打开标签页（含 id/title/url/webSocketDebuggerUrl）。"""
        with urllib.request.urlopen(f"{self._base}/json", timeout=self._timeout) as resp:
            raw = resp.read().decode("utf-8")
        return json.loads(raw)

    def _get_target(self, tab_id: str | None = None) -> dict[str, Any]:
        tabs = self.list_tabs()
        if tab_id is None:
            for t in tabs:
                if t.get("type") == "page":
                    return t
            if tabs:
                return tabs[0]
            raise RuntimeError("No tab available in Chrome")
        for t in tabs:
            if t.get("id") == tab_id:
                return t
        raise KeyError(f"Tab not found: {tab_id}")

    # ── 实时 CDP（需 websocket） ──────────────────────────────────────────

    def attach(self, tab_id: str | None = None) -> str:
        """附加到标签页并建立 websocket 调试会话。

        降级模式（无 websocket 库）下仅记录目标并返回 webSocketDebuggerUrl，
        后续实时命令将不可用并给出明确提示。

        Returns:
            webSocketDebuggerUrl（可能为空字符串，降级时）。
        """
        target = self._get_target(tab_id)
        self._tab_id = target.get("id")
        ws_url = target.get("webSocketDebuggerUrl", "")
        if not self.ws_available or not ws_url:
            logger.warning(
                "browser_cdp: degraded mode, live CDP session unavailable "
                "(ws lib missing or url absent)"
            )
            return ws_url
        if self._ws_lib == "websocket_client":
            import websocket  # type: ignore[import-untyped]

            conn = websocket.create_connection(ws_url, timeout=self._timeout)
        else:
            import asyncio

            import websockets  # type: ignore[import-untyped]

            conn = asyncio.run(websockets.connect(ws_url))
        self._ws = _SyncCDP(self._ws_lib, conn, self._timeout)
        self._ws_url = ws_url
        return ws_url

    def _require_ws(self) -> _SyncCDP:
        if not self.ws_available or self._ws is None:
            raise RuntimeError(
                "Live CDP requires a websocket library (websockets or "
                "websocket-client); currently in HTTP-only degraded mode."
            )
        return self._ws

    def _send_cdp(self, command: dict[str, Any]) -> Any:
        ws = self._require_ws()
        ws.send(json.dumps(command))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == command.get("id"):
                if "error" in msg:
                    raise RuntimeError(f"CDP error: {msg['error']}")
                return msg.get("result")

    def navigate(self, url: str) -> None:
        """在当前标签页导航到 url。"""
        self._send_cdp({"id": 1, "method": "Page.navigate", "params": {"url": url}})

    def evaluate(self, js: str) -> Any:
        """在页面执行 JS 并返回结果（returnByValue）。"""
        result = self._send_cdp(
            {
                "id": 2,
                "method": "Runtime.evaluate",
                "params": {"expression": js, "returnByValue": True},
            }
        )
        return (result or {}).get("result", {}).get("value")

    def get_html(self) -> str:
        """返回当前页面完整 outerHTML。"""
        result = self._send_cdp(
            {
                "id": 4,
                "method": "Runtime.evaluate",
                "params": {
                    "expression": "document.documentElement.outerHTML",
                    "returnByValue": True,
                },
            }
        )
        return (result or {}).get("result", {}).get("value", "")

    def screenshot(self, path: str) -> str:
        """截图并保存为 PNG 文件，返回路径。"""
        result = self._send_cdp(
            {
                "id": 3,
                "method": "Page.captureScreenshot",
                "params": {"format": "png"},
            }
        )
        data = (result or {}).get("data", "")
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(data))
        return path

    def close(self) -> None:
        """关闭 websocket 会话（不影响 Chrome 本身）。"""
        if self._ws is not None:
            self._ws.close()
            self._ws = None


async def execute(args: dict, context: dict) -> str:
    """拾遗技能入口：以 action 驱动 CDP 操作。

    支持的 action：
      - list_tabs：列出 Chrome 当前标签页（无需 websocket）。
      - launch_hint：返回启动 Chrome 调试模式的命令提示。
      - navigate / evaluate / screenshot / html：需 websocket 能力。
    """
    action = args.get("action", "list_tabs")
    devtools_url = args.get("devtools_url", DEFAULT_DEVTOOLS_URL)
    output_path = args.get("output_path", "")

    try:
        browser = CDPBrowser(devtools_url=devtools_url, timeout=float(args.get("timeout", 10)))
    except Exception as e:  # noqa: BLE001
        return f"❌ Failed to init CDP browser: {e}"

    if action == "launch_hint":
        return "💡 " + browser.launch_hint()

    if action == "list_tabs":
        try:
            tabs = browser.list_tabs()
        except Exception as e:  # noqa: BLE001
            return f"❌ list_tabs failed: {e}"
        if not tabs:
            return "🌐 Chrome has no open tabs."
        lines = [f"{t.get('id')}: {t.get('title')} ({t.get('url')})" for t in tabs]
        return "🌐 Chrome tabs:\n" + "\n".join(lines)

    # 以下 action 需要 websocket 实时能力。
    tab_id = args.get("tab_id")
    try:
        if action == "navigate":
            url = args.get("url", "")
            if not url:
                return "❌ 'url' is required for navigate action."
            browser.attach(tab_id)
            browser.navigate(url)
            return f"✅ Navigated to {url}"
        if action == "evaluate":
            js = args.get("js", "")
            if not js:
                return "❌ 'js' is required for evaluate action."
            browser.attach(tab_id)
            value = browser.evaluate(js)
            return f"📤 evaluate result:\n{value}"
        if action == "html":
            browser.attach(tab_id)
            return f"📄 Page HTML:\n{browser.get_html()[:5000]}"
        if action == "screenshot":
            out = output_path or "/tmp/gleanchwah_cdp_screenshot.png"
            browser.attach(tab_id)
            saved = browser.screenshot(out)
            return f"✅ Screenshot saved to {saved}"
        return f"❌ Unknown action: {action}"
    except RuntimeError as e:
        return f"⚠️ {e}\n{browser.launch_hint()}"
    except Exception as e:  # noqa: BLE001
        return f"❌ CDP action '{action}' failed: {e}"
    finally:
        browser.close()
