"""execution_timeline — 可视化执行时间轴.

对标OpenWork「可视化执行时间轴」核心能力：
将 Agent 的每一步规划、工具调用、API 调用、文件修改、命令执行、审批
和结果，实时记录为时间轴事件，并支持终端/SVG/JSON 三种渲染。

核心特性:
1. 事件驱动：每个事件包含 id/timestamp/type/status/duration/correlation_id
2. 树形关联：父子事件组成执行树 (parent_event_id)
3. 多格式渲染：terminal / svg / json
4. 完整可溯源：每条事件包含 source、payload、actor

工作流程:
1. Agent 开始任务时调用 timeline.start_session()
2. 每一步 emit_* (emit_thought / emit_plan / emit_tool_call / emit_command /
   emit_api_call / emit_file_op / emit_approval / emit_result / emit_error)
3. 通过 timeline.render_terminal() / render_svg() / to_json() 渲染
4. session 结束调用 timeline.end_session() 拿到完整 trace 摘要

Usage::

    timeline = ExecutionTimeline()
    sid = timeline.start_session("weekly-report")
    timeline.emit_thought(sid, "分析用户需求")
    timeline.emit_tool_call(sid, "db_query", {"table": "sales"})
    timeline.emit_result(sid, "找到 32 条记录")
    timeline.end_session(sid)
    print(timeline.render_terminal(sid))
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


class EventType(StrEnum):
    """时间轴事件类型."""

    THOUGHT = "thought"  # 思维链
    PLAN = "plan"  # 计划步骤
    TOOL_CALL = "tool_call"  # 工具调用
    COMMAND = "command"  # Shell命令
    API_CALL = "api_call"  # 外部API
    FILE_OP = "file_op"  # 文件操作
    APPROVAL = "approval"  # 权限审批
    RESULT = "result"  # 结果返回
    ERROR = "error"  # 错误
    METRIC = "metric"  # 性能指标


class EventStatus(StrEnum):
    """事件状态."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    DENIED = "denied"  # 审批拒绝


@dataclass
class TimelineEvent:
    """时间轴事件."""

    id: str
    session_id: str
    type: EventType
    title: str
    status: EventStatus = EventStatus.PENDING
    timestamp: str = ""
    duration_ms: float = 0.0
    parent_id: str | None = None
    actor: str = ""  # 谁触发的：agent / user / tool
    payload: dict[str, Any] = field(default_factory=dict)
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "type": self.type.value,
            "title": self.title,
            "status": self.status.value,
            "timestamp": self.timestamp,
            "duration_ms": self.duration_ms,
            "parent_id": self.parent_id,
            "actor": self.actor,
            "payload": self.payload,
            "error": self.error,
        }


@dataclass
class TimelineSession:
    """一个执行session (一次任务的所有事件)."""

    id: str
    name: str
    started_at: str = ""
    ended_at: str = ""
    events: list[TimelineEvent] = field(default_factory=list)
    parent_event_stack: list[str] = field(default_factory=list)  # 嵌套上下文
    total_duration_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "total_duration_ms": self.total_duration_ms,
            "events": [e.to_dict() for e in self.events],
        }


