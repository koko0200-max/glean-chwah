"""测试 gleanchwah.agents.group_chat — 多Agent群聊协调."""

from __future__ import annotations

import pytest

from gleanchwah.agents.group_chat import (
    GroupChatManager,
    TurnMode,
)


@pytest.fixture
def manager():
    return GroupChatManager()


@pytest.fixture
def session(manager):
    return manager.create_session(
        name="test-chat",
        participants=["agent-a", "agent-b", "agent-c"],
        turn_mode=TurnMode.ROUND_ROBIN,
    )


# ── 会话创建 ──────────────────────────────────────────────────────────────


def test_create_session(manager):
    s = manager.create_session(
        name="chat",
        participants=["a", "b"],
    )
    assert s.name == "chat"
    assert s.participants == ["a", "b"]
    assert s.is_active is True
    assert s.turn_mode == TurnMode.ROUND_ROBIN
    assert s.message_count == 0


def test_create_session_with_moderator(manager):
    s = manager.create_session(
        name="moderated",
        participants=["a", "b"],
        turn_mode=TurnMode.MODERATED,
        moderator="a",
    )
    assert s.moderator == "a"
    assert s.turn_mode == TurnMode.MODERATED


# ── 加入/离开 ─────────────────────────────────────────────────────────────


def test_join_session(manager, session):
    assert manager.join_session(session.session_id, "agent-d") is True
    assert "agent-d" in session.participants


def test_join_session_already_member(manager, session):
    assert manager.join_session(session.session_id, "agent-a") is False


def test_join_inactive_session(manager, session):
    manager.close_session(session.session_id)
    assert manager.join_session(session.session_id, "agent-d") is False


def test_leave_session(manager, session):
    assert manager.leave_session(session.session_id, "agent-a") is True
    assert "agent-a" not in session.participants


def test_leave_session_not_member(manager, session):
    assert manager.leave_session(session.session_id, "agent-x") is False


# ── 消息发送 (轮询模式) ──────────────────────────────────────────────────


def test_send_message_round_robin(manager, session):
    msg = manager.send_message(session.session_id, "agent-a", "hello")
    assert msg is not None
    assert msg.content == "hello"
    assert msg.agent_id == "agent-a"


def test_send_message_wrong_turn(manager, session):
    msg = manager.send_message(session.session_id, "agent-b", "hello")
    assert msg is None


def test_round_robin_rotation(manager, session):
    manager.send_message(session.session_id, "agent-a", "msg1")
    msg2 = manager.send_message(session.session_id, "agent-b", "msg2")
    assert msg2 is not None
    msg3 = manager.send_message(session.session_id, "agent-c", "msg3")
    assert msg3 is not None
    msg4 = manager.send_message(session.session_id, "agent-a", "msg4")
    assert msg4 is not None
    assert session.current_round == 1


def test_send_message_non_participant(manager, session):
    msg = manager.send_message(session.session_id, "agent-x", "hello")
    assert msg is None


def test_send_message_inactive_session(manager, session):
    manager.close_session(session.session_id)
    msg = manager.send_message(session.session_id, "agent-a", "hello")
    assert msg is None


def test_send_message_with_reply(manager, session):
    msg1 = manager.send_message(session.session_id, "agent-a", "question")
    msg2 = manager.send_message(session.session_id, "agent-b", "answer", reply_to=msg1.message_id)
    assert msg2.reply_to == msg1.message_id


# ── 自由模式 ──────────────────────────────────────────────────────────────


def test_free_for_all_mode(manager):
    s = manager.create_session(
        name="free",
        participants=["a", "b"],
        turn_mode=TurnMode.FREE_FOR_ALL,
    )
    msg1 = manager.send_message(s.session_id, "a", "hi")
    msg2 = manager.send_message(s.session_id, "b", "hello")
    assert msg1 is not None
    assert msg2 is not None


# ── 主持人模式 ────────────────────────────────────────────────────────────


def test_moderated_mode_moderator_first(manager):
    s = manager.create_session(
        name="mod",
        participants=["mod", "user1"],
        turn_mode=TurnMode.MODERATED,
        moderator="mod",
    )
    msg = manager.send_message(s.session_id, "mod", "topic")
    assert msg is not None


def test_moderated_mode_non_moderator_before_moderator(manager):
    s = manager.create_session(
        name="mod2",
        participants=["mod", "user1"],
        turn_mode=TurnMode.MODERATED,
        moderator="mod",
    )
    msg = manager.send_message(s.session_id, "user1", "hello")
    assert msg is None


# ── 消息获取 ──────────────────────────────────────────────────────────────


def test_get_messages(manager, session):
    manager.send_message(session.session_id, "agent-a", "msg1")
    manager.send_message(session.session_id, "agent-b", "msg2")
    msgs = manager.get_messages(session.session_id)
    assert len(msgs) == 2


def test_get_messages_with_limit(manager, session):
    for i in range(5):
        speaker = session.current_speaker
        manager.send_message(session.session_id, speaker, f"msg{i}")
    msgs = manager.get_messages(session.session_id, limit=2)
    assert len(msgs) == 2


def test_get_messages_since(manager, session):
    msg1 = manager.send_message(session.session_id, "agent-a", "msg1")
    manager.send_message(session.session_id, "agent-b", "msg2")
    manager.send_message(session.session_id, "agent-c", "msg3")
    msgs = manager.get_messages(session.session_id, since=msg1.message_id)
    assert len(msgs) == 2


# ── 上下文和摘要 ──────────────────────────────────────────────────────────


def test_get_context_for_agent(manager, session):
    manager.send_message(session.session_id, "agent-a", "hello")
    ctx = manager.get_context_for_agent(session.session_id, "agent-b")
    assert ctx["session_name"] == "test-chat"
    assert ctx["my_turn"] is True
    assert len(ctx["messages"]) == 1


def test_get_context_nonexistent_session(manager):
    ctx = manager.get_context_for_agent("nonexistent", "agent-a")
    assert ctx == {}


def test_summarize_session(manager, session):
    manager.send_message(session.session_id, "agent-a", "msg1")
    manager.send_message(session.session_id, "agent-b", "msg2")
    summary = manager.summarize_session(session.session_id)
    assert summary["total_messages"] == 2
    assert summary["messages_per_agent"]["agent-a"] == 1
    assert summary["messages_per_agent"]["agent-b"] == 1


def test_summarize_nonexistent_session(manager):
    assert manager.summarize_session("nonexistent") == {}


# ── 会话管理 ──────────────────────────────────────────────────────────────


def test_list_active_sessions(manager):
    s1 = manager.create_session("chat1", ["a"])
    s2 = manager.create_session("chat2", ["b"])
    manager.close_session(s2.session_id)
    active = manager.list_active_sessions()
    assert len(active) == 1
    assert active[0].session_id == s1.session_id


def test_close_session(manager, session):
    assert manager.close_session(session.session_id) is True
    assert session.is_active is False


def test_close_nonexistent_session(manager):
    assert manager.close_session("nonexistent") is False


def test_get_session(manager, session):
    s = manager.get_session(session.session_id)
    assert s is session


def test_get_nonexistent_session(manager):
    assert manager.get_session("nonexistent") is None


# ── 自动关闭 (max_rounds) ────────────────────────────────────────────────


def test_auto_close_after_max_rounds(manager):
    s = manager.create_session(
        name="auto-close",
        participants=["a", "b"],
        turn_mode=TurnMode.ROUND_ROBIN,
        max_rounds=1,
    )
    manager.send_message(s.session_id, "a", "msg1")
    manager.send_message(s.session_id, "b", "msg2")
    assert s.is_active is False
