"""Tests for gleanchwah.core.error_handler."""

import logging
from pathlib import Path

from gleanchwah.core.error_handler import (
    ConfigError,
    GleanChwahError,
    PermissionDeniedError,
    ProviderUnavailableError,
    SandboxError,
    SkillExecutionError,
    install_global_handler,
    safe_execute,
    user_friendly_message,
)

# ── 异常类 ────────────────────────────────────────────────────────────────


def test_base_error_carries_context():
    err = GleanChwahError("boom", context={"k": "v"})
    assert str(err) == "boom"
    assert err.context == {"k": "v"}
    d = err.to_dict()
    assert d["type"] == "GleanChwahError"
    assert d["message"] == "boom"
    assert d["context"] == {"k": "v"}


def test_permission_denied_includes_tool():
    err = PermissionDeniedError("denied", tool="file_write", mode="plan")
    assert err.context["tool"] == "file_write"
    assert err.context["mode"] == "plan"


def test_skill_error_includes_traceback():
    err = SkillExecutionError("failed", skill_name="db_query", traceback_str="Traceback...")
    assert err.context["skill"] == "db_query"
    assert "Traceback" in err.context["traceback"]


def test_all_inherit_from_base():
    """所有 Gleanchwah 异常都应继承 GleanChwahError，便于统一捕获。"""
    for cls in [
        ConfigError,
        ProviderUnavailableError,
        PermissionDeniedError,
        SkillExecutionError,
        SandboxError,
    ]:
        assert issubclass(cls, GleanChwahError)


# ── 用户友好提示 ──────────────────────────────────────────────────────────


def test_user_friendly_message_known():
    assert "API Key" in user_friendly_message(ConfigError("bad key"))
    assert "网络" in user_friendly_message(ProviderUnavailableError("timeout"))
    assert "权限" in user_friendly_message(PermissionDeniedError("no"))
    assert "技能" in user_friendly_message(SkillExecutionError("oops"))
    assert "沙箱" in user_friendly_message(SandboxError("blocked"))


def test_user_friendly_message_unknown():
    msg = user_friendly_message(ValueError("random"))
    assert "未知错误" in msg


# ── safe_execute 装饰器 ─────────────────────────────────────────────────


def test_safe_execute_returns_value_on_success():
    @safe_execute(default_return=None)
    def good():
        return 42

    assert good() == 42


def test_safe_execute_returns_default_on_gleanchwah_error(caplog):
    @safe_execute(default_return="DEFAULT", log_level=logging.WARNING)
    def bad():
        raise ConfigError("missing key")

    with caplog.at_level(logging.WARNING):
        result = bad()
    assert result == "DEFAULT"
    assert "missing key" in caplog.text


def test_safe_execute_returns_default_on_generic_exception(caplog):
    @safe_execute(default_return=[])
    def bad():
        raise RuntimeError("network down")

    with caplog.at_level(logging.ERROR):
        result = bad()
    assert result == []


def test_safe_execute_with_args_kwargs():
    @safe_execute(default_return=0)
    def add(a, b):
        if a < 0:
            raise ValueError("negative")
        return a + b

    assert add(1, 2) == 3
    assert add(-1, 2) == 0


# ── 全局异常处理器 ────────────────────────────────────────────────────────


def test_install_global_handler_creates_log(tmp_path: Path):
    install_global_handler(tmp_path)
    crash_log = tmp_path / "logs" / "crash.log"
    # 触发一个未捕获异常
    try:
        raise ValueError("test crash")
    except ValueError:
        import sys

        sys.excepthook(*sys.exc_info())
    assert crash_log.exists()
    content = crash_log.read_text(encoding="utf-8")
    assert "test crash" in content
    assert "UNCAUGHT EXCEPTION" in content


def test_install_global_handler_idempotent(tmp_path: Path):
    """多次调用不会重复安装。"""
    install_global_handler(tmp_path)
    install_global_handler(tmp_path)
    # 不报错即通过
    assert (tmp_path / "logs").exists()
