"""MultiLevelContext 测试 — D2 多层上下文。"""

from __future__ import annotations

from gleanchwah.engine.multi_level_context import ContextLayer, MultiLevelContext


class TestMultiLevelContext:
    def test_add_task(self):
        ctx = MultiLevelContext()
        ctx.add_task("task info")
        assert ctx.task_count == 1
        assert ctx.session_count == 0
        assert ctx.domain_count == 0

    def test_add_session(self):
        ctx = MultiLevelContext()
        ctx.add_session("session info")
        assert ctx.session_count == 1

    def test_add_domain(self):
        ctx = MultiLevelContext()
        ctx.add_domain("domain info")
        assert ctx.domain_count == 1

    def test_assemble_basic(self):
        ctx = MultiLevelContext()
        ctx.add_task("task content")
        ctx.add_session("session content")
        ctx.add_domain("domain content")
        result = ctx.assemble()
        assert "task content" in result
        assert "session content" in result
        assert "domain content" in result

    def test_assemble_priority_order(self):
        ctx = MultiLevelContext()
        ctx.add_task("low priority task", priority=0.5)
        ctx.add_domain("high priority domain", priority=1.0)
        result = ctx.assemble()
        assert result.index("high priority domain") < result.index("low priority task")

    def test_assemble_max_tokens(self):
        ctx = MultiLevelContext()
        ctx.add_task("x" * 100)
        ctx.add_task("y" * 100)
        result = ctx.assemble(max_tokens=150)
        assert len(result) <= 200

    def test_assemble_empty(self):
        ctx = MultiLevelContext()
        assert ctx.assemble() == ""

    def test_clear_task(self):
        ctx = MultiLevelContext()
        ctx.add_task("task1")
        ctx.add_task("task2")
        ctx.clear_task()
        assert ctx.task_count == 0

    def test_clear_session(self):
        ctx = MultiLevelContext()
        ctx.add_session("session1")
        ctx.clear_session()
        assert ctx.session_count == 0

    def test_context_layer_defaults(self):
        layer = ContextLayer(level="task", content="test")
        assert layer.priority == 1.0
        assert layer.metadata == {}
