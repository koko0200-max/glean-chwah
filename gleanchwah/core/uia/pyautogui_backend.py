# mypy: ignore-errors
"""PyAutoGuiBackend — 通用桌面操控回退层（UPGRADE_PLAN 方案二 Phase 1）.

作为 UIA 的回退方案，在所有平台上可用（Windows/macOS/Linux）。
不依赖 Accessibility API，通过坐标和截图操作。

Usage::

    backend = PyAutoGuiBackend()
    if backend.available:
        backend.click_at(200, 150)
        backend.type_text("hello")
        backend.screenshot()
        backend.find_on_screen("button.png")
"""

from __future__ import annotations

import base64
import io
import logging

logger = logging.getLogger(__name__)


class PyAutoGuiBackend:
    """通用桌面操控后端——基于 pyautogui + Pillow。

    适用场景：
      - UIA 不可用时作为回退
      - 跨平台自动化（Windows/macOS/Linux）
      - 通过坐标和截图操作（不依赖 Accessibility）

    安全措施：
      - FAILSAFE: 鼠标移到左上角(0,0)触发异常
      - PAUSE: 每次操作后暂停，防止过快
      - 所有操作返回 bool，便于错误处理
    """

    def __init__(self, pause: float = 0.5, failsafe: bool = True):
        self._available = False
        self._pyautogui = None
        try:
            import pyautogui  # type: ignore[import-not-found]

            pyautogui.FAILSAFE = failsafe
            pyautogui.PAUSE = pause
            self._pyautogui = pyautogui
            self._available = True
        except ImportError:
            logger.info("pyautogui not installed; universal backend disabled")

    # ── 基础属性 ──────────────────────────────────────────────────────────

    @property
    def available(self) -> bool:
        return self._available

    @property
    def screen_size(self) -> tuple[int, int] | None:
        if not self._available:
            return None
        return self._pyautogui.size()

    # ── 截图 ─────────────────────────────────────────────────────────────

    def screenshot(self, region: tuple[int, int, int, int] | None = None) -> str:
        """截取全屏或指定区域，返回 base64 编码的 PNG。

        Args:
            region: (x, y, width, height) 或 None（全屏）

        Returns:
            base64 编码的 PNG 字符串
        """
        if not self._available:
            return ""
        try:
            img = self._pyautogui.screenshot(region=region)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return base64.b64encode(buf.getvalue()).decode()
        except Exception as e:
            logger.warning("Screenshot failed: %s", e)
            return ""

    # ── 鼠标操作 ─────────────────────────────────────────────────────────

    def click_at(self, x: int, y: int, button: str = "left", clicks: int = 1) -> bool:
        """在指定坐标点击。

        Args:
            x, y: 屏幕坐标
            button: "left" | "right" | "middle"
            clicks: 点击次数
        """
        if not self._available:
            return False
        try:
            self._pyautogui.click(x, y, button=button, clicks=clicks)
            logger.debug("Clicked (%d,%d) with %s button", x, y, button)
            return True
        except Exception as e:
            logger.warning("Click failed: %s", e)
            return False

    def double_click_at(self, x: int, y: int) -> bool:
        """双击指定坐标。"""
        return self.click_at(x, y, clicks=2)

    def right_click_at(self, x: int, y: int) -> bool:
        """右键点击指定坐标。"""
        return self.click_at(x, y, button="right")

    def move_to(self, x: int, y: int, duration: float = 0.5) -> bool:
        """移动鼠标到指定坐标。"""
        if not self._available:
            return False
        try:
            self._pyautogui.moveTo(x, y, duration=duration)
            return True
        except Exception as e:
            logger.warning("Move failed: %s", e)
            return False

    def drag_to(self, x: int, y: int, duration: float = 0.5) -> bool:
        """拖拽鼠标到指定坐标。"""
        if not self._available:
            return False
        try:
            self._pyautogui.dragTo(x, y, duration=duration)
            return True
        except Exception as e:
            logger.warning("Drag failed: %s", e)
            return False

    def get_position(self) -> tuple[int, int] | None:
        """获取当前鼠标位置。"""
        if not self._available:
            return None
        try:
            return self._pyautogui.position()
        except Exception as _exc:
            return None

    # ── 键盘操作 ─────────────────────────────────────────────────────────

    def type_text(self, text: str, interval: float = 0.02) -> bool:
        """输入文本（逐字符模拟键盘输入）。

        Args:
            text: 要输入的文本
            interval: 每次按键间隔（秒）
        """
        if not self._available:
            return False
        try:
            self._pyautogui.typewrite(text, interval=interval)
            logger.debug("Typed %d chars", len(text))
            return True
        except Exception as e:
            logger.warning("Type failed: %s", e)
            return False

    def press_key(self, key: str) -> bool:
        """按下并释放单个键。

        Args:
            key: "enter", "tab", "esc", "f1", "ctrl", "a", etc.
        """
        if not self._available:
            return False
        try:
            self._pyautogui.press(key)
            return True
        except Exception as e:
            logger.warning("Press key failed: %s", e)
            return False

    def hotkey(self, *keys: str) -> bool:
        """模拟快捷键组合。

        Args:
            *keys: 键名，如 "ctrl", "c" 表示 Ctrl+C
        """
        if not self._available:
            return False
        try:
            self._pyautogui.hotkey(*keys)
            logger.debug("Hotkey: %s", "+".join(keys))
            return True
        except Exception as e:
            logger.warning("Hotkey failed: %s", e)
            return False

    # ── 滚动 ─────────────────────────────────────────────────────────────

    def scroll(self, amount: int = 3) -> bool:
        """向上滚动鼠标滚轮。

        Args:
            amount: 滚轮刻度数（正=上，负=下）
        """
        if not self._available:
            return False
        try:
            self._pyautogui.scroll(amount)
            return True
        except Exception as e:
            logger.warning("Scroll failed: %s", e)
            return False

    def scroll_down(self, amount: int = 3) -> bool:
        """向下滚动。"""
        return self.scroll(-amount)

    # ── 视觉识别 ─────────────────────────────────────────────────────────

    def find_on_screen(
        self,
        image_path: str,
        confidence: float = 0.9,
        grayscale: bool = False,
    ) -> tuple[int, int] | None:
        """通过模板匹配在屏幕上找元素位置。

        Args:
            image_path: 模板图片路径
            confidence: OpenCV 匹配置信度 (0-1)
            grayscale: 是否灰度匹配（更快）

        Returns:
            (center_x, center_y) 或 None
        """
        if not self._available:
            return None
        try:
            location = self._pyautogui.locateCenterOnScreen(
                image_path,
                confidence=confidence,
                grayscale=grayscale,
            )
            if location:
                logger.debug("Found at (%d,%d) conf=%.2f", location.x, location.y, confidence)
                return (location.x, location.y)
            return None
        except Exception as e:
            logger.debug("Find on screen failed: %s", e)
            return None

    def find_all_on_screen(
        self,
        image_path: str,
        confidence: float = 0.9,
    ) -> list[tuple[int, int]]:
        """找到屏幕上所有匹配位置。

        Returns:
            [(center_x, center_y), ...]
        """
        if not self._available:
            return []
        try:
            locations = list(self._pyautogui.locateAllOnScreen(image_path, confidence=confidence))
            return [(loc.left + loc.width // 2, loc.top + loc.height // 2) for loc in locations]
        except Exception as _exc:
            return []

    # ── 窗口管理 ─────────────────────────────────────────────────────────

    def get_active_window_title(self) -> str:
        """获取当前活动窗口标题。"""
        if not self._available:
            return ""
        try:
            win = self._pyautogui.getActiveWindow()
            return win.title if win else ""
        except Exception as _exc:
            return ""

    def get_all_window_titles(self) -> list[str]:
        """获取所有窗口标题。"""
        if not self._available:
            return []
        try:
            return [w.title for w in self._pyautogui.getAllWindows() if w.title]
        except Exception as _exc:
            return []

    # ── 消息框 ───────────────────────────────────────────────────────────

    def alert(self, text: str, title: str = "GleanChwah") -> bool:
        """显示警告弹窗。"""
        if not self._available:
            return False
        try:
            self._pyautogui.alert(text=text, title=title)
            return True
        except Exception as _exc:
            return False

    def confirm(self, text: str, title: str = "GleanChwah") -> bool:
        """显示确认框（OK/Cancel）。"""
        if not self._available:
            return False
        try:
            return self._pyautogui.confirm(text=text, title=title) == "OK"
        except Exception as _exc:
            return False
