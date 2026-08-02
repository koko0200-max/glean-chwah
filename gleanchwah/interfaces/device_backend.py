"""DeviceBackend — 设备操作抽象接口（P2 储备）.

借鉴 agent-device (Callstack) 的设计模式：
  - Accessibility Tree 替代截图（结构化 snapshot，省 80% token）
  - Semantic Ref (@e1, @e5) 替代坐标
  - CLI + 结构化输出

未来支持：
  - DesktopBackend: 桌面应用操作（Playwright / PyAutoGUI）
  - iOSBackend: iOS 真机（agent-device 桥接）
  - AndroidBackend: Android 真机（agent-device 桥接）
  - IMABackend: IMA 知识库操作
  - EmailBackend: 邮件操作

Usage::

    backend = DesktopBackend()
    await backend.open("gleanchwah-app")
    snapshot = await backend.snapshot()  # accessibility tree
    await backend.click("@e5")  # semantic ref
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class DeviceKind(StrEnum):
    DESKTOP = "desktop"
    IOS = "ios"
    ANDROID = "android"
    IMA = "ima"  # 知识库
    EMAIL = "email"  # 邮件
    FILE = "file"  # 本地文件系统


class InteractionKind(StrEnum):
    READ = "read"  # 只读操作
    WRITE = "write"  # 写入操作
    SEND = "send"  # 外发操作


@dataclass
class DeviceSnapshot:
    """设备界面结构化快照（accessibility tree + 可选截图 base64）。"""

    element_tree: list[
        dict[str, Any]
    ]  # 可交互元素列表 [{"ref":"@e1","type":"button","label":"保存"}]
    screenshot_base64: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    token_estimate: int = 0


@dataclass
class DeviceRef:
    """语义引用（替代坐标）。"""

    ref: str  # "@e1", "@e5", etc.


class DeviceBackend(ABC):
    """设备操作抽象接口。"""

    @property
    @abstractmethod
    def kind(self) -> DeviceKind: ...

    @abstractmethod
    async def open(self, target: str) -> bool:
        """打开或连接到目标（App名/URL/设备ID）。"""

    @abstractmethod
    async def snapshot(self) -> DeviceSnapshot:
        """获取当前界面的结构化快照（accessibility tree）。"""

    @abstractmethod
    async def click(self, ref: DeviceRef) -> bool:
        """点击语义引用标识的元素。"""

    @abstractmethod
    async def fill(self, ref: DeviceRef, text: str) -> bool:
        """在可输入元素中填充文本。"""

    @abstractmethod
    async def screenshot(self) -> str:
        """截图（base64），仅当 accessibility 不可用时兜底。"""

    @abstractmethod
    async def scroll(self, direction: str = "down") -> bool:
        """滚动（up/down/left/right）。"""

    @abstractmethod
    async def close(self) -> None:
        """关闭连接。"""


class DesktopBackend(DeviceBackend):
    """桌面应用后端（基于 Playwright / PyAutoGUI + accessibility）。"""

    kind = DeviceKind.DESKTOP

    async def open(self, target: str) -> bool:
        raise NotImplementedError("DesktopBackend not yet implemented")

    async def snapshot(self) -> DeviceSnapshot:
        raise NotImplementedError

    async def click(self, ref: DeviceRef) -> bool:
        raise NotImplementedError

    async def fill(self, ref: DeviceRef, text: str) -> bool:
        raise NotImplementedError

    async def screenshot(self) -> str:
        raise NotImplementedError

    async def scroll(self, direction: str = "down") -> bool:
        raise NotImplementedError

    async def close(self) -> None:
        pass


class IMABackend(DeviceBackend):
    """IMA 知识库后端。"""

    kind = DeviceKind.IMA

    async def open(self, target: str) -> bool:
        """连接到 IMA 知识库。

        Args:
            target: IMA 知识库 ID 或 URL。
        """
        raise NotImplementedError("IMABackend not yet implemented")

    async def snapshot(self) -> DeviceSnapshot:
        """获取 IMA 知识库的结构化快照（文档列表 + 摘要）。"""
        raise NotImplementedError

    async def click(self, ref: DeviceRef) -> bool:
        raise NotImplementedError

    async def fill(self, ref: DeviceRef, text: str) -> bool:
        raise NotImplementedError

    async def screenshot(self) -> str:
        raise NotImplementedError

    async def scroll(self, direction: str = "down") -> bool:
        raise NotImplementedError

    async def close(self) -> None:
        pass


class EmailBackend(DeviceBackend):
    """邮件后端。"""

    kind = DeviceKind.EMAIL

    async def open(self, target: str) -> bool:
        """打开邮件客户端。

        Args:
            target: 邮箱地址或文件夹。
        """
        raise NotImplementedError("EmailBackend not yet implemented")

    async def snapshot(self) -> DeviceSnapshot:
        """获取邮件列表的结构化快照（标题/发件人/日期/正文摘要）。"""
        raise NotImplementedError

    async def click(self, ref: DeviceRef) -> bool:
        raise NotImplementedError

    async def fill(self, ref: DeviceRef, text: str) -> bool:
        raise NotImplementedError

    async def screenshot(self) -> str:
        raise NotImplementedError

    async def scroll(self, direction: str = "down") -> bool:
        raise NotImplementedError

    async def close(self) -> None:
        pass


class MobileBackend(DeviceBackend):
    """移动端后端（储备，暂不实现）。"""

    kind = DeviceKind.ANDROID

    async def open(self, target: str) -> bool:
        raise NotImplementedError("MobileBackend reserved for P3")

    async def snapshot(self) -> DeviceSnapshot:
        raise NotImplementedError

    async def click(self, ref: DeviceRef) -> bool:
        raise NotImplementedError

    async def fill(self, ref: DeviceRef, text: str) -> bool:
        raise NotImplementedError

    async def screenshot(self) -> str:
        raise NotImplementedError

    async def scroll(self, direction: str = "down") -> bool:
        raise NotImplementedError

    async def close(self) -> None:
        pass


# ── 工厂函数 ─────────────────────────────────────────────────────────────

_BACKENDS: dict[DeviceKind, type[DeviceBackend]] = {
    DeviceKind.DESKTOP: DesktopBackend,
    DeviceKind.IMA: IMABackend,
    DeviceKind.EMAIL: EmailBackend,
    DeviceKind.IOS: MobileBackend,
    DeviceKind.ANDROID: MobileBackend,
    DeviceKind.FILE: DesktopBackend,
}


def create_backend(kind: DeviceKind) -> DeviceBackend:
    """创建设备后端（当前全部为占位，P2 实现）。"""
    cls = _BACKENDS.get(kind)
    if cls is None:
        raise ValueError(f"Unknown device kind: {kind}")
    return cls()
