"""group_chat — 多Agent群聊协调.

参考竞品 AutoGen/CrewAI 的多Agent协作能力，提供:
  1. 群聊会话管理 (创建/加入/离开)
  2. 消息路由和广播
  3. 发言权管理 (轮询/自由/主持人)
  4. Agent间消息引用和回复链
  5. 会话摘要和上下文管理
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class TurnMode(Enum):
    """发言模式."""

    ROUND_ROBIN = "round_robin"
    FREE_FOR_ALL = "free_for_all"
    MODERATED = "moderated"


@dataclass
class ChatMessage:
    """群聊消息."""

    message_id: str
    agent_id: str
    content: str
    timestamp: str = ""
    reply_to: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class GroupChatSession:
    """群聊会话."""

    session_id: str
    name: str
    participants: list[str] = field(default_factory=list)
    messages: list[ChatMessage] = field(default_factory=list)
    turn_mode: TurnMode = TurnMode.ROUND_ROBIN
    current_turn_index: int = 0
    moderator: str | None = None
    max_rounds: int = 10
    current_round: int = 0
    created_at: str = ""
    is_active: bool = True

    @property
    def current_speaker(self) -> str | None:
        if not self.participants or not self.is_active:
            return None
        if self.turn_mode == TurnMode.ROUND_ROBIN:
            return self.participants[self.current_turn_index % len(self.participants)]
        return None

    @property
    def message_count(self) -> int:
        return len(self.messages)


class GroupChatManager:
    """多Agent群聊管理器."""

    def __init__(self) -> None:
        self._sessions: dict[str, GroupChatSession] = {}

    def create_session(
        self,
        name: str,
        participants: list[str],
        turn_mode: TurnMode = TurnMode.ROUND_ROBIN,
        moderator: str | None = None,
        max_rounds: int = 10,
    ) -> GroupChatSession:
        """创建群聊会话."""
        session_id = str(uuid.uuid4())
        session = GroupChatSession(
            session_id=session_id,
            name=name,
            participants=list(participants),
            turn_mode=turn_mode,
            moderator=moderator,
            max_rounds=max_rounds,
            created_at=datetime.now().isoformat(),
        )
        self._sessions[session_id] = session
        logger.info("GroupChat: created session '%s' with %d participants", name, len(participants))
        return session

    def join_session(self, session_id: str, agent_id: str) -> bool:
        """Agent加入会话."""
        session = self._sessions.get(session_id)
        if not session or not session.is_active:
            return False
        if agent_id not in session.participants:
            session.participants.append(agent_id)
            return True
        return False

    def leave_session(self, session_id: str, agent_id: str) -> bool:
        """Agent离开会话."""
        session = self._sessions.get(session_id)
        if not session:
            return False
        if agent_id in session.participants:
            session.participants.remove(agent_id)
            return True
        return False

    def send_message(
        self,
        session_id: str,
        agent_id: str,
        content: str,
        reply_to: str | None = None,
    ) -> ChatMessage | None:
        """发送消息到群聊."""
        session = self._sessions.get(session_id)
        if not session or not session.is_active:
            return None
        if agent_id not in session.participants:
            return None

        if session.turn_mode == TurnMode.ROUND_ROBIN:
            if session.current_speaker != agent_id:
                return None
        elif (
            session.turn_mode == TurnMode.MODERATED
            and session.moderator
            and agent_id != session.moderator
        ):
            last_msg = session.messages[-1] if session.messages else None
            if not last_msg or last_msg.agent_id != session.moderator:
                return None

        msg = ChatMessage(
            message_id=str(uuid.uuid4()),
            agent_id=agent_id,
            content=content,
            timestamp=datetime.now().isoformat(),
            reply_to=reply_to,
        )
        session.messages.append(msg)

        if session.turn_mode == TurnMode.ROUND_ROBIN:
            session.current_turn_index += 1
            if session.current_turn_index >= len(session.participants):
                session.current_turn_index = 0
                session.current_round += 1
                if session.current_round >= session.max_rounds:
                    session.is_active = False

        return msg

    def get_session(self, session_id: str) -> GroupChatSession | None:
        return self._sessions.get(session_id)

    def get_messages(
        self,
        session_id: str,
        limit: int = 50,
        since: str | None = None,
    ) -> list[ChatMessage]:
        """获取会话消息."""
        session = self._sessions.get(session_id)
        if not session:
            return []
        messages = session.messages
        if since:
            filtered = []
            for msg in reversed(messages):
                if msg.message_id == since:
                    break
                filtered.append(msg)
            return list(reversed(filtered))[-limit:]
        return messages[-limit:]

    def get_context_for_agent(
        self,
        session_id: str,
        agent_id: str,
        limit: int = 20,
    ) -> dict[str, Any]:
        """获取Agent的群聊上下文."""
        session = self._sessions.get(session_id)
        if not session:
            return {}
        messages = session.messages[-limit:]
        return {
            "session_name": session.name,
            "participants": session.participants,
            "turn_mode": session.turn_mode.value,
            "current_speaker": session.current_speaker,
            "current_round": session.current_round,
            "max_rounds": session.max_rounds,
            "is_active": session.is_active,
            "messages": [
                {
                    "from": msg.agent_id,
                    "content": msg.content,
                    "timestamp": msg.timestamp,
                    "reply_to": msg.reply_to,
                }
                for msg in messages
            ],
            "my_turn": session.current_speaker == agent_id,
        }

    def summarize_session(self, session_id: str) -> dict[str, Any]:
        """生成会话摘要."""
        session = self._sessions.get(session_id)
        if not session:
            return {}
        msg_counts: dict[str, int] = {}
        for msg in session.messages:
            msg_counts[msg.agent_id] = msg_counts.get(msg.agent_id, 0) + 1
        return {
            "session_id": session.session_id,
            "name": session.name,
            "total_messages": len(session.messages),
            "participants": session.participants,
            "messages_per_agent": msg_counts,
            "rounds_completed": session.current_round,
            "is_active": session.is_active,
            "duration_messages": len(session.messages),
        }

    def list_active_sessions(self) -> list[GroupChatSession]:
        """列出所有活跃会话."""
        return [s for s in self._sessions.values() if s.is_active]

    def close_session(self, session_id: str) -> bool:
        """关闭会话."""
        session = self._sessions.get(session_id)
        if session:
            session.is_active = False
            return True
        return False
