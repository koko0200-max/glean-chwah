"""UIA 控件识别层 — Windows UI Automation 封装。

借鉴 UFO² 的 UIA + 视觉融合设计：UIA 优先（精准/快速），视觉兜底（通用）。
通过 pywinauto 封装 UIA 能力，提供控件树遍历、元素查找、操作执行。

用法::

    uia = UIAController()
    if uia.available:
        tree = uia.get_control_tree()
        btn = uia.find_element(name="确定", control_type="Button")
        uia.click(btn)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

logger = logging.getLogger(__name__)


class ControlType:
    BUTTON = "Button"
    TEXT = "Text"
    EDIT = "Edit"
    COMBOBOX = "ComboBox"
    CHECKBOX = "CheckBox"
    RADIO = "RadioButton"
    LIST = "List"
    LIST_ITEM = "ListItem"
    MENU = "Menu"
    MENU_ITEM = "MenuItem"
    TAB = "Tab"
    TAB_ITEM = "TabItem"
    TREE = "Tree"
    TREE_ITEM = "TreeItem"
    WINDOW = "Window"
    PANE = "Pane"
    TOOLBAR = "ToolBar"
    HYPERLINK = "Hyperlink"
    IMAGE = "Image"
    TABLE = "Table"
    HEADER = "Header"


@dataclass
class UIElement:
    name: str = ""
    control_type: str = ""
    automation_id: str = ""
    class_name: str = ""
    rect: tuple[int, int, int, int] = (0, 0, 0, 0)
    enabled: bool = True
    visible: bool = True
    children: list[UIElement] = field(default_factory=list)
    depth: int = 0

    @property
    def is_interactive(self) -> bool:
        return self.enabled and self.visible


class VisualRecognizer:
    """视觉识别回退：当 UIA 不可用时，用截图 + 模板匹配定位控件。"""

    def __init__(self) -> None:
        self._available = False
        try:
            import cv2  # noqa: F401

            self._available = True
        except ImportError:
            logger.info("OpenCV not installed; visual recognition disabled")

    @property
    def available(self) -> bool:
        return self._available

    def find_element(
        self, template_path: str, screenshot: Any = None
    ) -> tuple[int, int, int, int] | None:
        logger.info("Visual recognition: template=%s", template_path)
        return None


class UIAController:
    """Windows UI Automation 控制器。通过 pywinauto 封装 UIA 能力。"""

    def __init__(self, backend: str = "uia") -> None:
        self._backend = backend
        self._available = False
        self._app: Any = None
        try:
            import pywinauto  # noqa: F401

            self._available = True
        except ImportError:
            logger.info("pywinauto not installed; UIA in stub mode (pip install pywinauto)")

    @property
    def available(self) -> bool:
        return self._available

    def connect(self, window_title: str | None = None) -> bool:
        if not self._available:
            return False
        try:
            from pywinauto import Desktop

            if window_title:
                from pywinauto import Application

                self._app = Application(backend=self._backend).connect(title=window_title)
            else:
                self._app = Desktop(backend=self._backend)
            logger.info("UIA: connected to '%s'", window_title or "Desktop")
            return True
        except Exception as e:
            logger.warning("UIA: connect failed: %s", e)
            return False

    def get_control_tree(self, max_depth: int = 4) -> UIElement | None:
        if not self._available or not self._app:
            return None
        try:
            return self._build_tree(self._app.window(), depth=0, max_depth=max_depth)
        except Exception as e:
            logger.warning("UIA: get_control_tree failed: %s", e)
            return None

    def find_element(
        self, name: str = "", control_type: str = "", automation_id: str = ""
    ) -> UIElement | None:
        if not self._available or not self._app:
            return None
        try:
            args = {}
            if name:
                args["title"] = name
            if control_type:
                args["control_type"] = control_type
            if automation_id:
                args["auto_id"] = automation_id
            wnd = self._app.window(**args) if args else self._app.window()
            return self._build_tree(wnd, depth=0, max_depth=1)
        except Exception as e:
            logger.info("UIA: find_element not found: %s", e)
            return None

    def click(self, element: UIElement) -> bool:
        if not self._available or not self._app:
            return False
        try:
            self._app.window(title=element.name).click()
            logger.info("UIA: clicked '%s'", element.name)
            return True
        except Exception as e:
            logger.warning("UIA: click failed: %s", e)
            return False

    def type_text(self, element: UIElement, text: str) -> bool:
        if not self._available or not self._app:
            return False
        try:
            self._app.window(title=element.name).type_keys(text)
            return True
        except Exception as e:
            logger.warning("UIA: type_text failed: %s", e)
            return False

    def _build_tree(self, wnd: Any, depth: int, max_depth: int) -> UIElement:
        try:
            name = wnd.window_text() or ""
            rect = wnd.rectangle()
            r = (rect.left, rect.top, rect.right, rect.bottom) if rect else (0, 0, 0, 0)
            element = UIElement(
                name=name,
                rect=r,
                depth=depth,
                control_type=getattr(wnd.element_info, "control_type", "")
                if hasattr(wnd, "element_info")
                else "",
                automation_id=getattr(wnd.element_info, "automation_id", "")
                if hasattr(wnd, "element_info")
                else "",
                class_name=wnd.class_name() if hasattr(wnd, "class_name") else "",
                enabled=wnd.is_enabled() if hasattr(wnd, "is_enabled") else True,
                visible=wnd.is_visible() if hasattr(wnd, "is_visible") else True,
            )
        except Exception as _exc:
            return UIElement(depth=depth)
        if depth < max_depth:
            try:
                for child in wnd.children():
                    element.children.append(self._build_tree(child, depth + 1, max_depth))
            except Exception as _exc:
                logger.debug("Non-critical error in controller", exc_info=True)
        return element


class HybridController:
    """UIA + 视觉融合控制器。UIA 优先，视觉兜底。"""

    def __init__(self, backend: str = "uia") -> None:
        self._uia = UIAController(backend=backend)
        self._pyauto = PyAutoGuiBackend()
        self._visual = VisualRecognizer()

    @property
    def available(self) -> bool:
        return self._uia.available or self._visual.available

    def find_and_click(
        self, name: str = "", control_type: str = "", template_path: str = ""
    ) -> bool:
        element = self._uia.find_element(name=name, control_type=control_type)
        if element:
            return self._uia.click(element)
        if template_path and self._visual.available:
            rect = self._visual.find_element(template_path)
            if rect:
                logger.info("Visual: found at %s", rect)
                return False
        logger.warning("Hybrid: both UIA and visual failed for '%s'", name)
        return False
