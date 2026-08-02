"""UIA package — Windows UI Automation controllers.

Public surface:

- :class:`UIAController` / :class:`VisualRecognizer` / :class:`HybridController`:
  Windows-only UIA 封装（UFO² 风格，UIA 优先 + 视觉兜底）。
- :class:`DesktopBackend` (Protocol): 跨平台后端统一接口。
- :class:`LinuxATSPIBackend` / :class:`MacOSA11yBackend`: Linux/macOS 占位实现。
- :func:`create_backend`: 依据 ``platform.system()`` 路由到合适后端。
"""

from gleanchwah.core.uia.backend import (
    DesktopBackend,
    LinuxATSPIBackend,
    MacOSA11yBackend,
    create_backend,
)
from gleanchwah.core.uia.controller import (
    ControlType,
    HybridController,
    UIAController,
    UIElement,
    VisualRecognizer,
)

__all__ = [
    # Windows UIA 原生
    "UIAController",
    "VisualRecognizer",
    "HybridController",
    "UIElement",
    "ControlType",
    # 跨平台抽象
    "DesktopBackend",
    "LinuxATSPIBackend",
    "MacOSA11yBackend",
    "create_backend",
]
