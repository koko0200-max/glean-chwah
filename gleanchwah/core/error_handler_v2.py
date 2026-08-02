"""ErrorHandler v2 — 修正版（加 import hashlib + RecoveryStrategy 同步退避）.

修正点（v1 → v2）：
  1. 加 `import hashlib`（v1 未 import 就调用 hashlib.sha256，会 NameError）
  2. RecoveryStrategy 对同步函数也用 time.sleep（v1 同步函数没有退避）
  3. 精简代码，删除冗余
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import sqlite3
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


ERROR_STATS_SCHEMA = """
CREATE TABLE IF NOT EXISTS error_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    error_type TEXT NOT NULL,
    module TEXT NOT NULL,
    message TEXT,
    traceback_hash TEXT,
    count INTEGER DEFAULT 1,
    first_seen TEXT DEFAULT (datetime('now')),
    last_seen TEXT DEFAULT (datetime('now')),
    context_json TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_error_aggregate
ON error_stats(error_type, module, traceback_hash);
"""


class ErrorStats:
    """错误统计收集器（修正版：加 import hashlib）。"""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.executescript(ERROR_STATS_SCHEMA)
            conn.commit()

    def record_error(
        self,
        error: Exception,
        module: str = "",
        context: dict[str, Any] | None = None,
    ) -> None:
        """记录一次错误（自动聚合相似错误）。"""
        error_type = type(error).__name__
        message = str(error)
        tb = traceback.format_exc()
        # 修正：加 import hashlib
        tb_hash = hashlib.sha256(tb[:200].encode()).hexdigest()[:16] if tb else "no_tb"

        with sqlite3.connect(str(self.db_path)) as conn:
            cur = conn.execute(
                "UPDATE error_stats SET count = count + 1, last_seen = datetime('now') "
                "WHERE error_type = ? AND module = ? AND traceback_hash = ?",
                (error_type, module, tb_hash),
            )
            if cur.rowcount == 0:
                conn.execute(
                    "INSERT INTO error_stats "
                    "(error_type, module, message, traceback_hash, count, context_json) "
                    "VALUES (?, ?, ?, ?, 1, ?)",
                    (error_type, module, message, tb_hash, __import__("json").dumps(context or {})),
                )
            conn.commit()

    def get_stats(
        self,
        error_type: str | None = None,
        module: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """查询错误统计。"""
        sql = "SELECT * FROM error_stats WHERE 1=1"
        params: list[Any] = []
        if error_type:
            sql += " AND error_type = ?"
            params.append(error_type)
        if module:
            sql += " AND module = ?"
            params.append(module)
        sql += " ORDER BY count DESC, last_seen DESC LIMIT ?"
        params.append(limit)

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_top_errors(self, limit: int = 10) -> list[dict[str, Any]]:
        """获取出现次数最多的错误。"""
        return self.get_stats(limit=limit)


class RecoveryStrategy:
    """错误恢复策略（修正版：同步函数也用 time.sleep）。"""

    def __init__(self, max_retries: int = 3, backoff_factor: float = 2.0):
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor

    async def execute_with_retry(
        self,
        func: Any,
        *args,
        **kwargs,
    ) -> Any:
        """带指数退避的重试执行（修正：同步函数也用 time.sleep）。"""
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                if asyncio.iscoroutinefunction(func):
                    return await func(*args, **kwargs)
                else:
                    return func(*args, **kwargs)
            except Exception as e:
                last_error = e
                if attempt < self.max_retries:
                    wait = self.backoff_factor ** (attempt - 1)
                    logger.warning(
                        "Attempt %d/%d failed: %s, retrying in %.1fs",
                        attempt,
                        self.max_retries,
                        e,
                        wait,
                    )
                    # 修正：同步函数也用 time.sleep
                    if asyncio.iscoroutinefunction(func):
                        await asyncio.sleep(wait)
                    else:
                        time.sleep(wait)
        if last_error is not None:
            raise last_error
        raise RuntimeError("retry_execute: no attempt was made (max_retries < 1)")


class ErrorHandlerV2:
    """统一错误处理器 v2（修正版）。"""

    def __init__(
        self,
        data_dir: Path,
        sentry_dsn: str | None = None,
        enable_stats: bool = True,
        enable_recovery: bool = True,
    ):
        self.data_dir = Path(data_dir)
        self.enable_stats = enable_stats
        self.enable_recovery = enable_recovery
        self.stats: ErrorStats | None = None
        if enable_stats:
            self.stats = ErrorStats(self.data_dir / "data" / "error_stats.db")

        self.sentry_dsn = sentry_dsn
        if sentry_dsn:
            self._init_sentry()

    def _init_sentry(self) -> None:
        """初始化 Sentry SDK。"""
        try:
            import sentry_sdk

            sentry_sdk.init(
                dsn=self.sentry_dsn,
                traces_sample_rate=0.1,
                environment="production",
            )
            logger.info("Sentry initialized")
        except ImportError:
            logger.warning("sentry-sdk not installed, Sentry disabled")

    def install_global_handler(self) -> None:
        """安装全局异常处理器。"""
        log_dir = self.data_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        crash_log = log_dir / "crash.log"

        def _excepthook(exc_type, exc_value, exc_traceback):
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
            sys.stderr.write(log_entry)
            sys.stderr.flush()

            if self.stats:
                try:
                    self.stats.record_error(exc_value, module="uncaught")
                except Exception as _exc:
                    pass

        sys.excepthook = _excepthook
        logger.info("Global exception handler installed (v2)")

    def record_error(
        self,
        error: Exception,
        module: str = "",
        context: dict[str, Any] | None = None,
    ) -> None:
        """手动记录错误。"""
        if self.stats:
            self.stats.record_error(error, module=module, context=context)

    def get_stats(self, **kwargs) -> list[dict[str, Any]]:
        """查询错误统计。"""
        if not self.stats:
            return []
        return self.stats.get_stats(**kwargs)

    def get_top_errors(self, limit: int = 10) -> list[dict[str, Any]]:
        """获取出现次数最多的错误。"""
        if not self.stats:
            return []
        return self.stats.get_top_errors(limit=limit)

    def execute_with_recovery(
        self,
        func: Any,
        *args,
        max_retries: int = 3,
        **kwargs,
    ) -> Any:
        """带恢复策略执行函数（自动重试）。"""
        if not self.enable_recovery:
            return func(*args, **kwargs)
        strategy = RecoveryStrategy(max_retries=max_retries)
        return strategy.execute_with_retry(func, *args, **kwargs)


# ── 工厂函数 ─────────────────────────────────────────────────────────────


def create_production_handler(data_dir: Path, sentry_dsn: str | None = None) -> ErrorHandlerV2:
    """生产环境错误处理器。"""
    return ErrorHandlerV2(
        data_dir=data_dir,
        sentry_dsn=sentry_dsn,
        enable_stats=True,
        enable_recovery=True,
    )


def create_test_handler(data_dir: Path) -> ErrorHandlerV2:
    """测试环境错误处理器。"""
    return ErrorHandlerV2(
        data_dir=data_dir,
        sentry_dsn=None,
        enable_stats=True,
        enable_recovery=False,
    )
