"""Tests for Multi-Channel Input Router."""

import pytest

from gleanchwah.desktop.server.multi_channel import (
    Channel,
    ChannelMessage,
    ChannelRouter,
    EmailAdapter,
    IMAAdapter,
    MultiChannelAPI,
)


class TestEmailAdapter:
    def test_normalize_basic(self):
        adapter = EmailAdapter()
        msg = adapter.normalize_message(
            {
                "from": "boss@example.com",
                "subject": "Q3 发运报告",
                "body": "请查收附件中的报告",
            }
        )
        assert msg.channel == Channel.EMAIL
        assert msg.sender == "boss@example.com"
        assert msg.subject == "Q3 发运报告"
        assert msg.priority == "normal"

    def test_priority_urgent(self):
        adapter = EmailAdapter()
        msg = adapter.normalize_message(
            {
                "from": "boss@example.com",
                "subject": "[紧急] 物流异常",
                "body": "立即处理",
            }
        )
        assert msg.priority == "urgent"

    def test_priority_urgent_deadline(self):
        adapter = EmailAdapter()
        msg = adapter.normalize_message(
            {
                "from": "ops@example.com",
                "subject": "deadline approaching",
                "body": "...",
            }
        )
        assert msg.priority == "urgent"

    def test_priority_low_automated(self):
        adapter = EmailAdapter()
        msg = adapter.normalize_message(
            {
                "from": "noreply@system.com",
                "subject": "Weekly Digest",
                "body": "auto",
            }
        )
        assert msg.priority == "low"

    def test_attachments(self):
        adapter = EmailAdapter()
        msg = adapter.normalize_message(
            {
                "from": "a@b.com",
                "subject": "file",
                "body": "see attached",
                "attachments": [{"filename": "report.xlsx", "size": 1024}],
            }
        )
        assert len(msg.attachments) == 1

    def test_thread_id(self):
        adapter = EmailAdapter()
        msg = adapter.normalize_message(
            {
                "from": "a@b.com",
                "subject": "Re: thread",
                "thread_id": "abc123",
            }
        )
        assert msg.thread_id == "abc123"


class TestIMAAdapter:
    def test_normalize_message(self):
        adapter = IMAAdapter()
        msg = adapter.normalize_message(
            {
                "title": "宝宝护理日记",
                "content": "今日体重 8.2kg",
                "author": "刘老师",
                "doc_id": "doc-123",
            }
        )
        assert msg.channel == Channel.IMA
        assert msg.subject == "宝宝护理日记"
        assert msg.sender == "刘老师"
        assert msg.context["doc_id"] == "doc-123"


class TestChannelRouter:
    def test_register_adapter(self):
        router = ChannelRouter()
        router.register_adapter(Channel.EMAIL, EmailAdapter())
        assert Channel.EMAIL in router._adapters

    def test_normalize_email(self):
        router = ChannelRouter()
        router.register_adapter(Channel.EMAIL, EmailAdapter())
        msg = router.normalize(
            {"from": "test@test.com", "subject": "hello"},
            Channel.EMAIL,
        )
        assert msg.channel == Channel.EMAIL
        assert msg.subject == "hello"

    def test_normalize_unknown_channel(self):
        router = ChannelRouter()
        with pytest.raises(ValueError):
            router.normalize({}, Channel.EMAIL)

    def test_summarize(self):
        router = ChannelRouter()
        msg = ChannelMessage(
            channel=Channel.EMAIL,
            sender="boss@example.com",
            subject="Q3 Report",
            body="Please review the attached Q3 report.",
            priority="high",
        )
        summary = router._summarize(msg)
        assert "[email:high]" in summary
        assert "boss@example.com" in summary
        assert "Q3 Report" in summary

    def test_summarize_minimal(self):
        router = ChannelRouter()
        msg = ChannelMessage(channel=Channel.IMA, body="query text")
        summary = router._summarize(msg)
        assert "[ima:normal]" in summary
        assert "query text" in summary


class TestMultiChannelAPI:
    def test_default_routing(self):
        api = MultiChannelAPI()
        assert len(api.router._adapters) >= 2
        assert Channel.IMA in api.router._adapters
        assert Channel.EMAIL in api.router._adapters
