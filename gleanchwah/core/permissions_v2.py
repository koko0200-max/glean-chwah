"""PermissionGate v2 — 修正版（审计日志批量缓冲 + 性能优化）.

修正点（v1 → v2）：
  1. 审计日志批量缓冲（每 10 条或 5 秒批量写入，v1 每次 check 同步写 SQLite，高频时性能瓶颈）
  2. 精简代码
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from gleanchwah.core.permissions import (
    ActionKind,
    ActionRequest,
    Decision,  # noqa: F401
    PermissionDecision,
    PermissionGate,
    PermissionMode,
)

logger = logging.getLogger(__name__)


AUDIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS permission_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action_kind TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    description TEXT,
    args_json TEXT,
    decision TEXT NOT NULL,
    reason TEXT,
    mode TEXT NOT NULL,
    execution_ms INTEGER,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_audit_tool ON permission_audit_log(tool_name);
CREATE INDEX IF NOT EXISTS idx_audit_created ON permission_audit_log(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_decision ON permission_audit_log(decision);
CREATE INDEX IF NOT EXISTS idx_audit_mode ON permission_audit_log(mode);
"""


@dataclass
class RiskScore:
    """风险评估结果。"""

    score: float
    level: str
    factors: list[str]


def assess_risk(request: ActionRequest) -> RiskScore:
    """基于工具名 + args 内容评估风险。"""
    factors: list[str] = []
    base_scores = {
        ActionKind.READ: 0.2,
        ActionKind.WRITE: 0.5,
        ActionKind.SEND: 0.7,
        ActionKind.EXEC: 0.8,
    }
    score = base_scores.get(request.kind, 0.5)
    kind_val = request.kind.value if hasattr(request.kind, "value") else str(request.kind)
    factors.append(f"base:{kind_val}")

    args_str = json.dumps(request.args, ensure_ascii=False).lower()
    if any(k in args_str for k in ["password", "token", "secret", "key", "credential"]):
        score += 0.3
        factors.append("sensitive_credential")
    if any(k in args_str for k in ["http://", "https://", "ftp://"]):
        score += 0.2
        factors.append("network_request")
    if any(k in args_str for k in ["/", "\\", ":", ".exe", ".sh", ".bat"]):
        score += 0.1
        factors.append("file_path")

    high_risk_tools = {
        "exec_shell": 0.9,
        "code_execution": 0.85,
        "file_delete": 0.8,
        "email_send": 0.7,
        "calendar_modify": 0.6,
        "network_diag": 0.5,
    }
    if request.tool_name in high_risk_tools:
        score = max(score, high_risk_tools[request.tool_name])
        factors.append(f"high_risk_tool:{request.tool_name}")

    score = min(score, 1.0)
    if score >= 0.8:
        level = "critical"
    elif score >= 0.6:
        level = "high"
    elif score >= 0.4:
        level = "medium"
    else:
        level = "low"

    return RiskScore(score=score, level=level, factors=factors)


# ── 审计日志批量缓冲（修正：性能优化） ─────────────────────────────────────


class AuditLogBuffer:
    """审计日志批量缓冲：每 10 条或 5 秒批量写入。"""

    def __init__(self, db_path: Path, batch_size: int = 10, flush_interval: float = 5.0):
        self.db_path = Path(db_path)
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        self._buffer: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._last_flush = time.monotonic()

    def add(self, entry: dict[str, Any]) -> None:
        """添加一条日志到缓冲。"""
        with self._lock:
            self._buffer.append(entry)
            # 达到批次大小或超过 flush 间隔时，立即 flush
            if (
                len(self._buffer) >= self.batch_size
                or (time.monotonic() - self._last_flush) >= self.flush_interval
            ):
                self._flush()

    def _flush(self) -> None:
        """批量写入数据库。"""
        if not self._buffer:
            return
        try:
            conn = sqlite3.connect(str(self.db_path))
            with conn:
                conn.executemany(
                    "INSERT INTO permission_audit_log "
                    "(action_kind, tool_name, description, args_json, decision, reason, mode, execution_ms) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            e["action_kind"],
                            e["tool_name"],
                            e["description"],
                            e["args_json"],
                            e["decision"],
                            e["reason"],
                            e["mode"],
                            e["execution_ms"],
                        )
                        for e in self._buffer
                    ],
                )
                conn.commit()
            logger.debug("Flushed %d audit log entries", len(self._buffer))
        except Exception as e:
            logger.warning("Failed to flush audit log: %s", e)
        finally:
            self._buffer.clear()
            self._last_flush = time.monotonic()

    def flush(self) -> None:
        """手动 flush（用于程序退出前）。"""
        with self._lock:
            self._flush()


