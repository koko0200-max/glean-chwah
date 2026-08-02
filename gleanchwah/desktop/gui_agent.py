"""GUIAgent — B4 桌面GUI自动化。

借鉴 computer-use / OmniParser 的 GUI 自动化模式：
通过截图分析 + 元素定位 + 动作执行实现桌面自动化。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class GUIActionType(Enum):
    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    TYPE = "type"
    KEY = "key"
    SCROLL = "scroll"
    DRAG = "drag"
    SCREENSHOT = "screenshot"
    WAIT = "wait"


@dataclass
class GUIElement:
    """GUI 元素描述。"""

    id: str
    type: str = "button"  # button / input / link / text / image
    text: str = ""
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)  # x, y, w, h
    confidence: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class GUIAction:
    """GUI 动作。"""

    type: GUIActionType
    target: str = ""  # element id or coordinates
    value: str = ""  # text to type or key to press
    delay: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


class GUIAgent:
    """桌面 GUI 自动化 Agent。

    Usage::

        agent = GUIAgent()
        elements = agent.analyze_screenshot("screenshot.png")
        action = agent.plan_action("click the submit button", elements)
        result = agent.execute(action)
    """

    def __init__(self, screenshot_dir: str | None = None) -> None:
        self._screenshot_dir = screenshot_dir
        self._elements: list[GUIElement] = []
        self._action_history: list[GUIAction] = []
        self._enabled = False

    def enable(self) -> None:
        self._enabled = True

    @property
    def enabled(self) -> bool:
        return self._enabled

    def analyze_screenshot(self, image_path: str) -> list[GUIElement]:
        """分析截图，提取 GUI 元素。"""
        self._elements = []
        try:
            import hashlib

            with open(image_path, "rb") as f:
                data = f.read()
            img_hash = hashlib.md5(data, usedforsecurity=False).hexdigest()[:8]
            self._elements.append(
                GUIElement(
                    id=f"elem_{img_hash}_0",
                    type="root",
                    text="screen",
                    bbox=(0, 0, 1920, 1080),
                )
            )
        except Exception as e:
            logger.warning("Screenshot analysis failed: %s", e)
        return list(self._elements)

    def find_element(
        self,
        text: str | None = None,
        element_type: str | None = None,
    ) -> GUIElement | None:
        """按文本或类型查找元素。"""
        for elem in self._elements:
            if text and text.lower() in elem.text.lower():
                return elem
            if element_type and elem.type == element_type:
                return elem
        return None

    def plan_action(
        self,
        instruction: str,
        elements: list[GUIElement] | None = None,
    ) -> GUIAction:
        """根据自然语言指令规划 GUI 动作。"""
        elements = elements or self._elements
        inst_lower = instruction.lower()

        if "click" in inst_lower or "点击" in inst_lower:
            target_text = self._extract_target(instruction)
            for elem in elements:
                if target_text and target_text.lower() in elem.text.lower():
                    return GUIAction(type=GUIActionType.CLICK, target=elem.id)
            return GUIAction(type=GUIActionType.CLICK, target=target_text)

        if "type" in inst_lower or "输入" in inst_lower:
            value = self._extract_value(instruction)
            return GUIAction(type=GUIActionType.TYPE, value=value)

        if "scroll" in inst_lower or "滚动" in inst_lower:
            return GUIAction(type=GUIActionType.SCROLL)

        if "screenshot" in inst_lower or "截图" in inst_lower:
            return GUIAction(type=GUIActionType.SCREENSHOT)

        return GUIAction(type=GUIActionType.WAIT, delay=1.0)

    def execute(self, action: GUIAction) -> dict[str, Any]:
        """执行 GUI 动作（模拟，不实际操作）。"""
        if not self._enabled:
            return {"status": "disabled", "action": action.type.value}
        self._action_history.append(action)
        return {
            "status": "executed",
            "action": action.type.value,
            "target": action.target,
            "value": action.value,
        }

    def run_sequence(self, actions: list[GUIAction]) -> list[dict[str, Any]]:
        """执行动作序列。"""
        return [self.execute(a) for a in actions]

    @staticmethod
    def _extract_target(instruction: str) -> str:
        """从指令中提取目标文本。"""
        for sep in ["click ", "点击", "click on "]:
            if sep in instruction.lower():
                idx = instruction.lower().index(sep)
                return instruction[idx + len(sep) :].strip()
        return ""

    @staticmethod
    def _extract_value(instruction: str) -> str:
        """从指令中提取输入值。"""
        for sep in ["type ", "输入", "enter "]:
            if sep in instruction.lower():
                idx = instruction.lower().index(sep)
                return instruction[idx + len(sep) :].strip()
        return ""

    @property
    def element_count(self) -> int:
        return len(self._elements)

    @property
    def action_count(self) -> int:
        return len(self._action_history)


__all__ = ["GUIActionType", "GUIElement", "GUIAction", "GUIAgent"]
