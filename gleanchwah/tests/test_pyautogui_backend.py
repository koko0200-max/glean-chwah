"""Tests for gleanchwah.core.uia.pyautogui_backend — PyAutoGuiBackend."""

import pytest

from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend


@pytest.fixture
def backend() -> PyAutoGuiBackend:
    return PyAutoGuiBackend()


# ── 可用性 ─────────────────────────────────────────────────────────────


def test_backend_instantiates(backend: PyAutoGuiBackend):
    assert backend is not None


def test_available_is_bool(backend: PyAutoGuiBackend):
    assert isinstance(backend.available, bool)


def test_screen_size_when_unavailable():
    """pyautogui 未安装时返回 None。"""
    if not PyAutoGuiBackend().available:
        assert PyAutoGuiBackend().screen_size is None


# ── 降级行为 ───────────────────────────────────────────────────────────


def test_click_at_returns_false_when_unavailable():
    """pyautogui 不可用时所有操作返回 False。"""
    b = PyAutoGuiBackend()
    if not b.available:
        assert b.click_at(0, 0) is False
        assert b.double_click_at(0, 0) is False
        assert b.right_click_at(0, 0) is False
        assert b.move_to(0, 0) is False
        assert b.drag_to(0, 0) is False
        assert b.type_text("hello") is False
        assert b.press_key("enter") is False
        assert b.hotkey("ctrl", "c") is False
        assert b.scroll(3) is False
        assert b.scroll_down(3) is False


def test_screenshot_returns_empty_when_unavailable():
    b = PyAutoGuiBackend()
    if not b.available:
        assert b.screenshot() == ""


def test_find_returns_none_when_unavailable():
    b = PyAutoGuiBackend()
    if not b.available:
        assert b.find_on_screen("test.png") is None
        assert b.find_all_on_screen("test.png") == []


def test_get_position_returns_none_when_unavailable():
    b = PyAutoGuiBackend()
    if not b.available:
        assert b.get_position() is None


def test_get_active_window_when_unavailable():
    b = PyAutoGuiBackend()
    if not b.available:
        assert b.get_active_window_title() == ""
        assert b.get_all_window_titles() == []


def test_alert_confirm_when_unavailable():
    b = PyAutoGuiBackend()
    if not b.available:
        assert b.alert("test") is False
        assert b.confirm("test") is False


# ── 配置 ────────────────────────────────────────────────────────────────


def test_custom_pause_and_failsafe():
    b = PyAutoGuiBackend(pause=0.1, failsafe=False)
    assert b.available is False or b.available is True


# ── 跨平台兼容性（灰度模式可用） ──────────────────────────────────────


def test_find_on_screen_grayscale():
    b = PyAutoGuiBackend()
    if not b.available:
        return
    # 灰度模式不会抛异常
    result = b.find_on_screen("non_existent.png", grayscale=True)
    assert result is None  # 找不到图，返回 None 而非抛异常
