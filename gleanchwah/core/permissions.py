"""Permission Gate — plan / interactive / auto / custom 四模式审批门控.

借鉴 OpenWorker (Andrew Ng) 的权限模型与 OpenHuman 的一键隐私模式：

  - plan:        Agent 只生成执行计划，阻断一切写入/外发动作
  - interactive: 遇到高风险动作（写文件/发消息/改日历/跑命令）询问用户
  - auto:        低风险自动放行，高风险自动拒绝
  - custom:      通过 PermissionPolicy 接口自定义规则

Action 分类::

    READ    文件读、网络读、查询           → 默认安全
    WRITE   文件写、邮件草稿、日历建议    → 需要审批（auto 模式也拒绝）
    SEND    发送邮件/消息/执行命令         → 必须审批（任何模式下确认）
    EXEC    启动进程、修改系统             → 必须审批 + 安全白名单
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

logger = logging.getLogger(__name__)


class ActionKind(StrEnum):
    READ = "read"
    WRITE = "write"
    SEND = "send"
    EXEC = "exec"


class PermissionMode(StrEnum):
    PLAN = "plan"
    INTERACTIVE = "interactive"
    AUTO = "auto"
    CUSTOM = "custom"


class Decision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    ASK = "ask"


@dataclass
class ActionRequest:
    """一个待执行动作的描述。"""

    kind: ActionKind
    tool_name: str
    description: str
    args: dict = field(default_factory=dict)

    # 风险评估字段（可选，外部可补充）
    requires_network: bool = False
    modifies_filesystem: bool = False
    modifies_external_system: bool = False


@dataclass
class PermissionDecision:
    """审批结果。"""

    decision: Decision
    reason: str = ""
    modified_args: dict | None = None  # 用户/策略可修改参数后再执行


class PermissionPolicy(Protocol):
    """自定义策略接口（mode=custom 时使用）。"""

    async def decide(self, request: ActionRequest) -> PermissionDecision: ...


# ── 默认安全/高风险白名单 ──────────────────────────────────────────────────

# 默认安全动作（auto / interactive 模式下自动放行）
SAFE_ACTIONS_READONLY = frozenset(
    {
        "calculator",
        "weather",
        "translate",
        "web_search",
        "db_query",
        "regex_tool",
        "data_table",
        "log_analyzer",
        "system_info",
        "file_read",
    }
)

# 高风险动作（即使 auto 模式也要询问）
HIGH_RISK_ACTIONS = frozenset(
    {
        "file_write",
        "file_delete",
        "email_send",
        "calendar_modify",
        "code_execution",
        "exec_shell",
        "network_diag",
        "system_modify",
    }
)


# ── 内置决策器 ────────────────────────────────────────────────────────────


async def _plan_decide(request: ActionRequest) -> PermissionDecision:
    """plan 模式：只允许 READ。"""
    if request.kind == ActionKind.READ:
        return PermissionDecision(decision=Decision.ALLOW, reason="plan mode: read")
    return PermissionDecision(
        decision=Decision.DENY,
        reason=f"plan mode blocks {request.kind.value}:{request.tool_name}",
    )


async def _auto_decide(request: ActionRequest) -> PermissionDecision:
    """auto 模式：低风险放行，高风险拒绝。"""
    if request.tool_name in HIGH_RISK_ACTIONS or request.kind in (ActionKind.SEND, ActionKind.EXEC):
        return PermissionDecision(
            decision=Decision.DENY,
            reason=f"auto mode rejects high-risk {request.tool_name}",
        )
    return PermissionDecision(decision=Decision.ALLOW, reason="auto mode: safe action")


async def _interactive_default_asker(request: ActionRequest) -> PermissionDecision:
    """默认 interactive 询问器：日志记录 + 返回 ASK。

    生产环境应注入 UI 层的 asker（Electron 审批卡片 / Web 模态框）。
    """
    logger.warning(
        "PERMISSION ASK: [%s] %s — %s | args=%s",
        request.kind.value,
        request.tool_name,
        request.description,
        request.args,
    )
    return PermissionDecision(
        decision=Decision.ASK,
        reason="interactive mode: awaiting user decision",
    )


# ── PermissionGate 主类 ──────────────────────────────────────────────────


class PermissionGate:
    """统一的权限门控。

    Usage::

        gate = PermissionGate(mode=PermissionMode.INTERACTIVE)

        async def my_tool(action_request):
            decision = await gate.check(action_request)
            if decision.decision == Decision.ALLOW:
                # 执行
                ...
            elif decision.decision == Decision.ASK:
                # 等待 UI 用户确认（inject interactive_asker 接入 Electron）
                ...
            else:  # DENY
                raise PermissionError(decision.reason)

    Args:
        mode: 当前模式（plan/interactive/auto/custom）。
        custom_policy: 自定义策略实例（mode=custom 时必填）。
        interactive_asker: 注入 UI 询问器（生产环境）。
    """

    def __init__(
        self,
        mode: PermissionMode = PermissionMode.INTERACTIVE,
        custom_policy: PermissionPolicy | None = None,
        interactive_asker: Callable[[ActionRequest], Awaitable[PermissionDecision]] | None = None,
    ):
        self.mode = mode
        self.custom_policy = custom_policy
        self._interactive_asker = interactive_asker or _interactive_default_asker

    async def check(self, request: ActionRequest) -> PermissionDecision:
        """检查一个动作是否允许执行。"""
        if self.mode == PermissionMode.PLAN:
            return await _plan_decide(request)
        if self.mode == PermissionMode.AUTO:
            return await _auto_decide(request)
        if self.mode == PermissionMode.CUSTOM:
            if self.custom_policy is None:
                raise ValueError("CUSTOM mode requires custom_policy")
            return await self.custom_policy.decide(request)

        # INTERACTIVE
        if request.kind == ActionKind.READ and request.tool_name in SAFE_ACTIONS_READONLY:
            return PermissionDecision(decision=Decision.ALLOW, reason="safe read action")
        return await self._interactive_asker(request)

    def set_mode(self, mode: PermissionMode) -> None:
        """动态切换模式（用于 UI 切换）。"""
        logger.info("Permission mode: %s → %s", self.mode.value, mode.value)
        self.mode = mode

    def set_interactive_asker(
        self,
        asker: Callable[[ActionRequest], Awaitable[PermissionDecision]],
    ) -> None:
        """注入 UI 询问器（Electron 审批卡片等）。"""
        self._interactive_asker = asker
