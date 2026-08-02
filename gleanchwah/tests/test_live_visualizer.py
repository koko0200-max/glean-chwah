"""LiveVisualizer 测试 — B13 即时可视化。"""

from __future__ import annotations

import json

from gleanchwah.engine.live_visualizer import LiveVisualizer, VisualEvent


class TestLiveVisualizer:
    def test_emit_thought(self):
        viz = LiveVisualizer()
        viz.emit_thought("analyzing")
        assert viz.event_count == 1

    def test_emit_action(self):
        viz = LiveVisualizer()
        viz.emit_action("searching")
        assert viz.event_count == 1

    def test_emit_tool_call(self):
        viz = LiveVisualizer()
        viz.emit_tool_call("search", {"query": "test"})
        assert viz.event_count == 1

    def test_emit_result(self):
        viz = LiveVisualizer()
        viz.emit_result("found 3 items")
        assert viz.event_count == 1

    def test_emit_error(self):
        viz = LiveVisualizer()
        viz.emit_error("something failed")
        assert viz.event_count == 1

    def test_emit_metric(self):
        viz = LiveVisualizer()
        viz.emit_metric("latency", 0.5)
        assert viz.event_count == 1

    def test_render_terminal(self):
        viz = LiveVisualizer()
        viz.emit_thought("thinking")
        viz.emit_action("acting")
        rendered = viz.render_terminal()
        assert "thinking" in rendered
        assert "acting" in rendered

    def test_render_json(self):
        viz = LiveVisualizer()
        viz.emit_thought("test")
        data = json.loads(viz.render_json())
        assert len(data) == 1
        assert data[0]["content"] == "test"

    def test_render_html(self):
        viz = LiveVisualizer()
        viz.emit_thought("test")
        html = viz.render_html()
        assert "<table" in html
        assert "test" in html

    def test_indent(self):
        viz = LiveVisualizer()
        viz.emit_thought("level 0")
        viz.push_indent()
        viz.emit_thought("level 1")
        viz.push_indent()
        viz.emit_thought("level 2")
        viz.pop_indent()
        viz.emit_thought("level 1 again")
        events = viz.get_events()
        assert events[0].indent == 0
        assert events[1].indent == 1
        assert events[2].indent == 2
        assert events[3].indent == 1

    def test_max_events(self):
        viz = LiveVisualizer(max_events=5)
        for i in range(10):
            viz.emit_thought(f"event {i}")
        assert viz.event_count == 5

    def test_clear(self):
        viz = LiveVisualizer()
        viz.emit_thought("test")
        viz.clear()
        assert viz.event_count == 0

    def test_get_events_by_type(self):
        viz = LiveVisualizer()
        viz.emit_thought("t1")
        viz.emit_action("a1")
        viz.emit_thought("t2")
        thoughts = viz.get_events(type="thought")
        assert len(thoughts) == 2

    def test_get_metrics(self):
        viz = LiveVisualizer()
        viz.emit_metric("latency", 0.5)
        viz.emit_metric("accuracy", 0.9)
        metrics = viz.get_metrics()
        assert metrics["latency"] == 0.5
        assert metrics["accuracy"] == 0.9

    def test_render_terminal_last_n(self):
        viz = LiveVisualizer()
        for i in range(10):
            viz.emit_thought(f"event {i}")
        rendered = viz.render_terminal(last_n=3)
        assert "event 9" in rendered
        assert "event 0" not in rendered

    def test_visual_event_defaults(self):
        event = VisualEvent(type="test", content="hello")
        assert event.indent == 0
        assert event.metadata == {}
