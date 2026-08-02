"""跨平台桌面自动化后端测试。"""

from unittest.mock import patch

import pytest

# ====================================================================
# create_backend 路由测试
# ====================================================================


class TestCreateBackend:
    def test_create_backend_windows(self):
        """Windows 平台应返回 HybridController。"""
        with patch("platform.system", return_value="Windows"):
            from gleanchwah.core.uia.backend import create_backend

            backend = create_backend()
            assert backend is not None
            # HybridController.name 属性（来自内部 _uia）— 我们用类型判断
            from gleanchwah.core.uia.controller import HybridController

            assert isinstance(backend, HybridController)

    def test_create_backend_linux(self):
        """Linux 平台应返回 LinuxATSPIBackend。"""
        with patch("platform.system", return_value="Linux"):
            from gleanchwah.core.uia.backend import LinuxATSPIBackend, create_backend

            backend = create_backend()
            assert isinstance(backend, LinuxATSPIBackend)
            assert backend.name == "at-spi"

    def test_create_backend_macos(self):
        """macOS (Darwin) 平台应返回 MacOSA11yBackend。"""
        with patch("platform.system", return_value="Darwin"):
            from gleanchwah.core.uia.backend import MacOSA11yBackend, create_backend

            backend = create_backend()
            assert isinstance(backend, MacOSA11yBackend)
            assert backend.name == "macos-a11y"

    def test_create_backend_unsupported(self):
        """未知平台 (Plan9 等) 回退到 HybridController。"""
        with patch("platform.system", return_value="Plan9"):
            from gleanchwah.core.uia.backend import create_backend
            from gleanchwah.core.uia.controller import HybridController

            backend = create_backend()
            assert backend is not None
            assert isinstance(backend, HybridController)

    def test_create_backend_returns_desktop_backend_protocol(self):
        """所有后端都应满足 DesktopBackend 协议（结构化子类型）。"""
        from gleanchwah.core.uia.backend import DesktopBackend

        with patch("platform.system", return_value="Linux"):
            from gleanchwah.core.uia.backend import create_backend

            backend = create_backend()
            assert isinstance(backend, DesktopBackend)


# ====================================================================
# LinuxATSPIBackend 测试
# ====================================================================


class TestLinuxATSPIBackend:
    def test_name(self):
        from gleanchwah.core.uia.backend import LinuxATSPIBackend

        assert LinuxATSPIBackend().name == "at-spi"

    def test_connect_unavailable_returns_false(self):
        """AT-SPI 不可用时，connect 必须返回 False。"""
        from gleanchwah.core.uia.backend import LinuxATSPIBackend

        b = LinuxATSPIBackend()
        b._available = False
        assert b.connect() is False
        assert b.connect("Some Window") is False

    def test_find_element_unavailable_returns_none(self):
        """AT-SPI 不可用时，find_element 返回 None。"""
        from gleanchwah.core.uia.backend import LinuxATSPIBackend

        b = LinuxATSPIBackend()
        b._available = False
        assert b.find_element(name="button") is None
        assert b.find_element(control_type="Button") is None
        assert b.find_element(automation_id="btn1") is None

    def test_click_returns_false_in_stub(self):
        """Stub 实现的 click 永远返回 False。"""
        from gleanchwah.core.uia.backend import LinuxATSPIBackend
        from gleanchwah.core.uia.controller import UIElement

        b = LinuxATSPIBackend()
        b._available = True  # 即使声明可用，stub click 也返回 False
        elem = UIElement(name="x")
        assert b.click(elem) is False

    def test_type_text_returns_false_in_stub(self):
        """Stub 实现的 type_text 永远返回 False。"""
        from gleanchwah.core.uia.backend import LinuxATSPIBackend
        from gleanchwah.core.uia.controller import UIElement

        b = LinuxATSPIBackend()
        assert b.type_text(UIElement(), "hello") is False

    def test_get_control_tree_unavailable_returns_none(self):
        """AT-SPI 不可用时，get_control_tree 返回 None。"""
        from gleanchwah.core.uia.backend import LinuxATSPIBackend

        b = LinuxATSPIBackend()
        b._available = False
        assert b.get_control_tree() is None

    def test_get_control_tree_available_returns_root(self):
        """AT-SPI 可用时，get_control_tree 返回桌面根节点 UIElement。"""
        from gleanchwah.core.uia.backend import LinuxATSPIBackend
        from gleanchwah.core.uia.controller import UIElement

        b = LinuxATSPIBackend()
        b._available = True
        tree = b.get_control_tree()
        assert isinstance(tree, UIElement)
        assert tree.name == "<at-spi-desktop>"
        assert tree.control_type == "desktop"

    def test_satisfies_protocol(self):
        """LinuxATSPIBackend 必须满足 DesktopBackend 协议。"""
        from gleanchwah.core.uia.backend import DesktopBackend, LinuxATSPIBackend

        b = LinuxATSPIBackend()
        assert isinstance(b, DesktopBackend)

    def test_available_property_reflects_internal_state(self):
        """available 属性应反映 _available 内部状态。"""
        from gleanchwah.core.uia.backend import LinuxATSPIBackend

        b = LinuxATSPIBackend()
        b._available = True
        assert b.available is True
        b._available = False
        assert b.available is False


