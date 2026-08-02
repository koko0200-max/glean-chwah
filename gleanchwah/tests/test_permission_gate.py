"""permission_gate — 三态权限审批决策器测试.

对标OpenWork「权限审批弹窗」核心能力。
"""
from __future__ import annotations

import json

import pytest

from gleanchwah.skills.builtin.permission_gate import (
    PermissionAction,
    PermissionGate,
    RiskLevel,
    execute,
    skill_meta,
)

# ── 接口契约 ────────────────────────────────────────────────────────────────


class TestSkillInterface:
    def test_skill_meta(self):
        meta = skill_meta
        assert meta["name"] == "permission_gate"
        assert meta["category"] == "security"
        assert meta["version"] == "0.1.0"

    def test_execute_async(self):
        import inspect

        assert inspect.iscoroutinefunction(execute)


# ── RiskLevel / PermissionAction ─────────────────────────────────────────────


class TestEnums:
    def test_risk_levels(self):
        assert RiskLevel.LOW.value == "low"
        assert RiskLevel.MEDIUM.value == "medium"
        assert RiskLevel.HIGH.value == "high"
        assert RiskLevel.CRITICAL.value == "critical"

    def test_permission_actions(self):
        assert PermissionAction.ALLOW_ONCE.value == "allow_once"
        assert PermissionAction.ALWAYS_ALLOW.value == "always_allow"
        assert PermissionAction.DENY.value == "deny"


# ── 默认规则 ────────────────────────────────────────────────────────────────


class TestDefaultRules:
    def test_default_rules_installed(self):
        gate = PermissionGate()
        rules = gate.list_rules()
        assert len(rules) >= 4
        patterns = {r.pattern for r in rules}
        assert "read:*" in patterns
        assert "rm:*" in patterns

    def test_read_pattern_matches(self):
        gate = PermissionGate()
        decision = gate.ask("read:file.txt", risk_level="low")
        assert decision.action == PermissionAction.ALLOW_ONCE
        assert decision.decided_by == "auto"

    def test_rm_pattern_denies(self):
        gate = PermissionGate()
        decision = gate.ask("rm:important.txt", risk_level="high")
        assert decision.action == PermissionAction.DENY

    def test_format_denies(self):
        gate = PermissionGate()
        decision = gate.ask("format:disk1", risk_level="critical")
        assert decision.action == PermissionAction.DENY


# ── ask / 决策 ──────────────────────────────────────────────────────────────


class TestAsk:
    def test_low_risk_auto_allowed(self):
        gate = PermissionGate()
        decision = gate.ask("fetch:webpage", risk_level="low")
        assert decision.action == PermissionAction.ALLOW_ONCE

    def test_medium_risk_pending(self):
        gate = PermissionGate()
        decision = gate.ask("deploy:staging", risk_level="medium")
        assert decision.decided_by == "pending"
        assert decision.action == PermissionAction.DENY  # fail-safe

    def test_high_risk_pending(self):
        gate = PermissionGate()
        decision = gate.ask("deploy:prod", risk_level="high")
        assert decision.decided_by == "pending"

    def test_risk_string_converted(self):
        gate = PermissionGate()
        decision = gate.ask("x:y", risk_level="high")
        assert isinstance(decision.action, PermissionAction)

    def test_pending_added_to_list(self):
        gate = PermissionGate()
        decision = gate.ask("deploy:prod", risk_level="high")
        assert len(gate.list_pending()) == 1
        assert gate.get_pending(decision.request_id) is not None

    def test_auto_decide_forces_decision(self):
        gate = PermissionGate()
        decision = gate.ask("deploy:prod", risk_level="high", auto_decide=True)
        assert decision.decided_by == "auto"
        assert decision.action == PermissionAction.ALLOW_ONCE  # 默认放行


# ── decide() ───────────────────────────────────────────────────────────────


class TestDecide:
    def test_decide_allow_once(self):
        gate = PermissionGate()
        d = gate.ask("deploy:prod", risk_level="high")
        decision = gate.decide(d.request_id, PermissionAction.ALLOW_ONCE)
        assert decision is not None
        assert decision.action == PermissionAction.ALLOW_ONCE
        assert decision.decided_by == "user"

    def test_decide_deny(self):
        gate = PermissionGate()
        d = gate.ask("deploy:prod", risk_level="high")
        decision = gate.decide(d.request_id, PermissionAction.DENY, reason="too risky")
        assert decision.action == PermissionAction.DENY
        assert decision.reason == "too risky"

    def test_decide_always_allow_creates_rule(self):
        gate = PermissionGate()
        d = gate.ask("deploy:prod", risk_level="high")
        rules_before = len(gate.list_rules())
        decision = gate.decide(
            d.request_id, PermissionAction.ALWAYS_ALLOW, reason="approved"
        )
        rules_after = len(gate.list_rules())
        # ALWAYS_ALLOW 自动写入规则
        assert rules_after == rules_before + 1
        assert decision.rule_matched != ""

    def test_decide_unknown_request_returns_none(self):
        gate = PermissionGate()
        decision = gate.decide("nonexistent-id", PermissionAction.ALLOW_ONCE)
        assert decision is None


