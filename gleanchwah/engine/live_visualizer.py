"""LiveVisualizer — B13 即时可视化。

借鉴 LangGraph Studio / Phoenix 的即时可视化：
实时展示 Agent 执行流、思维链、工具调用、性能指标。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class VisualEvent:
    """一个可视化事件。"""

    type: str  # "thought" / "action" / "tool_call" / "result" / "error" / "metric"
    content: str
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: dict[str, Any] = field(default_factory=dict)
    indent: int = 0


class LiveVisualizer:
    """即时可视化器。

    Usage::

        viz = LiveVisualizer()
        viz.emit_thought("Analyzing user query...")
        viz.emit_action("Searching database")
        viz.emit_result("Found 3 matches")
        print(viz.render_terminal())
    """

    def __init__(self, max_events: int = 1000) -> None:
        self._events: list[VisualEvent] = []
        self._max_events = max_events
        self._indent_stack: list[int] = [0]

    def emit(
        self,
        type: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> VisualEvent:
        """发射一个可视化事件。"""
        event = VisualEvent(
            type=type,
            content=content,
            metadata=metadata or {},
            indent=self._indent_stack[-1],
        )
        self._events.append(event)
        if len(self._events) > self._max_events:
            self._events = self._events[-self._max_events :]
        return event

    def emit_thought(self, content: str, **kwargs: Any) -> VisualEvent:
        return self.emit("thought", content, kwargs)

    def emit_action(self, content: str, **kwargs: Any) -> VisualEvent:
        return self.emit("action", content, kwargs)

    def emit_tool_call(self, tool: str, args: dict[str, Any] | None = None) -> VisualEvent:
        return self.emit("tool_call", f"{tool}({json.dumps(args or {})})", {"tool": tool})

    def emit_result(self, content: str, **kwargs: Any) -> VisualEvent:
        return self.emit("result", content, kwargs)

    def emit_error(self, content: str, **kwargs: Any) -> VisualEvent:
        return self.emit("error", content, kwargs)

    def emit_metric(self, name: str, value: float) -> VisualEvent:
        return self.emit("metric", f"{name}={value}", {"name": name, "value": value})

    def push_indent(self) -> None:
        self._indent_stack.append(self._indent_stack[-1] + 1)

    def pop_indent(self) -> None:
        if len(self._indent_stack) > 1:
            self._indent_stack.pop()

    def render_terminal(self, last_n: int | None = None) -> str:
        """终端渲染。"""
        events = self._events[-last_n:] if last_n else self._events
        lines: list[str] = []
        type_icons = {
            "thought": "[THINK]",
            "action": "[ACT] ",
            "tool_call": "[TOOL]",
            "result": "[OK]  ",
            "error": "[ERR] ",
            "metric": "[MET] ",
        }
        for event in events:
            icon = type_icons.get(event.type, f"[{event.type.upper()}]")
            indent = "  " * event.indent
            time_str = event.timestamp.strftime("%H:%M:%S")
            lines.append(f"{time_str} {indent}{icon} {event.content}")
        return "\n".join(lines)

    def render_json(self) -> str:
        """JSON 渲染（供 Web UI 使用）。"""
        return json.dumps(
            [
                {
                    "type": e.type,
                    "content": e.content,
                    "timestamp": e.timestamp.isoformat(),
                    "metadata": e.metadata,
                    "indent": e.indent,
                }
                for e in self._events
            ],
            ensure_ascii=False,
            indent=2,
        )

    def render_html(self) -> str:
        """简单 HTML 渲染。"""
        type_colors = {
            "thought": "#666",
            "action": "#0066cc",
            "tool_call": "#9966cc",
            "result": "#009933",
            "error": "#cc0000",
            "metric": "#ff9900",
        }
        rows = []
        for e in self._events:
            color = type_colors.get(e.type, "#333")
            time_str = e.timestamp.strftime("%H:%M:%S")
            rows.append(
                f"<tr><td>{time_str}</td>"
                f'<td style="color:{color}">{e.type}</td>'
                f'<td style="padding-left:{e.indent * 20}px">{e.content}</td></tr>',
            )
        return (
            "<table border='1' style='font-family:monospace'>"
            "<tr><th>Time</th><th>Type</th><th>Content</th></tr>" + "\n".join(rows) + "</table>"
        )

    def clear(self) -> None:
        self._events.clear()
        self._indent_stack = [0]

    @property
    def event_count(self) -> int:
        return len(self._events)

    def get_events(self, type: str | None = None) -> list[VisualEvent]:
        if type:
            return [e for e in self._events if e.type == type]
        return list(self._events)

    def get_metrics(self) -> dict[str, float]:
        """提取所有指标。"""
        metrics: dict[str, float] = {}
        for e in self._events:
            if e.type == "metric" and "name" in e.metadata:
                metrics[e.metadata["name"]] = e.metadata.get("value", 0.0)
        return metrics


__all__ = ["VisualEvent", "LiveVisualizer"]