class ExecutionTimeline:
    """可视化执行时间轴管理器.

    记录Agent每一步操作, 输出可视化时间轴.
    """

    def __init__(self, max_events: int = 10000) -> None:
        self._sessions: dict[str, TimelineSession] = {}
        self._max_events = max_events

    # ── Session 生命周期 ──────────────────────────────────────────────

    def start_session(self, name: str, session_id: str | None = None) -> str:
        """启动一个session, 返回 session_id."""
        sid = session_id or f"sess-{uuid.uuid4().hex[:8]}"
        self._sessions[sid] = TimelineSession(
            id=sid,
            name=name,
            started_at=datetime.now().isoformat(),
        )
        logger.info("Timeline session started: %s (%s)", sid, name)
        return sid

    def end_session(self, session_id: str) -> dict[str, Any]:
        """结束session, 返回统计摘要."""
        session = self._sessions.get(session_id)
        if not session:
            return {}
        session.ended_at = datetime.now().isoformat()
        session.total_duration_ms = sum(e.duration_ms for e in session.events)
        summary = {
            "session_id": session_id,
            "name": session.name,
            "event_count": len(session.events),
            "total_duration_ms": session.total_duration_ms,
            "by_status": self._count_by_status(session),
            "by_type": self._count_by_type(session),
            "error_count": sum(1 for e in session.events if e.status == EventStatus.FAILED),
        }
        logger.info("Timeline session ended: %s (%d events)", session_id, len(session.events))
        return summary

    def _count_by_status(self, session: TimelineSession) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in session.events:
            counts[e.status.value] = counts.get(e.status.value, 0) + 1
        return counts

    def _count_by_type(self, session: TimelineSession) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in session.events:
            counts[e.type.value] = counts.get(e.type.value, 0) + 1
        return counts

    # ── Event 发射 API ────────────────────────────────────────────────

    def _emit(
        self,
        session_id: str,
        event_type: EventType,
        title: str,
        payload: dict[str, Any] | None = None,
        actor: str = "agent",
    ) -> str:
        session = self._sessions.get(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        if len(session.events) >= self._max_events:
            logger.warning("Timeline event limit reached: %d", self._max_events)
            return ""

        parent_id = session.parent_event_stack[-1] if session.parent_event_stack else None
        event = TimelineEvent(
            id=f"evt-{uuid.uuid4().hex[:8]}",
            session_id=session_id,
            type=event_type,
            title=title,
            status=EventStatus.RUNNING,
            timestamp=datetime.now().isoformat(),
            actor=actor,
            payload=payload or {},
            parent_id=parent_id,
        )
        session.events.append(event)
        return event.id

    def _complete(
        self,
        session_id: str,
        event_id: str,
        status: EventStatus,
        error: str = "",
        extra_payload: dict[str, Any] | None = None,
    ) -> None:
        session = self._sessions.get(session_id)
        if not session:
            return
        for e in session.events:
            if e.id == event_id:
                start = datetime.fromisoformat(e.timestamp)
                e.duration_ms = (datetime.now() - start).total_seconds() * 1000
                e.status = status
                e.error = error
                if extra_payload:
                    e.payload.update(extra_payload)
                return

    def emit_thought(self, session_id: str, content: str, actor: str = "agent") -> str:
        return self._emit(session_id, EventType.THOUGHT, content, actor=actor)

    def emit_plan(self, session_id: str, plan: list[str], actor: str = "agent") -> str:
        return self._emit(
            session_id, EventType.PLAN, f"Plan: {' → '.join(plan)}", {"steps": plan}, actor=actor
        )

    def emit_tool_call(
        self, session_id: str, tool_name: str, args: dict[str, Any] | None = None
    ) -> str:
        return self._emit(
            session_id,
            EventType.TOOL_CALL,
            f"Tool: {tool_name}",
            {"tool": tool_name, "args": args or {}},
        )

    def emit_command(self, session_id: str, cmd: str, working_dir: str = "") -> str:
        return self._emit(
            session_id,
            EventType.COMMAND,
            f"$ {cmd[:80]}",
            {"command": cmd, "working_dir": working_dir},
            actor="shell",
        )

    def emit_api_call(
        self, session_id: str, endpoint: str, method: str = "GET"
    ) -> str:
        return self._emit(
            session_id,
            EventType.API_CALL,
            f"{method} {endpoint}",
            {"endpoint": endpoint, "method": method},
        )

    def emit_file_op(
        self, session_id: str, path: str, action: str = "read"
    ) -> str:
        return self._emit(
            session_id,
            EventType.FILE_OP,
            f"{action}: {path}",
            {"path": path, "action": action},
        )

    def emit_approval(self, session_id: str, action: str, risk: str = "medium") -> str:
        return self._emit(
            session_id,
            EventType.APPROVAL,
            f"Approval required: {action}",
            {"action": action, "risk": risk},
            actor="user",
        )

    def emit_result(self, session_id: str, summary: str, event_id: str = "") -> None:
        if event_id:
            self._complete(session_id, event_id, EventStatus.SUCCESS, extra_payload={"summary": summary})
        else:
            self._emit(session_id, EventType.RESULT, summary)

    def emit_error(
        self, session_id: str, error: str, event_id: str = ""
    ) -> None:
        if event_id:
            self._complete(session_id, event_id, EventStatus.FAILED, error=error)
        else:
            self._emit(session_id, EventType.ERROR, error)

    def mark_denied(self, session_id: str, event_id: str, reason: str = "") -> None:
        self._complete(session_id, event_id, EventStatus.DENIED, error=reason)

    def enter_context(self, session_id: str, event_id: str) -> None:
        """进入嵌套上下文 (后续事件挂载到该event下)."""
        session = self._sessions.get(session_id)
        if session:
            session.parent_event_stack.append(event_id)

    def exit_context(self, session_id: str) -> None:
        """退出嵌套上下文."""
        session = self._sessions.get(session_id)
        if session and session.parent_event_stack:
            session.parent_event_stack.pop()

    # ── 渲染输出 ──────────────────────────────────────────────────────

    def to_json(self, session_id: str) -> str:
        session = self._sessions.get(session_id)
        if not session:
            return "{}"
        return json.dumps(session.to_dict(), ensure_ascii=False, indent=2)

    def render_terminal(self, session_id: str, max_width: int = 80) -> str:
        """终端文本时间轴."""
        session = self._sessions.get(session_id)
        if not session:
            return ""

        icons = {
            EventType.THOUGHT: "💭",
            EventType.PLAN: "📋",
            EventType.TOOL_CALL: "🔧",
            EventType.COMMAND: "💻",
            EventType.API_CALL: "🌐",
            EventType.FILE_OP: "📁",
            EventType.APPROVAL: "🛡️",
            EventType.RESULT: "✅",
            EventType.ERROR: "❌",
            EventType.METRIC: "📊",
        }
        status_marks = {
            EventStatus.PENDING: "○",
            EventStatus.RUNNING: "◐",
            EventStatus.SUCCESS: "●",
            EventStatus.FAILED: "✗",
            EventStatus.SKIPPED: "⊘",
            EventStatus.DENIED: "⊗",
        }

        lines: list[str] = []
        lines.append(f"═══ Timeline: {session.name} ({session.id}) ═══")
        lines.append(f"  Started: {session.started_at}")
        event_index: dict[str, int] = {e.id: i for i, e in enumerate(session.events)}
        for e in session.events:
            depth = 0
            cur = e.parent_id
            while cur and cur in event_index:
                depth += 1
                cur_parent = session.events[event_index[cur]].parent_id
                if cur_parent == cur:
                    break
                cur = cur_parent
            indent = "  " * depth
            icon = icons.get(e.type, "·")
            mark = status_marks.get(e.status, "·")
            dur = f" ({e.duration_ms:.0f}ms)" if e.duration_ms > 0 else ""
            line = f"{indent}{mark} {icon} {e.title}{dur}"
            if len(line) > max_width:
                line = line[: max_width - 1] + "…"
            lines.append(line)
            if e.error:
                lines.append(f"{indent}    ⚠ {e.error}")

        lines.append("═" * max_width)
        lines.append(
            f"Total: {len(session.events)} events, {session.total_duration_ms:.0f}ms"
        )
        return "\n".join(lines)

    def render_svg(self, session_id: str) -> str:
        """SVG 可视化时间轴 (内嵌可渲染到 Web)."""
        session = self._sessions.get(session_id)
        if not session or not session.events:
            return "<svg/>"

        width = 1000
        row_height = 36
        header_height = 60
        height = header_height + len(session.events) * row_height + 20

        type_colors = {
            EventType.THOUGHT: "#9CA3AF",
            EventType.PLAN: "#3B82F6",
            EventType.TOOL_CALL: "#10B981",
            EventType.COMMAND: "#8B5CF6",
            EventType.API_CALL: "#06B6D4",
            EventType.FILE_OP: "#F59E0B",
            EventType.APPROVAL: "#EF4444",
            EventType.RESULT: "#22C55E",
            EventType.ERROR: "#DC2626",
            EventType.METRIC: "#6366F1",
        }
        status_opacity = {
            EventStatus.PENDING: 0.3,
            EventStatus.RUNNING: 0.7,
            EventStatus.SUCCESS: 1.0,
            EventStatus.FAILED: 1.0,
            EventStatus.SKIPPED: 0.5,
            EventStatus.DENIED: 1.0,
        }

        event_index: dict[str, int] = {e.id: i for i, e in enumerate(session.events)}
        body_parts: list[str] = []
        body_parts.append(
            f'<rect x="0" y="0" width="{width}" height="{height}" fill="#FFFFFF"/>'
        )
        body_parts.append(
            f'<text x="20" y="30" font-family="monospace" font-size="18" '
            f'font-weight="bold" fill="#111827">{session.name}</text>'
        )
        body_parts.append(
            f'<text x="20" y="50" font-family="monospace" font-size="11" '
            f'fill="#6B7280">{session.id} · {len(session.events)} events</text>'
        )

        for i, e in enumerate(session.events):
            y = header_height + i * row_height + row_height // 2
            color = type_colors.get(e.type, "#9CA3AF")
            opacity = status_opacity.get(e.status, 1.0)

            depth = 0
            cur = e.parent_id
            while cur and cur in event_index:
                depth += 1
                next_parent = session.events[event_index[cur]].parent_id
                if next_parent == cur:
                    break
                cur = next_parent

            x_offset = 30 + depth * 20
            body_parts.append(
                f'<circle cx="{x_offset}" cy="{y}" r="6" '
                f'fill="{color}" fill-opacity="{opacity}"/>'
            )
            title_x = x_offset + 16
            title_escaped = (
                e.title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            )[:80]
            body_parts.append(
                f'<text x="{title_x}" y="{y + 4}" font-family="monospace" '
                f'font-size="12" fill="#111827" fill-opacity="{opacity}">'
                f"{title_escaped}</text>"
            )
            if e.duration_ms > 0:
                dur_text = f"{e.duration_ms:.0f}ms"
                body_parts.append(
                    f'<text x="{width - 80}" y="{y + 4}" font-family="monospace" '
                    f'font-size="11" fill="#6B7280" fill-opacity="{opacity}">'
                    f"{dur_text}</text>"
                )

        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
            + "".join(body_parts)
            + "</svg>"
        )

    # ── 查询 ─────────────────────────────────────────────────────────

    def get_session(self, session_id: str) -> TimelineSession | None:
        return self._sessions.get(session_id)

    def list_sessions(self) -> list[TimelineSession]:
        return list(self._sessions.values())

    def clear(self) -> None:
        self._sessions.clear()


