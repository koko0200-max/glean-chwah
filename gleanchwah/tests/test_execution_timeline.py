"""execution_timeline — 可视化执行时间轴测试.

对标OpenWork「人在回路+可视化审计」能力。
"""
from __future__ import annotations

import json

import pytest

from gleanchwah.skills.builtin.execution_timeline import (
    EventStatus,
    EventType,
    ExecutionTimeline,
    TimelineEvent,
    execute,
    skill_meta,
)

# ── 接口契约 ────────────────────────────────────────────────────────────────


class TestSkillInterface:
    def test_skill_meta_required(self):
        meta = skill_meta
        assert meta["name"] == "execution_timeline"
        assert meta["category"] == "observability"
        assert meta["version"] == "0.1.0"

    def test_execute_is_async(self):
        import inspect

        assert inspect.iscoroutinefunction(execute)


# ── EventType / EventStatus ──────────────────────────────────────────────────


class TestEventEnums:
    def test_event_type_values(self):
        assert EventType.THOUGHT.value == "thought"
        assert EventType.TOOL_CALL.value == "tool_call"
        assert EventType.APPROVAL.value == "approval"
        assert EventType.ERROR.value == "error"

    def test_event_status_values(self):
        assert EventStatus.PENDING.value == "pending"
        assert EventStatus.SUCCESS.value == "success"
        assert EventStatus.FAILED.value == "failed"
        assert EventStatus.DENIED.value == "denied"


# ── TimelineEvent 数据类 ────────────────────────────────────────────────────


class TestTimelineEvent:
    def test_event_defaults(self):
        e = TimelineEvent(
            id="e1",
            session_id="s1",
            type=EventType.THOUGHT,
            title="test",
        )
        assert e.status == EventStatus.PENDING
        assert e.payload == {}
        assert e.parent_id is None
        assert e.actor == ""

    def test_event_to_dict_roundtrip(self):
        e = TimelineEvent(
            id="e1",
            session_id="s1",
            type=EventType.TOOL_CALL,
            title="db_query",
            status=EventStatus.SUCCESS,
            duration_ms=120.5,
            actor="agent",
            payload={"tool": "db_query", "args": {"x": 1}},
        )
        d = e.to_dict()
        assert d["id"] == "e1"
        assert d["type"] == "tool_call"
        assert d["status"] == "success"
        assert d["duration_ms"] == 120.5
        assert d["payload"]["tool"] == "db_query"


# ── ExecutionTimeline Session管理 ────────────────────────────────────────────


