"""跨平台桌面自动化后端抽象层。

设计目标：UIA (Windows) / AT-SPI (Linux) / macOS Accessibility 统一接口。

当前 Windows UIA 完全可用，Linux/macOS 后端为占位实现，
可以后续接入具体技术栈。

设计要点：
- 使用 ``typing.Protocol`` + ``runtime_checkable`` 定义 ``DesktopBackend``，
  让 Linux/macOS 后端通过**结构化类型**自动满足协议，无需显式继承。
- 通过 ``platform.system()`` 在 ``create_backend()`` 中路由到合适后端。
- Windows 上返回 ``HybridController`` 包装 ``UIAController``（UIA+视觉双通道）。
- Linux/macOS 后端在 ``__init__`` 中尝试导入对应原生库；失败时 ``available=False``，
  所有操作返回 ``False`` / ``None``，绝不崩溃。
"""

from __future__ import annotations

import logging
import platform
from typing import Any, Protocol, runtime_checkable

from gleanchwah.core.uia.controller import (
    HybridController,
    UIElement,
)

logger = logging.getLogger(__name__)


@runtime_checkable
class DesktopBackend(Protocol):
    """跨平台桌面自动化后端协议（结构化子类型）。

    任何实现下列属性/方法的类都被视为合规后端。
    用 ``isinstance(obj, DesktopBackend)`` 即可运行时校验。
    """

    @property
    def name(self) -> str: ...
    @property
    def available(self) -> bool: ...
    def connect(self, window_title: str | None = None) -> bool: ...
    def find_element(
        self,
        name: str = "",
        control_type: str = "",
        automation_id: str = "",
    ) -> UIElement | None: ...
    def click(self, element: UIElement) -> bool: ...
    def type_text(self, element: UIElement, text: str) -> bool: ...
    def get_control_tree(self, max_depth: int = 4) -> UIElement | None: ...


class LinuxATSPIBackend:
    """Linux AT-SPI (Assistive Technology Service Provider Interface) 占位实现。

    注意：完整实现需要安装 ``python3-pyatspi`` 包。本类提供基础协议适配，
    实际访问性树遍历需要后续接入。

    启用方法::

        sudo apt-get install python3-pyatspi at-spi2-core

    后续实现可调用：

    - ``Atspi.Accessible.get_root()`` 获取根对象
    - ``get_desktop(0)`` 获取桌面层级
    - 对象方法 ``get_child_at_index`` / ``get_attributes`` / ``get_name``
    """

    name = "at-spi"

    def __init__(self) -> None:
        self._available = False
        try:
            import gi

            gi.require_version("Atspi", "2.0")
            from gi.repository import Atspi  # noqa: F401

            self._available = True
            logger.debug("AT-SPI backend loaded")
        except (ImportError, ValueError):
            logger.debug("AT-SPI not available (install python3-pyatspi on Linux)")

    @property
    def available(self) -> bool:
        return self._available

    def connect(self, window_title: str | None = None) -> bool:
        if not self._available:
            return False
        # 真实实现：Atspi.Accessible.get_desktop(0) 获取根节点
        logger.debug("AT-SPI: connect to '%s' (stub)", window_title or "desktop")
        return True

    def find_element(
        self,
        name: str = "",
        control_type: str = "",
        automation_id: str = "",
    ) -> UIElement | None:
        if not self._available:
            return None
        # 真实实现：递归遍历 Atspi.Accessible 树
        logger.debug(
            "AT-SPI: find_element name='%s' type='%s' (stub)",
            name,
            control_type,
        )
        return None

    def click(self, element: UIElement) -> bool:
        logger.debug("AT-SPI: click '%s' (stub)", element.name)
        return False  # 需要真实操作 do_action(0)

    def type_text(self, element: UIElement, text: str) -> bool:
        logger.debug("AT-SPI: type_text '%s' (stub)", text)
        return False

    def get_control_tree(self, max_depth: int = 4) -> UIElement | None:
        if not self._available:
            return None
        # 真实实现：构建 Atspi 树到 UIElement
        return UIElement(name="<at-spi-desktop>", control_type="desktop", depth=0)


class MacOSA11yBackend:
    """macOS Accessibility API 占位实现。

    启用方法::

        pip install pyobjc-framework-ApplicationServices \\
                    pyobjc-framework-HIServices

    真实实现可使用 ``AXUIElementCreateApplication`` /
    ``AXUIElementCopyAttributeValue`` 来枚举应用窗口和控件。
    """

    name = "macos-a11y"

    def __init__(self) -> None:
        self._available = False
        try:
            import ApplicationServices  # noqa: F401

            self._available = True
            logger.debug("macOS Accessibility backend loaded")
        except ImportError:
            logger.debug("macOS Accessibility not available")

    @property
    def available(self) -> bool:
        return self._available

    def connect(self, window_title: str | None = None) -> bool:
        if not self._available:
            return False
        logger.debug("macOS A11y: connect to '%s' (stub)", window_title or "Finder")
        return True

    def find_element(
        self,
        name: str = "",
        control_type: str = "",
        automation_id: str = "",
    ) -> UIElement | None:
        if not self._available:
            return None
        logger.debug("macOS A11y: find_element (stub)")
        return None

    def click(self, element: UIElement) -> bool:
        logger.debug("macOS A11y: click '%s' (stub)", element.name)
        return False

    def type_text(self, element: UIElement, text: str) -> bool:
        logger.debug("macOS A11y: type_text '%s' (stub)", text)
        return False

    def get_control_tree(self, max_depth: int = 4) -> UIElement | None:
        if not self._available:
            return None
        return UIElement(name="<macos-a11y-desktop>", control_type="desktop", depth=0)


def create_backend() -> Any:
    """根据当前操作系统创建合适的后端。

    Returns:
        桌面自动化后端实例。

        - Windows: ``HybridController`` 包装的 ``UIAController``
        - Linux: ``LinuxATSPIBackend``（占位/可扩展）
        - macOS: ``MacOSA11yBackend``（占位/可扩展）
        - 其他: 回退到 ``HybridController``（Windows 路径）
    """
    system = platform.system()
    if system == "Windows":
        # Windows: 返回 HybridController 包装的 UIAController
        return HybridController()
    elif system == "Linux":
        logger.debug("Linux detected - using AT-SPI backend (stub)")
        return LinuxATSPIBackend()
    elif system == "Darwin":
        logger.debug("macOS detected - using Accessibility backend (stub)")
        return MacOSA11yBackend()
    else:
        logger.warning("Unsupported platform: %s, falling back to Windows UIA", system)
        return HybridController()


__all__ = [
    "DesktopBackend",
    "LinuxATSPIBackend",
    "MacOSA11yBackend",
    "create_backend",
]
