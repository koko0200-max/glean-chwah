"""ApprovalVisualizer — B15 审批可视化。

借鉴 LangGraph Studio 的审批流可视化：
将 Agent 的审批流程可视化为结构化数据，支持终端渲染和 Web 渲染。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class ApprovalStatus(Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    ESCALATED = "escalated"


@dataclass
class ApprovalRequest:
    """一个审批请求。"""

    id: str
    title: str
    description: str = ""
    status: ApprovalStatus = ApprovalStatus.PENDING
    requested_by: str = ""
    requested_at: datetime = field(default_factory=datetime.now)
    reviewed_by: str = ""
    reviewed_at: datetime | None = None
    risk_level: str = "medium"  # low / medium / high / critical
    metadata: dict[str, Any] = field(default_factory=dict)


class ApprovalVisualizer:
    """审批可视化器。

    Usage::

        viz = ApprovalVisualizer()
        req = viz.create_request("deploy-prod", "Deploy to production", risk_level="high")
        viz.approve(req.id, reviewer="admin")
        print(viz.render_terminal(req.id))
    """

    def __init__(self) -> None:
        self._requests: dict[str, ApprovalRequest] = {}

    def create_request(
        self,
        id: str,
        title: str,
        description: str = "",
        requested_by: str = "",
        risk_level: str = "medium",
        metadata: dict[str, Any] | None = None,
    ) -> ApprovalRequest:
        req = ApprovalRequest(
            id=id,
            title=title,
            description=description,
            requested_by=requested_by,
            risk_level=risk_level,
            metadata=metadata or {},
        )
        self._requests[id] = req
        return req

    def approve(self, id: str, reviewer: str = "") -> bool:
        req = self._requests.get(id)
        if not req or req.status != ApprovalStatus.PENDING:
            return False
        req.status = ApprovalStatus.APPROVED
        req.reviewed_by = reviewer
        req.reviewed_at = datetime.now()
        return True

    def reject(self, id: str, reviewer: str = "") -> bool:
        req = self._requests.get(id)
        if not req or req.status != ApprovalStatus.PENDING:
            return False
        req.status = ApprovalStatus.REJECTED
        req.reviewed_by = reviewer
        req.reviewed_at = datetime.now()
        return True

    def escalate(self, id: str) -> bool:
        req = self._requests.get(id)
        if not req:
            return False
        req.status = ApprovalStatus.ESCALATED
        return True

    def get_request(self, id: str) -> ApprovalRequest | None:
        return self._requests.get(id)

    def list_pending(self) -> list[ApprovalRequest]:
        return [r for r in self._requests.values() if r.status == ApprovalStatus.PENDING]

    def list_all(self) -> list[ApprovalRequest]:
        return list(self._requests.values())

    def render_terminal(self, id: str) -> str:
        """终端渲染单个审批请求。"""
        req = self._requests.get(id)
        if not req:
            return f"[ERROR] Request {id} not found"
        status_icons = {
            ApprovalStatus.PENDING: "[PENDING]",
            ApprovalStatus.APPROVED: "[APPROVED]",
            ApprovalStatus.REJECTED: "[REJECTED]",
            ApprovalStatus.ESCALATED: "[ESCALATED]",
        }
        risk_icons = {"low": "(LOW)", "medium": "(MED)", "high": "(HIGH)", "critical": "(CRIT)"}
        lines = [
            f"{'=' * 60}",
            f"  {status_icons[req.status]} {req.title} {risk_icons.get(req.risk_level, '')}",
            f"  ID: {req.id}",
            f"  Requested by: {req.requested_by} at {req.requested_at:%Y-%m-%d %H:%M}",
        ]
        if req.description:
            lines.append(f"  Description: {req.description}")
        if req.reviewed_by:
            reviewed_at = req.reviewed_at or datetime.now()
            lines.append(f"  Reviewed by: {req.reviewed_by} at {reviewed_at:%Y-%m-%d %H:%M}")
        lines.append(f"{'=' * 60}")
        return "\n".join(lines)

    def render_summary_table(self) -> str:
        """渲染所有审批请求的汇总表。"""
        if not self._requests:
            return "No approval requests."
        lines = [
            f"{'ID':<20} {'Title':<30} {'Status':<10} {'Risk':<8}",
            f"{'-' * 20} {'-' * 30} {'-' * 10} {'-' * 8}",
        ]
        for req in self._requests.values():
            lines.append(
                f"{req.id:<20} {req.title[:30]:<30} {req.status.value:<10} {req.risk_level:<8}",
            )
        return "\n".join(lines)

    def to_dict(self, id: str) -> dict[str, Any] | None:
        """序列化为 dict（供 Web UI 使用）。"""
        req = self._requests.get(id)
        if not req:
            return None
        return {
            "id": req.id,
            "title": req.title,
            "description": req.description,
            "status": req.status.value,
            "requested_by": req.requested_by,
            "requested_at": req.requested_at.isoformat(),
            "reviewed_by": req.reviewed_by,
            "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
            "risk_level": req.risk_level,
            "metadata": req.metadata,
        }


__all__ = ["ApprovalStatus", "ApprovalRequest", "ApprovalVisualizer"]