class PermissionGateV2(PermissionGate):
    """权限门控 v2（修正版：审计日志批量缓冲）。"""

    def __init__(
        self,
        mode: PermissionMode = PermissionMode.INTERACTIVE,
        custom_policy: Any = None,
        interactive_asker: Any = None,
        audit_db_path: str | Path | None = None,
        enable_risk_assessment: bool = True,
    ):
        super().__init__(
            mode=mode,
            custom_policy=custom_policy,
            interactive_asker=interactive_asker,
        )
        self.audit_db_path = Path(audit_db_path) if audit_db_path else None
        self.enable_risk_assessment = enable_risk_assessment
        self._audit_buffer: AuditLogBuffer | None = None
        if self.audit_db_path:
            self._init_audit_db()
            self._audit_buffer = AuditLogBuffer(self.audit_db_path)

    def _init_audit_db(self) -> None:
        """初始化审计日志数据库。"""
        if self.audit_db_path is None:
            return
        self.audit_db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(self.audit_db_path)) as conn:
            conn.executescript(AUDIT_SCHEMA)
            conn.commit()

    async def check(self, request: ActionRequest) -> PermissionDecision:
        """检查 + 写审计日志（批量缓冲）。"""
        risk_score: RiskScore | None = None
        if self.enable_risk_assessment:
            risk_score = assess_risk(request)
            if risk_score.level == "critical":
                logger.warning(
                    "Critical risk detected: %s (score=%.2f, factors=%s)",
                    request.tool_name,
                    risk_score.score,
                    risk_score.factors,
                )

        start_time = datetime.now()
        decision = await super().check(request)
        execution_ms = int((datetime.now() - start_time).total_seconds() * 1000)

        # 修正：批量缓冲写入
        if self._audit_buffer:
            self._audit_buffer.add(
                {
                    "action_kind": request.kind.value,
                    "tool_name": request.tool_name,
                    "description": request.description,
                    "args_json": json.dumps(request.args, ensure_ascii=False),
                    "decision": decision.decision.value,
                    "reason": decision.reason,
                    "mode": self.mode.value,
                    "execution_ms": execution_ms,
                }
            )

        return decision

    def get_audit_log(
        self,
        limit: int = 100,
        tool_name: str | None = None,
        decision: str | None = None,
    ) -> list[dict[str, Any]]:
        """查询审计日志。"""
        if not self.audit_db_path:
            return []
        # 先 flush 缓冲，确保读到最新数据
        if self._audit_buffer:
            self._audit_buffer.flush()
        try:
            with sqlite3.connect(str(self.audit_db_path)) as conn:
                conn.row_factory = sqlite3.Row
                sql = "SELECT * FROM permission_audit_log WHERE 1=1"
                params: list[Any] = []
                if tool_name:
                    sql += " AND tool_name = ?"
                    params.append(tool_name)
                if decision:
                    sql += " AND decision = ?"
                    params.append(decision)
                sql += " ORDER BY created_at DESC LIMIT ?"
                params.append(limit)
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]
        except Exception as e:
            logger.warning("Failed to read audit log: %s", e)
            return []

    def set_ui_asker(self, asker: Any, ui_type: str = "electron") -> None:
        """注入 UI 询问器。"""
        self._interactive_asker = asker
        logger.info("UI asker injected (type=%s)", ui_type)

    def get_risk_assessment(self, request: ActionRequest) -> RiskScore:
        """获取风险评估（不执行 check）。"""
        return assess_risk(request)

    def close(self) -> None:
        """关闭时 flush 缓冲。"""
        if self._audit_buffer:
            self._audit_buffer.flush()


# ── 工厂函数 ─────────────────────────────────────────────────────────────


def create_production_gate(
    audit_db_path: str | Path,
    ui_asker: Any = None,
) -> PermissionGateV2:
    """生产环境权限门控。"""
    return PermissionGateV2(
        mode=PermissionMode.INTERACTIVE,
        interactive_asker=ui_asker,
        audit_db_path=audit_db_path,
        enable_risk_assessment=True,
    )


def create_test_gate() -> PermissionGateV2:
    """测试环境权限门控。"""
    return PermissionGateV2(
        mode=PermissionMode.AUTO,
        audit_db_path=None,
        enable_risk_assessment=False,
    )
