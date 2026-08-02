"""Tests for gleanchwah.core.uia.safety_gate — SafetyGate."""

import pytest

from gleanchwah.core.permissions_v2 import Decision, PermissionMode
from gleanchwah.core.uia.safety_gate import SafetyGate


@pytest.fixture
def gate() -> SafetyGate:
    return SafetyGate(mode=PermissionMode.INTERACTIVE, audit_db_path=None)


# ── 权限级别 ─────────────────────────────────────────────────────────────


def test_read_only_actions():
    gate = SafetyGate()
    assert gate.get_permission_level("screenshot") == "read_only"
    assert gate.get_permission_level("get_window_list") == "read_only"


def test_interactive_actions():
    gate = SafetyGate()
    assert gate.get_permission_level("click") == "interactive"
    assert gate.get_permission_level("type_text") == "interactive"


def test_destructive_actions():
    gate = SafetyGate()
    assert gate.get_permission_level("delete_file") == "destructive"
    assert gate.get_permission_level("run_command") == "destructive"


def test_unknown_action_defaults_interactive():
    gate = SafetyGate()
    assert gate.get_permission_level("unknown_action") == "interactive"


# ── 应用黑白名单 ─────────────────────────────────────────────────────────


def test_whitelist_allows_allowed():
    gate = SafetyGate()
    allowed, reason = gate.check_app_allowed("notepad.exe")
    assert allowed is True


def test_blacklist_blocks_regedit():
    gate = SafetyGate()
    allowed, reason = gate.check_app_allowed("regedit.exe")
    assert allowed is False
    assert "黑名单" in reason


def test_unknown_app_default_allowed():
    gate = SafetyGate()
    allowed, reason = gate.check_app_allowed("custom_app.exe")
    assert allowed is True


def test_add_to_whitelist():
    gate = SafetyGate()
    gate.add_to_whitelist("my_app.exe")
    assert "my_app.exe" in gate.app_whitelist


def test_add_to_blacklist():
    gate = SafetyGate()
    gate.add_to_blacklist("danger.exe")
    allowed, reason = gate.check_app_allowed("danger.exe")
    assert allowed is False


# ── 紧急停止 ─────────────────────────────────────────────────────────────


def test_emergency_stop_initial_false():
    gate = SafetyGate()
    assert gate.is_stopped is False


def test_emergency_stop_blocks_all():
    gate = SafetyGate()
    gate.emergency_stop()
    assert gate.is_stopped is True


def test_reset_emergency_stop():
    gate = SafetyGate()
    gate.emergency_stop()
    gate.reset_emergency_stop()
    assert gate.is_stopped is False


# ── request_permission ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_request_permission_blocks_on_emergency_stop():
    gate = SafetyGate()
    gate.emergency_stop()
    decision = await gate.request_permission("click", "按钮", app_name="notepad.exe")
    assert decision.decision == Decision.DENY
    assert "紧急停止" in decision.reason


@pytest.mark.asyncio
async def test_request_permission_blocks_blacklist():
    gate = SafetyGate()
    decision = await gate.request_permission("click", "编辑", app_name="regedit.exe")
    assert decision.decision == Decision.DENY


@pytest.mark.asyncio
async def test_request_permission_allows_read_only():
    gate = SafetyGate(mode=PermissionMode.INTERACTIVE, audit_db_path=None)
    decision = await gate.request_permission("screenshot", "全屏截图")
    assert decision.decision in (Decision.ALLOW, Decision.ASK)


@pytest.mark.asyncio
async def test_batch_permissions_stops_on_deny():
    gate = SafetyGate()
    gate.emergency_stop()
    decisions = await gate.check_batch(
        [
            {"action": "click", "target": "btn1"},
            {"action": "click", "target": "btn2"},
        ]
    )
    assert len(decisions) == 1  # 第一条被拒绝后停止
    assert decisions[0].decision == Decision.DENY


# ── 继承验证 ─────────────────────────────────────────────────────────────


def test_inherits_from_permission_gate_v2():
    from gleanchwah.core.permissions_v2 import PermissionGateV2

    assert issubclass(SafetyGate, PermissionGateV2)


def test_risk_assessment_inherited(gate: SafetyGate):
    request = type(
        "R",
        (),
        {
            "kind": type("K", (), {"READ": "read"}),
            "tool_name": "click",
            "description": "test",
            "args": {},
            "requires_network": False,
            "modifies_filesystem": False,
            "modifies_external_system": False,
        },
    )()
    from gleanchwah.core.permissions_v2 import assess_risk

    risk = assess_risk(request)
    assert hasattr(risk, "score")
