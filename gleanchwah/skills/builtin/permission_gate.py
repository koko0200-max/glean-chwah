"""permission_gate — 三态权限审批决策器.

对标OpenWork「权限审批弹窗」核心能力：
敏感操作前提供三选项决策 - 允许一次 / 始终允许 / 拒绝。

核心特性:
1. 三态决策: ALLOW_ONCE / ALWAYS_ALLOW / DENY
2. 风险评估: low / medium / high / critical
3. 规则引擎: 基于规则的自动决策（节省审批时间）
4. 历史记录: 完整审计日志，便于追溯
5. 默认安全: 未明确允许的操作需要审批

工作流程:
1. 调用 ask(action, resource, risk_level, description) 提出审批请求
2. 规则引擎先尝试自动决策
3. 无法自动决策时返回待审批状态, 由用户/策略选择
4. 决策结果记录到 audit_log

Usage::

    gate = PermissionGate()
    decision = gate.ask("deploy-prod", risk="high", description="生产部署")
    # decision.action = ALLOW_ONCE / ALWAYS_ALLOW / DENY
    print(gate.render_decision(decision))
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)


class PermissionAction(StrEnum):
    """三态权限决策."""

    ALLOW_ONCE = "allow_once"  # 仅本次允许
    ALWAYS_ALLOW = "always_allow"  # 始终允许（写入规则）
    DENY = "deny"  # 拒绝


class RiskLevel(StrEnum):
    """风险等级."""

    LOW = "low"  # 低风险 (读文件、查询)
    MEDIUM = "medium"  # 中风险 (写文件、网络调用)
    HIGH = "high"  # 高风险 (命令执行、生产部署)
    CRITICAL = "critical"  # 极高风险 (rm -rf /, 凭证外泄)


@dataclass
class PermissionRequest:
    """一次权限审批请求."""

    id: str
    action_name: str  # e.g. "deploy-prod"
    resource: str = ""  # e.g. "production cluster"
    risk_level: RiskLevel = RiskLevel.MEDIUM
    description: str = ""
    requester: str = "agent"
    timestamp: str = ""
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class PermissionDecision:
    """权限决策结果."""

    request_id: str
    action: PermissionAction
    decided_by: str  # "auto" / "user" / "policy"
    reason: str = ""
    decided_at: str = ""
    rule_matched: str = ""  # 命中的规则ID（自动决策时）


@dataclass
class PermissionRule:
    """自动决策规则."""

    id: str
    pattern: str  # 操作的 glob 模式 (e.g. "read:*", "write:/tmp/*")
    action: PermissionAction
    reason: str = ""
    created_at: str = ""
    hit_count: int = 0


class PermissionGate:
    """三态权限审批决策器.

    工作机制:
    1. 每次 ask() 先查询规则引擎
    2. 规则命中则直接返回决策（无需审批）
    3. 规则未命中则返回 PENDING，调用者决定
    4. 用户选择 ALWAYS_ALLOW 时写入规则，下次自动放行
    """

    def __init__(self) -> None:
        self._rules: dict[str, PermissionRule] = {}
        self._audit_log: list[dict[str, Any]] = []
        self._pending: dict[str, PermissionRequest] = {}
        # 默认内置安全规则
        self._install_default_rules()

    def _install_default_rules(self) -> None:
        """安装默认安全规则."""
        self.add_rule("read:*", PermissionAction.ALLOW_ONCE, "读操作默认允许")
        self.add_rule("query:*", PermissionAction.ALLOW_ONCE, "查询操作默认允许")
        self.add_rule("rm:*", PermissionAction.DENY, "删除操作默认拒绝")
        self.add_rule("rm -rf /*", PermissionAction.DENY, "递归删除根目录默认拒绝")
        self.add_rule("format:*", PermissionAction.DENY, "格式化操作默认拒绝")

    # ── 规则管理 ──────────────────────────────────────────────────────

    def add_rule(
        self, pattern: str, action: PermissionAction, reason: str = ""
    ) -> str:
        rule_id = f"rule-{uuid.uuid4().hex[:8]}"
        self._rules[rule_id] = PermissionRule(
            id=rule_id,
            pattern=pattern,
            action=action,
            reason=reason,
            created_at=datetime.now().isoformat(),
        )
        return rule_id

    def remove_rule(self, rule_id: str) -> bool:
        if rule_id in self._rules:
            del self._rules[rule_id]
            return True
        return False

    def list_rules(self) -> list[PermissionRule]:
        return list(self._rules.values())

    def _match_rule(self, action_name: str) -> tuple[PermissionRule | None, str]:
        """匹配规则: glob pattern 匹配 (支持 * 通配符)."""
        import fnmatch

        for rule in self._rules.values():
            if fnmatch.fnmatch(action_name.lower(), rule.pattern.lower()):
                return rule, rule.id
        return None, ""

    # ── 决策核心 ──────────────────────────────────────────────────────

    def ask(
        self,
        action_name: str,
        resource: str = "",
        risk_level: RiskLevel | str = RiskLevel.MEDIUM,
        description: str = "",
        requester: str = "agent",
        context: dict[str, Any] | None = None,
        auto_decide: bool = False,
    ) -> PermissionDecision:
        """请求权限审批.

        Args:
            action_name: 操作名称（如 "deploy-prod", "rm:file.txt"）
            resource: 资源标识
            risk_level: 风险等级
            description: 操作描述
            requester: 请求方
            context: 上下文
            auto_decide: True=强制自动决策（不返回PENDING）

        Returns:
            PermissionDecision - 已决策的决策结果
        """
        if isinstance(risk_level, str):
            risk_level = RiskLevel(risk_level)

        req = PermissionRequest(
            id=f"req-{uuid.uuid4().hex[:8]}",
            action_name=action_name,
            resource=resource,
            risk_level=risk_level,
            description=description,
            requester=requester,
            timestamp=datetime.now().isoformat(),
            context=context or {},
        )

        # 1. 查询规则引擎
        rule, rule_id = self._match_rule(action_name)
        if rule:
            rule.hit_count += 1
            decision = PermissionDecision(
                request_id=req.id,
                action=rule.action,
                decided_by="auto",
                reason=rule.reason,
                decided_at=datetime.now().isoformat(),
                rule_matched=rule_id,
            )
        elif auto_decide or risk_level == RiskLevel.LOW:
            # 低风险自动放行
            decision = PermissionDecision(
                request_id=req.id,
                action=PermissionAction.ALLOW_ONCE,
                decided_by="auto",
                reason="低风险操作默认放行",
                decided_at=datetime.now().isoformat(),
            )
        else:
            # 无法自动决策 - 加入pending
            self._pending[req.id] = req
            decision = PermissionDecision(
                request_id=req.id,
                action=PermissionAction.DENY,  # 默认拒绝（fail-safe）
                decided_by="pending",
                reason="需要用户审批",
                decided_at=datetime.now().isoformat(),
            )

        self._audit(req, decision)
        return decision

    def decide(
        self, request_id: str, action: PermissionAction, decided_by: str = "user", reason: str = ""
    ) -> PermissionDecision | None:
        """处理用户的审批决策."""
        req = self._pending.pop(request_id, None)
        if not req:
            return None

        decision = PermissionDecision(
            request_id=request_id,
            action=action,
            decided_by=decided_by,
            reason=reason,
            decided_at=datetime.now().isoformat(),
        )

        # 如果是 ALWAYS_ALLOW, 自动写入规则
        if action == PermissionAction.ALWAYS_ALLOW:
            rule_id = self.add_rule(
                f"{req.action_name.split(':')[0]}:*",
                PermissionAction.ALLOW_ONCE,
                reason=f"用户授权: {req.description}",
            )
            decision.rule_matched = rule_id

        self._audit(req, decision)
        return decision

    def get_pending(self, request_id: str) -> PermissionRequest | None:
        return self._pending.get(request_id)

    def list_pending(self) -> list[PermissionRequest]:
        return list(self._pending.values())

    def _audit(self, req: PermissionRequest, decision: PermissionDecision) -> None:
        """写入审计日志."""
        entry = {
            "request_id": req.id,
            "action_name": req.action_name,
            "resource": req.resource,
            "risk_level": req.risk_level.value,
            "description": req.description,
            "requester": req.requester,
            "timestamp": req.timestamp,
            "decision": decision.action.value,
            "decided_by": decision.decided_by,
            "reason": decision.reason,
            "rule_matched": decision.rule_matched,
        }
        self._audit_log.append(entry)

    def get_audit_log(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._audit_log[-limit:]

    # ── 渲染 ──────────────────────────────────────────────────────────

    def render_decision(self, decision: PermissionDecision, request: PermissionRequest | None = None) -> str:
        """终端文本渲染决策."""
        icons = {
            PermissionAction.ALLOW_ONCE: "✓",
            PermissionAction.ALWAYS_ALLOW: "✓✓",
            PermissionAction.DENY: "✗",
        }
        colors = {
            PermissionAction.ALLOW_ONCE: "\033[32m",  # green
            PermissionAction.ALWAYS_ALLOW: "\033[34m",  # blue
            PermissionAction.DENY: "\033[31m",  # red
        }
        reset = "\033[0m"
        icon = icons.get(decision.action, "?")
        color = colors.get(decision.action, "")

        lines = [
            f"{color}╔═══════════════════════════════════════╗{reset}",
            f"{color}║  Permission Decision: {icon} {decision.action.value:14s} ║{reset}",
            f"{color}╠═══════════════════════════════════════╣{reset}",
        ]
        if request:
            lines.append(f"║  Action: {request.action_name[:30]:30s} ║")
            lines.append(f"║  Resource: {request.resource[:28]:28s} ║")
            lines.append(f"║  Risk: {request.risk_level.value:33s} ║")
            lines.append(f"║  Desc: {request.description[:31]:31s} ║")
        lines.append(f"║  Decided by: {decision.decided_by:25s} ║")
        if decision.reason:
            lines.append(f"║  Reason: {decision.reason[:30]:30s} ║")
        lines.append(f"{color}╚═══════════════════════════════════════╝{reset}")
        return "\n".join(lines)

    def render_pending(self) -> str:
        """渲染所有待审批请求."""
        if not self._pending:
            return "✓ 无待审批请求"
        lines = [f"⏳ 待审批请求 ({len(self._pending)}):"]
        for req in self._pending.values():
            lines.append(f"  [{req.id}] {req.action_name} (risk={req.risk_level.value})")
            if req.description:
                lines.append(f"    {req.description}")
        return "\n".join(lines)


# ── Skill Meta ────────────────────────────────────────────────────────────


skill_meta = {
    "name": "permission_gate",
    "description": "三态权限审批决策器：对标OpenWork「权限审批弹窗」。敏感操作前提供三选项决策（允许一次/始终允许/拒绝），内置规则引擎与审计日志，默认安全（fail-safe deny）。",
    "category": "security",
    "version": "0.1.0",
}


async def execute(args: dict, context: dict) -> str:
    """运行权限审批Skill.

    Args:
        args: {action: ask|decide|list_pending|list_rules|get_audit_log, ...}
        context: Skill context.
    """
    gate: PermissionGate | None = context.get("permission_gate")
    if gate is None:
        gate = PermissionGate()
        context["permission_gate"] = gate

    action = args.get("action", "ask")

    if action == "ask":
        decision = gate.ask(
            args.get("action_name", ""),
            args.get("resource", ""),
            args.get("risk_level", "medium"),
            args.get("description", ""),
            args.get("requester", "agent"),
            args.get("context"),
        )
        return json.dumps(
            {
                "request_id": decision.request_id,
                "decision": decision.action.value,
                "decided_by": decision.decided_by,
                "reason": decision.reason,
                "rule_matched": decision.rule_matched,
            },
            ensure_ascii=False,
        )

    if action == "decide":
        decision = gate.decide(
            args["request_id"],
            PermissionAction(args["decision"]),
            args.get("decided_by", "user"),
            args.get("reason", ""),
        )
        if decision is None:
            return json.dumps({"error": "request not found"})
        return json.dumps(
            {
                "decision": decision.action.value,
                "decided_by": decision.decided_by,
                "rule_matched": decision.rule_matched,
            },
            ensure_ascii=False,
        )

    if action == "list_pending":
        pending = [
            {
                "request_id": req.id,
                "action_name": req.action_name,
                "risk_level": req.risk_level.value,
                "description": req.description,
            }
            for req in gate.list_pending()
        ]
        return json.dumps({"pending": pending}, ensure_ascii=False)

    if action == "list_rules":
        rules = [
            {
                "id": r.id,
                "pattern": r.pattern,
                "action": r.action.value,
                "reason": r.reason,
                "hit_count": r.hit_count,
            }
            for r in gate.list_rules()
        ]
        return json.dumps({"rules": rules}, ensure_ascii=False)

    if action == "get_audit_log":
        log = gate.get_audit_log(args.get("limit", 100))
        return json.dumps({"audit_log": log}, ensure_ascii=False)

    if action == "add_rule":
        rule_id = gate.add_rule(
            args["pattern"],
            PermissionAction(args.get("rule_action", "allow_once")),
            args.get("reason", ""),
        )
        return json.dumps({"rule_id": rule_id})

    if action == "remove_rule":
        removed = gate.remove_rule(args["rule_id"])
        return json.dumps({"removed": removed})

    return json.dumps({"error": f"Unknown action: {action}"})