class TestSessionLifecycle:
    def test_start_session_creates_session(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("weekly-report")
        assert sid in tl.list_sessions().__iter__.__self__._dict if False else sid in tl._sessions
        assert tl.get_session(sid).name == "weekly-report"

    def test_start_session_with_custom_id(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("task", session_id="my-session")
        assert sid == "my-session"

    def test_end_session_returns_summary(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("task")
        tl.emit_thought(sid, "thinking")
        eid = tl.emit_tool_call(sid, "db_query")
        tl.emit_result(sid, "ok", event_id=eid)
        summary = tl.end_session(sid)
        assert summary["event_count"] == 2
        assert summary["error_count"] == 0
        assert "by_status" in summary
        assert "by_type" in summary

    def test_end_session_with_failures(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("task")
        eid = tl.emit_command(sid, "false")
        tl.emit_error(sid, "command failed", event_id=eid)
        summary = tl.end_session(sid)
        assert summary["error_count"] == 1


# ── Event 发射 API ──────────────────────────────────────────────────────────


class TestEventEmission:
    def _started(self) -> tuple[ExecutionTimeline, str]:
        tl = ExecutionTimeline()
        return tl, tl.start_session("test")

    def test_emit_thought(self):
        tl, sid = self._started()
        eid = tl.emit_thought(sid, "正在分析需求")
        assert eid.startswith("evt-")
        e = tl.get_session(sid).events[0]
        assert e.type == EventType.THOUGHT
        assert e.title == "正在分析需求"

    def test_emit_plan(self):
        tl, sid = self._started()
        tl.emit_plan(sid, ["step1", "step2", "step3"])
        e = tl.get_session(sid).events[0]
        assert e.type == EventType.PLAN
        assert e.payload["steps"] == ["step1", "step2", "step3"]

    def test_emit_tool_call(self):
        tl, sid = self._started()
        tl.emit_tool_call(sid, "db_query", {"table": "users"})
        e = tl.get_session(sid).events[0]
        assert e.type == EventType.TOOL_CALL
        assert e.payload["tool"] == "db_query"
        assert e.payload["args"] == {"table": "users"}

    def test_emit_command(self):
        tl, sid = self._started()
        tl.emit_command(sid, "ls -la", working_dir="/tmp")
        e = tl.get_session(sid).events[0]
        assert e.type == EventType.COMMAND
        assert e.actor == "shell"
        assert e.payload["command"] == "ls -la"

    def test_emit_api_call(self):
        tl, sid = self._started()
        tl.emit_api_call(sid, "/api/users", method="POST")
        e = tl.get_session(sid).events[0]
        assert e.type == EventType.API_CALL
        assert e.payload["method"] == "POST"

    def test_emit_file_op(self):
        tl, sid = self._started()
        tl.emit_file_op(sid, "/data/file.txt", action="write")
        e = tl.get_session(sid).events[0]
        assert e.type == EventType.FILE_OP
        assert e.payload["action"] == "write"

    def test_emit_approval(self):
        tl, sid = self._started()
        tl.emit_approval(sid, "deploy-prod", risk="high")
        e = tl.get_session(sid).events[0]
        assert e.type == EventType.APPROVAL
        assert e.actor == "user"
        assert e.payload["risk"] == "high"

    def test_emit_result_completes_event(self):
        tl, sid = self._started()
        eid = tl.emit_tool_call(sid, "x")
        tl.emit_result(sid, "ok", event_id=eid)
        session = tl.get_session(sid)
        e = session.events[0]
        assert e.status == EventStatus.SUCCESS
        assert e.duration_ms >= 0

    def test_emit_error_marks_failed(self):
        tl, sid = self._started()
        eid = tl.emit_tool_call(sid, "x")
        tl.emit_error(sid, "bad", event_id=eid)
        e = tl.get_session(sid).events[0]
        assert e.status == EventStatus.FAILED
        assert e.error == "bad"

    def test_mark_denied(self):
        tl, sid = self._started()
        eid = tl.emit_approval(sid, "deploy-prod")
        tl.mark_denied(sid, eid, reason="risky")
        e = tl.get_session(sid).events[0]
        assert e.status == EventStatus.DENIED
        assert e.error == "risky"


# ── 嵌套上下文 (parent_event_stack) ─────────────────────────────────────────


class TestNestedContext:
    def test_events_default_to_root(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("t")
        tl.emit_thought(sid, "root thought")
        tl.emit_thought(sid, "another root")
        session = tl.get_session(sid)
        assert session.events[0].parent_id is None
        assert session.events[1].parent_id is None

    def test_enter_context_makes_children(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("t")
        parent_id = tl.emit_tool_call(sid, "complex_op")
        tl.enter_context(sid, parent_id)
        tl.emit_thought(sid, "child thought 1")
        tl.emit_thought(sid, "child thought 2")
        tl.exit_context(sid)
        tl.emit_thought(sid, "back to root")

        session = tl.get_session(sid)
        assert session.events[1].parent_id == parent_id
        assert session.events[2].parent_id == parent_id
        assert session.events[3].parent_id is None


# ── 渲染输出 ────────────────────────────────────────────────────────────────


class TestRendering:
    def test_to_json_roundtrip(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("t")
        tl.emit_thought(sid, "x")
        j = tl.to_json(sid)
        data = json.loads(j)
        assert data["name"] == "t"
        assert len(data["events"]) == 1
        assert data["events"][0]["title"] == "x"

    def test_render_terminal_contains_all_events(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("weekly-report")
        tl.emit_thought(sid, "Analyzing")
        tl.emit_tool_call(sid, "db_query")
        tl.emit_result(sid, "Found 10 rows")
        out = tl.render_terminal(sid)
        assert "weekly-report" in out
        assert "Analyzing" in out
        assert "db_query" in out
        assert "Found 10 rows" in out
        assert "Total:" in out

    def test_render_terminal_shows_errors(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("t")
        eid = tl.emit_command(sid, "rm -rf /")
        tl.emit_error(sid, "Permission denied", event_id=eid)
        out = tl.render_terminal(sid)
        assert "Permission denied" in out

    def test_render_svg_returns_valid_svg(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("svg-test")
        tl.emit_thought(sid, "x")
        tl.emit_tool_call(sid, "y")
        svg = tl.render_svg(sid)
        assert svg.startswith("<svg")
        assert svg.endswith("</svg>")
        assert "<circle" in svg
        assert "<text" in svg
        assert "svg-test" in svg

    def test_render_svg_empty_session(self):
        tl = ExecutionTimeline()
        sid = tl.start_session("empty")
        assert tl.render_svg(sid) == "<svg/>"


# ── 查询与清理 ──────────────────────────────────────────────────────────────


class TestQueryAndClean:
    def test_get_session_returns_none_for_unknown(self):
        tl = ExecutionTimeline()
        assert tl.get_session("unknown") is None

    def test_list_sessions_returns_all(self):
        tl = ExecutionTimeline()
        tl.start_session("a")
        tl.start_session("b")
        tl.start_session("c")
        assert len(tl.list_sessions()) == 3

    def test_clear_removes_all(self):
        tl = ExecutionTimeline()
        tl.start_session("a")
        tl.clear()
        assert tl.list_sessions() == []

    def test_max_events_limit(self):
        tl = ExecutionTimeline(max_events=3)
        sid = tl.start_session("t")
        for _ in range(5):
            tl.emit_thought(sid, "x")
        # 只保留前3个
        session = tl.get_session(sid)
        assert len(session.events) <= 3


# ── execute() 端到端 ─────────────────────────────────────────────────────────


class TestExecuteEndToEnd:
    @pytest.mark.asyncio
    async def test_start_session_returns_session_id(self):
        result = await execute({"action": "start_session", "name": "task1"}, {})
        data = json.loads(result)
        assert "session_id" in data

    @pytest.mark.asyncio
    async def test_full_session_flow(self):
        context: dict = {}
        sid = json.loads(await execute({"action": "start_session", "name": "x"}, context))[
            "session_id"
        ]
        await execute(
            {"action": "emit_thought", "session_id": sid, "content": "thinking"}, context
        )
        eid = json.loads(
            await execute(
                {"action": "emit_tool_call", "session_id": sid, "tool_name": "db"},
                context,
            )
        )["event_id"]
        await execute(
            {"action": "emit_result", "session_id": sid, "summary": "ok", "event_id": eid},
            context,
        )
        out = await execute({"action": "render_terminal", "session_id": sid}, context)
        assert "thinking" in out
        assert "db" in out
        await execute({"action": "end_session", "session_id": sid}, context)

    @pytest.mark.asyncio
    async def test_unknown_action_returns_error(self):
        result = await execute({"action": "unknown_action"}, {})
        assert "error" in json.loads(result)