# ── Skill Meta ────────────────────────────────────────────────────────────


skill_meta = {
    "name": "execution_timeline",
    "description": "可视化执行时间轴：对标OpenWork「人在回路+可视化审计」。每一步规划/工具调用/命令/API/文件操作/审批/结果，实时记录为时间轴事件，支持terminal/SVG/JSON三格式渲染，完整可溯源。",
    "category": "observability",
    "version": "0.1.0",
}


async def execute(args: dict, context: dict) -> str:
    """运行执行时间轴Skill.

    Args:
        args: {action: start_session|emit_*, session_id, ...}
        context: Skill context.
    """
    action = args.get("action", "start_session")
    timeline: ExecutionTimeline | None = context.get("timeline")
    if timeline is None:
        timeline = ExecutionTimeline()
        context["timeline"] = timeline

    if action == "start_session":
        sid = timeline.start_session(args.get("name", "task"))
        return json.dumps({"session_id": sid})
    if action == "emit_thought":
        eid = timeline.emit_thought(args["session_id"], args.get("content", ""))
        return json.dumps({"event_id": eid})
    if action == "emit_tool_call":
        eid = timeline.emit_tool_call(
            args["session_id"], args["tool_name"], args.get("args")
        )
        return json.dumps({"event_id": eid})
    if action == "emit_result":
        timeline.emit_result(args["session_id"], args.get("summary", ""), args.get("event_id", ""))
        return json.dumps({"status": "ok"})
    if action == "emit_error":
        timeline.emit_error(args["session_id"], args.get("error", ""), args.get("event_id", ""))
        return json.dumps({"status": "ok"})
    if action == "end_session":
        summary = timeline.end_session(args["session_id"])
        return json.dumps(summary, ensure_ascii=False)
    if action == "render_terminal":
        return timeline.render_terminal(args["session_id"])
    if action == "render_svg":
        return timeline.render_svg(args["session_id"])
    if action == "to_json":
        return timeline.to_json(args["session_id"])
    return json.dumps({"error": f"Unknown action: {action}"})