# ── 规则管理 ────────────────────────────────────────────────────────────────


class TestRuleManagement:
    def test_add_rule_returns_id(self):
        gate = PermissionGate()
        rid = gate.add_rule("test:*", PermissionAction.ALLOW_ONCE, "test rule")
        assert rid.startswith("rule-")
        assert len(gate.list_rules()) >= 5

    def test_remove_rule(self):
        gate = PermissionGate()
        rid = gate.add_rule("test:*", PermissionAction.ALLOW_ONCE, "test rule")
        assert gate.remove_rule(rid) is True
        assert gate.remove_rule(rid) is False  # 二次删除返回False

    def test_wildcard_pattern_matching(self):
        gate = PermissionGate()
        gate.add_rule("custom:*", PermissionAction.DENY, "deny custom")
        d = gate.ask("custom:anything", risk_level="medium")
        assert d.action == PermissionAction.DENY
        d2 = gate.ask("other:thing", risk_level="medium")
        assert d2.decided_by == "pending"  # 未命中


# ── 审计日志 ────────────────────────────────────────────────────────────────


class TestAuditLog:
    def test_audit_log_records_decisions(self):
        gate = PermissionGate()
        gate.ask("read:file", risk_level="low")
        log = gate.get_audit_log()
        assert len(log) == 1
        assert log[0]["action_name"] == "read:file"
        assert log[0]["decision"] == "allow_once"

    def test_audit_log_limit(self):
        gate = PermissionGate()
        for i in range(10):
            gate.ask(f"read:file{i}", risk_level="low")
        log = gate.get_audit_log(limit=5)
        assert len(log) == 5


# ── 渲染 ────────────────────────────────────────────────────────────────────


class TestRendering:
    def test_render_decision(self):
        gate = PermissionGate()
        d = gate.ask("read:file", risk_level="low")
        req = gate.get_pending(d.request_id)
        out = gate.render_decision(d, req)
        assert "allow_once" in out or "Permission Decision" in out

    def test_render_pending_empty(self):
        gate = PermissionGate()
        assert "无待审批" in gate.render_pending()

    def test_render_pending_shows_requests(self):
        gate = PermissionGate()
        gate.ask("deploy:prod", risk_level="high", description="生产部署")
        out = gate.render_pending()
        assert "deploy:prod" in out


# ── execute() 端到端 ─────────────────────────────────────────────────────────


class TestExecute:
    @pytest.mark.asyncio
    async def test_ask_action(self):
        result = await execute(
            {
                "action": "ask",
                "action_name": "read:config.json",
                "risk_level": "low",
            },
            {},
        )
        data = json.loads(result)
        assert data["decision"] == "allow_once"
        assert "request_id" in data

    @pytest.mark.asyncio
    async def test_full_flow_with_decide(self):
        context: dict = {}
        # ask
        ask_result = json.loads(
            await execute(
                {
                    "action": "ask",
                    "action_name": "deploy:prod",
                    "risk_level": "high",
                    "description": "production deploy",
                },
                context,
            )
        )
        req_id = ask_result["request_id"]
        assert ask_result["decided_by"] == "pending"

        # decide
        decide_result = json.loads(
            await execute(
                {
                    "action": "decide",
                    "request_id": req_id,
                    "decision": "always_allow",
                    "reason": "ok",
                },
                context,
            )
        )
        assert decide_result["decision"] == "always_allow"
        assert decide_result["rule_matched"] != ""

    @pytest.mark.asyncio
    async def test_list_pending(self):
        context: dict = {}
        await execute({"action": "ask", "action_name": "x", "risk_level": "high"}, context)
        await execute({"action": "ask", "action_name": "y", "risk_level": "high"}, context)
        result = await execute({"action": "list_pending"}, context)
        data = json.loads(result)
        assert len(data["pending"]) == 2

    @pytest.mark.asyncio
    async def test_list_rules(self):
        result = await execute({"action": "list_rules"}, {})
        data = json.loads(result)
        assert len(data["rules"]) >= 4  # 默认规则

    @pytest.mark.asyncio
    async def test_get_audit_log(self):
        context: dict = {}
        await execute({"action": "ask", "action_name": "read:x", "risk_level": "low"}, context)
        result = await execute({"action": "get_audit_log", "limit": 10}, context)
        data = json.loads(result)
        assert len(data["audit_log"]) == 1

    @pytest.mark.asyncio
    async def test_add_and_remove_rule(self):
        context: dict = {}
        add_result = json.loads(
            await execute(
                {
                    "action": "add_rule",
                    "pattern": "test:*",
                    "decision": "deny",
                    "reason": "test",
                },
                context,
            )
        )
        rid = add_result["rule_id"]
        remove_result = json.loads(
            await execute({"action": "remove_rule", "rule_id": rid}, context)
        )
        assert remove_result["removed"] is True

    @pytest.mark.asyncio
    async def test_unknown_action(self):
        result = await execute({"action": "unknown"}, {})
        assert "error" in json.loads(result)

    @pytest.mark.asyncio
    async def test_decide_unknown_request(self):
        result = await execute(
            {"action": "decide", "request_id": "nope", "decision": "allow_once"},
            {},
        )
        assert "error" in json.loads(result)