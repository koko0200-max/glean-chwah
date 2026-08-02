"""Tests for gleanchwah.core.permissions — Approval Gate."""

import pytest

from gleanchwah.core.permissions import (
    ActionKind,
    ActionRequest,
    Decision,
    PermissionDecision,
    PermissionGate,
    PermissionMode,
)


def _req(kind: ActionKind, tool: str = "x", desc: str = "test") -> ActionRequest:
    return ActionRequest(kind=kind, tool_name=tool, description=desc)


# ── plan 模式 ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_plan_mode_allows_read():
    gate = PermissionGate(mode=PermissionMode.PLAN)
    decision = await gate.check(_req(ActionKind.READ, "db_query"))
    assert decision.decision == Decision.ALLOW


@pytest.mark.asyncio
async def test_plan_mode_blocks_write():
    gate = PermissionGate(mode=PermissionMode.PLAN)
    decision = await gate.check(_req(ActionKind.WRITE, "file_write"))
    assert decision.decision == Decision.DENY


@pytest.mark.asyncio
async def test_plan_mode_blocks_send():
    gate = PermissionGate(mode=PermissionMode.PLAN)
    decision = await gate.check(_req(ActionKind.SEND, "email_send"))
    assert decision.decision == Decision.DENY


@pytest.mark.asyncio
async def test_plan_mode_blocks_exec():
    gate = PermissionGate(mode=PermissionMode.PLAN)
    decision = await gate.check(_req(ActionKind.EXEC, "code_execution"))
    assert decision.decision == Decision.DENY


# ── auto 模式 ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_auto_mode_allows_safe_read():
    gate = PermissionGate(mode=PermissionMode.AUTO)
    decision = await gate.check(_req(ActionKind.READ, "calculator"))
    assert decision.decision == Decision.ALLOW


@pytest.mark.asyncio
async def test_auto_mode_blocks_send():
    gate = PermissionGate(mode=PermissionMode.AUTO)
    decision = await gate.check(_req(ActionKind.SEND, "email_send"))
    assert decision.decision == Decision.DENY


@pytest.mark.asyncio
async def test_auto_mode_blocks_exec():
    gate = PermissionGate(mode=PermissionMode.AUTO)
    decision = await gate.check(_req(ActionKind.EXEC, "exec_shell"))
    assert decision.decision == Decision.DENY


@pytest.mark.asyncio
async def test_auto_mode_blocks_high_risk_tool_even_if_read_kind():
    """即使 kind=READ，工具在白名单也拒绝。"""
    gate = PermissionGate(mode=PermissionMode.AUTO)
    decision = await gate.check(_req(ActionKind.READ, "exec_shell"))
    assert decision.decision == Decision.DENY


# ── interactive 模式 ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_interactive_mode_safe_read_auto_allows():
    gate = PermissionGate(mode=PermissionMode.INTERACTIVE)
    decision = await gate.check(_req(ActionKind.READ, "calculator"))
    assert decision.decision == Decision.ALLOW


@pytest.mark.asyncio
async def test_interactive_mode_write_asks():
    asked = []

    async def fake_asker(req):
        asked.append(req)
        return PermissionDecision(decision=Decision.ALLOW, reason="user yes")

    gate = PermissionGate(
        mode=PermissionMode.INTERACTIVE,
        interactive_asker=fake_asker,
    )
    decision = await gate.check(_req(ActionKind.WRITE, "file_write"))
    assert decision.decision == Decision.ALLOW
    assert len(asked) == 1
    assert asked[0].tool_name == "file_write"


@pytest.mark.asyncio
async def test_interactive_mode_default_asker_returns_ask():
    """未注入 asker 时，默认返回 ASK（不自动放行）。"""
    gate = PermissionGate(mode=PermissionMode.INTERACTIVE)
    decision = await gate.check(_req(ActionKind.WRITE, "file_write"))
    assert decision.decision == Decision.ASK


# ── custom 模式 ───────────────────────────────────────────────────────────


class AllowAllPolicy:
    """测试用：允许所有动作。"""

    async def decide(self, request):
        return PermissionDecision(decision=Decision.ALLOW, reason="test: allow all")


class DenyAllPolicy:
    """测试用：拒绝所有动作。"""

    async def decide(self, request):
        return PermissionDecision(decision=Decision.DENY, reason="test: deny all")


@pytest.mark.asyncio
async def test_custom_mode_requires_policy():
    gate = PermissionGate(mode=PermissionMode.CUSTOM)
    with pytest.raises(ValueError, match="custom_policy"):
        await gate.check(_req(ActionKind.WRITE, "file_write"))


@pytest.mark.asyncio
async def test_custom_mode_uses_policy():
    gate = PermissionGate(
        mode=PermissionMode.CUSTOM,
        custom_policy=AllowAllPolicy(),
    )
    decision = await gate.check(_req(ActionKind.SEND, "email_send"))
    assert decision.decision == Decision.ALLOW


@pytest.mark.asyncio
async def test_custom_mode_deny_policy():
    gate = PermissionGate(
        mode=PermissionMode.CUSTOM,
        custom_policy=DenyAllPolicy(),
    )
    decision = await gate.check(_req(ActionKind.READ, "calculator"))
    assert decision.decision == Decision.DENY


# ── 动态切换 ──────────────────────────────────────────────────────────────


def test_set_mode_updates_mode():
    gate = PermissionGate(mode=PermissionMode.INTERACTIVE)
    assert gate.mode == PermissionMode.INTERACTIVE
    gate.set_mode(PermissionMode.AUTO)
    assert gate.mode == PermissionMode.AUTO


def test_set_interactive_asker():
    gate = PermissionGate(mode=PermissionMode.INTERACTIVE)
    called = []

    async def my_asker(req):
        called.append(req)
        return PermissionDecision(decision=Decision.ALLOW)

    gate.set_interactive_asker(my_asker)

    import asyncio

    asyncio.run(gate.check(_req(ActionKind.WRITE, "file_write")))
    assert len(called) == 1
