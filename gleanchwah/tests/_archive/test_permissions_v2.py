"""Tests for gleanchwah.core.permissions_v2 — PermissionGate v2 with audit log."""

import sqlite3
from pathlib import Path

import pytest
from gleanchwah.core.permissions import (
    ActionKind,
    ActionRequest,
    Decision,
    PermissionMode,
)
from gleanchwah.core.permissions_v2 import (
    PermissionGateV2,
    assess_risk,
    create_production_gate,
    create_test_gate,
)


@pytest.fixture
def tmp_db(tmp_path: Path) -> Path:
    return tmp_path / "audit.db"


@pytest.fixture
def gate(tmp_db: Path) -> PermissionGateV2:
    return PermissionGateV2(
        mode=PermissionMode.INTERACTIVE,
        audit_db_path=tmp_db,
        enable_risk_assessment=True,
    )


def _req(kind: ActionKind, tool: str = "x", args: dict | None = None) -> ActionRequest:
    return ActionRequest(
        kind=kind,
        tool_name=tool,
        description="test",
        args=args or {},
    )


# ── 风险评估 ─────────────────────────────────────────────────────────────


def test_assess_risk_read_low():
    risk = assess_risk(_req(ActionKind.READ, "db_query"))
    assert risk.score < 0.4
    assert risk.level == "low"


def test_assess_risk_exec_critical():
    risk = assess_risk(_req(ActionKind.EXEC, "exec_shell"))
    assert risk.score >= 0.8
    assert risk.level == "critical"


def test_assess_risk_sensitive_credential():
    risk = assess_risk(_req(ActionKind.READ, "db_query", args={"password": "123"}))
    assert "sensitive_credential" in risk.factors


def test_assess_risk_network_request():
    risk = assess_risk(_req(ActionKind.READ, "api_call", args={"url": "https://api.example.com"}))
    assert "network_request" in risk.factors


def test_assess_risk_file_path():
    risk = assess_risk(_req(ActionKind.WRITE, "file_write", args={"path": "/tmp/file.txt"}))
    assert "file_path" in risk.factors


def test_assess_risk_high_risk_tool():
    risk = assess_risk(_req(ActionKind.READ, "exec_shell"))
    assert risk.score >= 0.8
    assert "high_risk_tool:exec_shell" in risk.factors


# ── 审计日志 ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_check_writes_audit_log(gate: PermissionGateV2, tmp_db: Path):
    req = _req(ActionKind.READ, "db_query")
    decision = await gate.check(req)
    assert decision.decision == Decision.ALLOW

    # Flush buffer before querying
    if gate._audit_buffer:
        gate._audit_buffer.flush()

    # 验证审计日志已写入
    with sqlite3.connect(str(tmp_db)) as conn:
        rows = conn.execute(
            "SELECT * FROM permission_audit_log WHERE tool_name = ?",
            ("db_query",),
        ).fetchall()
    assert len(rows) == 1
    assert rows[0][1] == "read"  # action_kind
    assert rows[0][5] == "allow"  # decision


@pytest.mark.asyncio
async def test_check_records_execution_ms(gate: PermissionGateV2, tmp_db: Path):
    req = _req(ActionKind.WRITE, "file_write")
    await gate.check(req)

    # Flush buffer before querying
    if gate._audit_buffer:
        gate._audit_buffer.flush()

    with sqlite3.connect(str(tmp_db)) as conn:
        row = conn.execute("SELECT execution_ms FROM permission_audit_log LIMIT 1").fetchone()
    assert row[0] >= 0


@pytest.mark.asyncio
async def test_get_audit_log(gate: PermissionGateV2):
    req = _req(ActionKind.READ, "calculator")
    await gate.check(req)
    req = _req(ActionKind.WRITE, "file_write")
    await gate.check(req)

    logs = gate.get_audit_log(limit=10)
    assert len(logs) == 2


@pytest.mark.asyncio
async def test_get_audit_log_filter_by_tool(gate: PermissionGateV2):
    req = _req(ActionKind.READ, "calculator")
    await gate.check(req)
    req = _req(ActionKind.WRITE, "file_write")
    await gate.check(req)

    logs = gate.get_audit_log(tool_name="calculator")
    assert len(logs) == 1
    assert logs[0]["tool_name"] == "calculator"


@pytest.mark.asyncio
async def test_get_audit_log_filter_by_decision(gate: PermissionGateV2):
    gate.set_mode(PermissionMode.PLAN)
    req = _req(ActionKind.WRITE, "file_write")
    await gate.check(req)  # plan 模式会 deny

    logs = gate.get_audit_log(decision="deny")
    assert len(logs) >= 1
    assert all(log["decision"] == "deny" for log in logs)


@pytest.mark.asyncio
async def test_no_audit_when_db_path_none():
    """audit_db_path=None 时不写日志。"""
    gate = PermissionGateV2(
        mode=PermissionMode.INTERACTIVE,
        audit_db_path=None,
    )
    req = _req(ActionKind.WRITE, "file_write")
    await gate.check(req)
    # 不应抛异常，也不应有日志
    assert gate.get_audit_log() == []


# ── UI 集成 ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_set_ui_asker():
    gate = PermissionGateV2(mode=PermissionMode.INTERACTIVE)

    async def my_ui_asker(req):
        return type("D", (), {"decision": Decision.ALLOW, "reason": "ui yes"})()

    gate.set_ui_asker(my_ui_asker, ui_type="electron")
    req = _req(ActionKind.WRITE, "file_write")
    decision = await gate.check(req)
    assert decision.decision == Decision.ALLOW


# ── 工厂函数 ─────────────────────────────────────────────────────────────


def test_create_production_gate(tmp_path: Path):
    gate = create_production_gate(tmp_path / "audit.db")
    assert gate.mode == PermissionMode.INTERACTIVE
    assert gate.enable_risk_assessment is True


def test_create_test_gate():
    gate = create_test_gate()
    assert gate.mode == PermissionMode.AUTO
    assert gate.enable_risk_assessment is False
    assert gate.audit_db_path is None
