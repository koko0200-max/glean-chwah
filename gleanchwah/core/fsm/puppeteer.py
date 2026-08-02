"""Puppeteer 混合执行层

借鉴 Microsoft UFO² 的核心创新 —— Puppeteer 统一操作接口。

UFO² 设计：API 执行精准高效但覆盖有限，GUI 执行通用灵活但步骤冗长。
UFO² 将两种范式合一，通过统一 Puppeteer 接口动态选择执行模式。

本实现特性：
- 统一 execute() 接口，自动路由 API / GUI 路径
- API 优先策略（速度与精准度）
- GUI 兜底策略（通用性）
- 执行结果统一封装
- 操作历史记录
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ExecutionPath(StrEnum):
    """执行路径。"""

    API = "api"
    GUI = "gui"
    HYBRID = "hybrid"


class ActionStatus(StrEnum):
    """操作执行状态。"""

    SUCCESS = "success"
    FAILED = "failed"
    FALLBACK = "fallback"  # API 失败后转 GUI


@dataclass
class ActionResult:
    """操作执行结果。"""

    action: str
    path: ExecutionPath
    status: ActionStatus
    output: Any = None
    error: str | None = None
    duration_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """执行是否成功。"""
        return self.status in (ActionStatus.SUCCESS, ActionStatus.FALLBACK)


class ExecutionBackend(ABC):
    """执行后端抽象接口。"""

    @abstractmethod
    def can_handle(self, action: str, params: dict[str, Any]) -> bool:
        """判断该后端是否能处理指定操作。"""
        ...

    @abstractmethod
    async def execute(self, action: str, params: dict[str, Any]) -> Any:
        """执行操作，返回结果。失败应抛异常。"""
        ...

    @property
    @abstractmethod
    def path(self) -> ExecutionPath:
        """该后端对应的执行路径。"""
        ...


class APIBackend(ExecutionBackend):
    """API 执行后端。

    通过注册的动作处理器（handler）直接调用程序 API。
    示例：调用 Python 库、COM 接口、REST API 等。
    """

    def __init__(self) -> None:
        self._handlers: dict[str, Any] = {}

    @property
    def path(self) -> ExecutionPath:
        return ExecutionPath.API

    def register(self, action: str, handler: Any) -> None:
        """注册动作处理器（async callable）。"""
        self._handlers[action] = handler

    def can_handle(self, action: str, params: dict[str, Any]) -> bool:
        return action in self._handlers

    async def execute(self, action: str, params: dict[str, Any]) -> Any:
        handler = self._handlers[action]
        return await handler(**params)


class GUIBackend(ExecutionBackend):
    """GUI 执行后端（基础实现）。

    当前版本为模拟实现框架，预留 pywinauto / UIA 集成插槽。
    实际 GUI 操作在 Windows 环境下由 uia 模块提供。
    """

    def __init__(self) -> None:
        self._available = False  # 非 Windows 环境默认不可用
        self._supported_actions: set[str] = {
            "click",
            "double_click",
            "right_click",
            "type_text",
            "press_key",
            "scroll",
            "drag",
            "select",
            "screenshot",
        }

    @property
    def path(self) -> ExecutionPath:
        return ExecutionPath.GUI

    def set_available(self, available: bool) -> None:
        """设置 GUI 后端可用性（由环境检测模块调用）。"""
        self._available = available

    def can_handle(self, action: str, params: dict[str, Any]) -> bool:
        return self._available and action in self._supported_actions

    async def execute(self, action: str, params: dict[str, Any]) -> Any:
        if not self._available:
            raise RuntimeError("GUI 后端在当前环境不可用（需要 Windows + pywinauto）")
        # 实际 GUI 操作由 uia 模块注入，这里提供接口契约
        raise NotImplementedError(
            f"GUI 操作 '{action}' 需要 uia 模块支持，请在 Windows 环境下启用",
        )


class Puppeteer:
    """统一混合执行器。

    API 优先，GUI 兜底。所有操作经过统一入口，自动选择最优路径。

    Example:
        >>> puppeteer = Puppeteer()
        >>> puppeteer.api.register("read_excel", read_excel_handler)
        >>> result = await puppeteer.execute("read_excel", {"path": "data.xlsx"})
        >>> result.path
        <ExecutionPath.API: 'api'>
    """

    def __init__(
        self,
        api_backend: APIBackend | None = None,
        gui_backend: GUIBackend | None = None,
    ) -> None:
        self.api = api_backend or APIBackend()
        self.gui = gui_backend or GUIBackend()
        self._history: list[ActionResult] = []

    @property
    def history(self) -> list[ActionResult]:
        """执行历史（只读副本）。"""
        return list(self._history)

    def _record(self, result: ActionResult) -> ActionResult:
        self._history.append(result)
        return result

    async def _try_backend(
        self,
        backend: ExecutionBackend,
        action: str,
        params: dict[str, Any],
        start: float,
        status: ActionStatus,
        metadata: dict[str, Any] | None = None,
    ) -> ActionResult:
        try:
            output = await backend.execute(action, params)
            return self._record(
                ActionResult(
                    action=action,
                    path=backend.path,
                    status=status,
                    output=output,
                    duration_ms=(time.time() - start) * 1000,
                    metadata=metadata or {},
                )
            )
        except Exception as e:
            return self._record(
                ActionResult(
                    action=action,
                    path=backend.path,
                    status=ActionStatus.FAILED,
                    error=str(e),
                    duration_ms=(time.time() - start) * 1000,
                    metadata=metadata or {},
                )
            )

    async def execute(
        self,
        action: str,
        params: dict[str, Any] | None = None,
        preferred_path: ExecutionPath | None = None,
    ) -> ActionResult:
        """执行操作，自动路由到最优后端。

        路由策略：
        1. 若指定 preferred_path，优先使用该路径
        2. 默认 API 优先：API 可处理则用 API
        3. API 不可处理或执行失败 → 转 GUI 兜底
        4. 两者都不可用 → 返回 FAILED

        Args:
            action: 操作名称
            params: 操作参数
            preferred_path: 可选的偏好路径

        Returns:
            ActionResult（包含路径、状态、输出、耗时）
        """
        params = params or {}
        start = time.time()
        use_api_first = preferred_path != ExecutionPath.GUI

        if use_api_first and self.api.can_handle(action, params):
            try:
                output = await self.api.execute(action, params)
                return self._record(
                    ActionResult(
                        action=action,
                        path=ExecutionPath.API,
                        status=ActionStatus.SUCCESS,
                        output=output,
                        duration_ms=(time.time() - start) * 1000,
                    )
                )
            except Exception as e:
                if self.gui.can_handle(action, params):
                    result = await self._try_backend(
                        self.gui,
                        action,
                        params,
                        start,
                        ActionStatus.FALLBACK,
                        {"api_error": str(e)},
                    )
                    if result.ok:
                        return result
                    return self._record(
                        ActionResult(
                            action=action,
                            path=ExecutionPath.GUI,
                            status=ActionStatus.FAILED,
                            error=f"API 失败: {e}; GUI 兜底失败: {result.error}",
                            duration_ms=(time.time() - start) * 1000,
                        )
                    )
                return self._record(
                    ActionResult(
                        action=action,
                        path=ExecutionPath.API,
                        status=ActionStatus.FAILED,
                        error=str(e),
                        duration_ms=(time.time() - start) * 1000,
                    )
                )

        if self.gui.can_handle(action, params):
            return await self._try_backend(self.gui, action, params, start, ActionStatus.SUCCESS)

        return self._record(
            ActionResult(
                action=action,
                path=ExecutionPath.API if use_api_first else ExecutionPath.GUI,
                status=ActionStatus.FAILED,
                error=f"操作 '{action}' 无任何可用后端处理",
                duration_ms=(time.time() - start) * 1000,
            )
        )

    def stats(self) -> dict[str, Any]:
        """执行统计。"""
        total = len(self._history)
        if total == 0:
            return {"total": 0}
        api_count = sum(1 for r in self._history if r.path == ExecutionPath.API)
        success = sum(1 for r in self._history if r.ok)
        fallback = sum(1 for r in self._history if r.status == ActionStatus.FALLBACK)
        avg_ms = sum(r.duration_ms for r in self._history) / total
        return {
            "total": total,
            "api_count": api_count,
            "gui_count": total - api_count,
            "success": success,
            "fallback": fallback,
            "success_rate": success / total,
            "api_ratio": api_count / total,
            "avg_duration_ms": round(avg_ms, 2),
        }