# ====================================================================
# MacOSA11yBackend 测试
# ====================================================================


class TestMacOSA11yBackend:
    def test_name(self):
        from gleanchwah.core.uia.backend import MacOSA11yBackend

        assert MacOSA11yBackend().name == "macos-a11y"

    def test_methods_consistent_with_protocol(self):
        """验证 macOS 后端实现了 DesktopBackend 协议的所有方法。"""
        from gleanchwah.core.uia.backend import DesktopBackend, MacOSA11yBackend

        backend = MacOSA11yBackend()
        # Protocol 结构性类型检查
        assert isinstance(backend, DesktopBackend)

    def test_unavailable_behavior(self):
        """不可用时所有方法都应安全返回 False/None。"""
        from gleanchwah.core.uia.backend import MacOSA11yBackend
        from gleanchwah.core.uia.controller import UIElement

        b = MacOSA11yBackend()
        b._available = False
        assert b.available is False
        assert b.connect() is False
        assert b.connect("Finder") is False
        assert b.find_element() is None
        assert b.find_element(name="x") is None
        assert b.click(UIElement()) is False
        assert b.type_text(UIElement(), "x") is False
        assert b.get_control_tree() is None

    def test_get_control_tree_available_returns_root(self):
        """可用的 stub get_control_tree 返回桌面根节点。"""
        from gleanchwah.core.uia.backend import MacOSA11yBackend
        from gleanchwah.core.uia.controller import UIElement

        b = MacOSA11yBackend()
        b._available = True
        tree = b.get_control_tree()
        assert isinstance(tree, UIElement)
        assert tree.name == "<macos-a11y-desktop>"

    def test_click_and_type_return_false_in_stub(self):
        """Stub 实现的 click/type_text 永远返回 False。"""
        from gleanchwah.core.uia.backend import MacOSA11yBackend
        from gleanchwah.core.uia.controller import UIElement

        b = MacOSA11yBackend()
        b._available = True
        assert b.click(UIElement(name="btn")) is False
        assert b.type_text(UIElement(name="edt"), "hi") is False

    def test_available_property_reflects_internal_state(self):
        from gleanchwah.core.uia.backend import MacOSA11yBackend

        b = MacOSA11yBackend()
        b._available = True
        assert b.available is True
        b._available = False
        assert b.available is False


# ====================================================================
# 集成测试：从 gleanchwah.core.uia 顶层导入
# ====================================================================


class TestPackageReexports:
    def test_top_level_imports(self):
        """__init__ 应正确导出新接口。"""
        from gleanchwah.core.uia import (
            DesktopBackend,
            LinuxATSPIBackend,
            MacOSA11yBackend,
            create_backend,
        )

        assert DesktopBackend is not None
        assert LinuxATSPIBackend is not None
        assert MacOSA11yBackend is not None
        assert create_backend is not None

    def test_all_exports_present(self):
        """__all__ 应包含新旧两套接口。"""
        import gleanchwah.core.uia as uia_pkg

        for name in [
            "UIAController",
            "VisualRecognizer",
            "HybridController",
            "UIElement",
            "ControlType",
            "DesktopBackend",
            "LinuxATSPIBackend",
            "MacOSA11yBackend",
            "create_backend",
        ]:
            assert name in uia_pkg.__all__, f"Missing export: {name}"
            assert hasattr(uia_pkg, name), f"Missing attribute: {name}"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
