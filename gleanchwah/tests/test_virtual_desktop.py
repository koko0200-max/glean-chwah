"""测试 gleanchwah.core.virtual_desktop — PiP 虚拟桌面管理器。"""

from __future__ import annotations

from gleanchwah.core.virtual_desktop import VirtualDesktop

# ── 初始化 ────────────────────────────────────────────────────────────────


def test_create_virtual_desktop_default_dimensions():
    """测试创建虚拟桌面的默认尺寸。"""
    vd = VirtualDesktop()
    assert vd._width == 1280
    assert vd._height == 720
    assert vd.available is False


def test_create_virtual_desktop_custom_dimensions():
    """测试自定义尺寸创建虚拟桌面。"""
    vd = VirtualDesktop(width=1920, height=1080)
    assert vd._width == 1920
    assert vd._height == 1080


# ── 状态 ──────────────────────────────────────────────────────────────────


def test_initial_state_inactive():
    """测试初始状态为非活跃。"""
    vd = VirtualDesktop()
    assert vd.active is False


def test_available_is_false_without_electron():
    """测试无 Electron 环境时 available 为 False。"""
    vd = VirtualDesktop()
    assert vd.available is False


# ── 启动/停止 ──────────────────────────────────────────────────────────────


def test_start_returns_false_without_electron():
    """测试无 Electron 环境时启动返回 False。"""
    vd = VirtualDesktop()
    result = vd.start()
    assert result is False
    assert vd.active is False


def test_stop_when_inactive():
    """测试在非活跃状态下停止不报错。"""
    vd = VirtualDesktop()
    vd.stop()  # 不应抛出异常
    assert vd.active is False


# ── 执行 ──────────────────────────────────────────────────────────────────


def test_execute_returns_none_when_inactive():
    """测试非活跃状态执行返回 None。"""
    vd = VirtualDesktop()
    result = vd.execute("navigate", {"url": "https://example.com"})
    assert result is None


def test_execute_with_params():
    """测试执行操作时传入参数。"""
    vd = VirtualDesktop()
    result = vd.execute("click", {"x": 100, "y": 200})
    assert result is None


def test_execute_no_params():
    """测试无参数执行操作。"""
    vd = VirtualDesktop()
    result = vd.execute("screenshot", {})
    assert result is None
