"""错误处理统一层.

所有 Gleanchwah 模块抛出的异常都应继承 `GleanChwahError`。
崩溃日志写入 `~/.gleanchwah/logs/crash.log`。
"""

from __future__ import annotations

import logging
import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


# ── 异常类型 ──────────────────────────────────────────────────────────────


class GleanChwahError(Exception):
    """所有 Gleanchwah 异常的基类。"""

    def __init__(self, message: str, *, context: dict[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        self.context = context or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.__class__.__name__,
            "message": self.message,
            "context": self.context,
        }


class ConfigError(GleanChwahError):
    """配置缺失或无效。"""


class ProviderUnavailableError(GleanChwahError):
    """LLM provider 不可用（key 错误、网络问题、超时）。"""


class PermissionDeniedError(GleanChwahError):
    """权限被拒绝。"""

    def __init__(self, message: str, *, tool: str = "", mode: str = ""):
        super().__init__(
            message,
            context={"tool": tool, "mode": mode},
        )


class SkillExecutionError(GleanChwahError):
    """技能执行失败。"""

    def __init__(self, message: str, *, skill_name: str = "", traceback_str: str = ""):
        super().__init__(
            message,
            context={"skill": skill_name, "traceback": traceback_str},
        )


class SandboxError(GleanChwahError):
    """沙箱执行失败。"""


# ── 全局异常处理器 ────────────────────────────────────────────────────────


def install_global_handler(data_dir: Path) -> None:
    """安装全局未捕获异常处理器（写日志）。

    调用此函数后，所有未捕获异常会写入 ~/.gleanchwah/logs/crash.log。
    """
    log_dir = Path(data_dir) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    crash_log = log_dir / "crash.log"

    def _excepthook(exc_type, exc_value, exc_traceback):
        # KeyboardInterrupt 走默认行为
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        tb_str = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
        timestamp = datetime.now().isoformat()
        log_entry = (
            f"\n{'=' * 60}\n"
            f"[{timestamp}] UNCAUGHT EXCEPTION\n"
            f"Type: {exc_type.__name__}\n"
            f"Message: {exc_value}\n"
            f"Traceback:\n{tb_str}\n"
        )
        try:
            crash_log.write_text(
                crash_log.read_text(encoding="utf-8") + log_entry
                if crash_log.exists()
                else log_entry,
                encoding="utf-8",
            )
        except Exception as _exc:
            pass
        # 同时写 stderr（开发模式）
        sys.stderr.write(log_entry)
        sys.stderr.flush()

    sys.excepthook = _excepthook
    logger.info("Global exception handler installed, log: %s", crash_log)


# ── 装饰器 ──────────────────────────────────────────────────────────────


def safe_execute(default_return: Any = None, log_level: int = logging.ERROR):
    """装饰器：捕获异常，记录日志，返回默认值。

    用法::

        @safe_execute(default_return=[], log_level=logging.WARNING)
        def my_skill():
            ...
    """

    def decorator(func):
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except GleanChwahError as e:
                logger.log(log_level, "%s: %s | context=%s", func.__name__, e.message, e.context)
                return default_return
            except Exception as e:
                logger.exception("Unexpected error in %s: %s", func.__name__, e)
                return default_return

        return wrapper

    return decorator


# ── 用户友好提示 ──────────────────────────────────────────────────────────

ERROR_MESSAGES = {
    ConfigError: "配置错误：请检查 .env 文件中的 API Key 是否正确",
    ProviderUnavailableError: "LLM 服务连接失败：请检查网络或 API Key",
    PermissionDeniedError: "权限被拒绝：请切换到 auto 模式或在审批卡片中确认",
    SkillExecutionError: "技能执行失败：详见日志 ~/.gleanchwah/logs/app.log",
    SandboxError: "沙箱执行失败：代码可能存在安全问题",
    GleanChwahError: "未知错误：请查看崩溃日志 ~/.gleanchwah/logs/crash.log",
}


def user_friendly_message(error: Exception) -> str:
    """把异常翻译成用户友好的中文提示。"""
    for exc_type, msg in ERROR_MESSAGES.items():
        if isinstance(error, exc_type):
            return f"{msg}\n\n错误详情：{error}"
    return f"未知错误：{error}"
