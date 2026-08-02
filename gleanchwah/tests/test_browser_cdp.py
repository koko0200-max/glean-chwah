"""测试：CDP 真实浏览器工具（list_tabs 解析、降级模式、技能入口）。

全部使用 mock（urllib.request.urlopen），不依赖网络或真实 Chrome。
"""

from __future__ import annotations

import asyncio
import builtins
import json
from unittest.mock import patch

import pytest

from gleanchwah.skills.builtin.browser_cdp import (
    DEFAULT_DEVTOOLS_URL,
    CDPBrowser,
    execute,
)


class _FakeResp:
    def __init__(self, text: str) -> None:
        self._text = text

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *a) -> bool:
        return False

    def read(self) -> bytes:
        return self._text.encode("utf-8")


def _json_resp(obj) -> _FakeResp:
    return _FakeResp(json.dumps(obj))


def test_default_devtools_url() -> None:
    assert DEFAULT_DEVTOOLS_URL == "http://127.0.0.1:9222"


def test_launch_hint_contains_port_flag() -> None:
    hint = CDPBrowser.launch_hint()
    assert "--remote-debugging-port=9222" in hint


def test_list_tabs_parsing() -> None:
    tabs = [
        {
            "id": "t1",
            "type": "page",
            "title": "A",
            "url": "https://a.com",
            "webSocketDebuggerUrl": "ws://127.0.0.1/t1",
        },
        {"id": "t2", "type": "other", "title": "B", "url": "https://b.com"},
    ]
    b = CDPBrowser()
    with patch("urllib.request.urlopen", lambda req, timeout=None: _json_resp(tabs)):
        got = b.list_tabs()
        assert len(got) == 2
        assert got[0]["id"] == "t1"
        # _get_target 默认返回第一个 page 类型标签页（需在 patch 作用域内）。
        target = b._get_target()
        assert target["id"] == "t1"


def test_degraded_mode_when_no_websocket() -> None:
    # 模拟 websockets / websocket-client 均不可用，触发 HTTP-only 降级。
    orig = builtins.__import__

    def _fake_import(name, *a, **k):
        if name in ("websockets", "websocket"):
            raise ImportError("simulated missing")
        return orig(name, *a, **k)

    with patch("builtins.__import__", _fake_import):
        b = CDPBrowser()
    assert b.ws_available is False
    # 实时命令应显式报错，提示降级。
    with pytest.raises(RuntimeError) as exc:
        b.navigate("https://example.com")
    assert "degraded" in str(exc.value).lower()
    with pytest.raises(RuntimeError):
        b.evaluate("1+1")
    with pytest.raises(RuntimeError):
        b.screenshot("/tmp/x.png")


def test_attach_degraded_returns_url_without_session() -> None:
    tabs = [{"id": "t1", "type": "page", "webSocketDebuggerUrl": "ws://x/t1"}]
    b = CDPBrowser()
    b._ws_lib = None  # 强制降级
    with patch("urllib.request.urlopen", lambda req, timeout=None: _json_resp(tabs)):
        ws_url = b.attach("t1")
    assert ws_url == "ws://x/t1"
    assert b._ws is None  # 未建立实时会话


def test_skill_list_tabs_via_mock() -> None:
    tabs = [
        {"id": "t1", "type": "page", "title": "Demo", "url": "https://demo.com"},
    ]
    with patch("urllib.request.urlopen", lambda req, timeout=None: _json_resp(tabs)):
        result = asyncio.run(execute({"action": "list_tabs"}, {"logger": None}))
    assert "Demo" in result
    assert "https://demo.com" in result


def test_skill_launch_hint() -> None:
    result = asyncio.run(execute({"action": "launch_hint"}, {"logger": None}))
    assert "--remote-debugging-port=9222" in result
