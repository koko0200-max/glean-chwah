"""Data models for the OrchestratorAgent — extracted from orchestrator.py for clarity.

TaskStatus / HandoffReason / Task / AgentCapability → imported from gleanchwah.types (canonical source).
Contains: TaskGraph, HandoffResult, OrchestrationResult, DEFAULT_CAPABILITIES.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from gleanchwah.types import AgentCapability, HandoffReason, Task, TaskStatus  # noqa: F401


@dataclass
class TaskGraph:
    """Directed acyclic graph of sub-tasks for complex workflows."""

    root_id: str
    nodes: dict[str, Task] = field(default_factory=dict)
    edges: list[tuple[str, str]] = field(default_factory=list)  # (parent, child)

    def add_task(self, task: Task, parent_id: str | None = None) -> None:
        self.nodes[task.id] = task
        if parent_id:
            self.edges.append((parent_id, task.id))


@dataclass
class HandoffResult:
    """Result of handing off a task from one agent to another."""

    from_agent: str
    to_agent: str
    reason: HandoffReason
    task_id: str
    context: dict[str, object] = field(default_factory=dict)
    success: bool = True
    message: str = ""


@dataclass
class OrchestrationResult:
    """Final result of an orchestrator execution."""

    response: str
    tasks: list[Task]
    task_graph: TaskGraph | None = None
    handoffs: list[HandoffResult] = field(default_factory=list)
    total_tokens: int = 0
    duration_ms: float = 0.0
    parallel_count: int = 0


# ── Built-in capability presets ─────────────────────────────────────────

DEFAULT_CAPABILITIES: dict[str, AgentCapability] = {
    "general": AgentCapability(
        agent_id="general",
        name="General Assistant",
        description="Handles general queries, chat, and simple tasks",
        keywords=["chat", "general", "help", "question", "hello", "hi"],
        skills=["web_search", "calculator", "weather"],
        priority=0,
    ),
    "coder": AgentCapability(
        agent_id="coder",
        name="Code & Development Agent",
        description="Writes, reviews, and debugs code across multiple languages",
        keywords=[
            "code",
            "programming",
            "python",
            "javascript",
            "debug",
            "function",
            "algorithm",
            "script",
            "refactor",
            "test",
        ],
        skills=["code_execution", "file_operations", "regex_tool"],
        priority=10,
    ),
    "analyst": AgentCapability(
        agent_id="analyst",
        name="Data Analysis Agent",
        description="Analyzes data, generates charts, runs SQL queries",
        keywords=[
            "data",
            "analysis",
            "chart",
            "sql",
            "statistics",
            "dashboard",
            "report",
            "metrics",
            "kpi",
            "trend",
        ],
        skills=["db_query", "data_table", "chart_gen", "file_format_convert"],
        priority=10,
    ),
    "writer": AgentCapability(
        agent_id="writer",
        name="Writing & Documentation Agent",
        description="Writes documents, reports, emails, and creative content",
        keywords=[
            "write",
            "document",
            "report",
            "email",
            "article",
            "doc",
            "essay",
            "summary",
            "translate",
            "note",
        ],
        skills=["doc_processing", "email", "translate"],
        priority=5,
    ),
    "researcher": AgentCapability(
        agent_id="researcher",
        name="Research & Web Agent",
        description="Searches the web, reads articles, gathers information",
        keywords=[
            "search",
            "research",
            "find",
            "lookup",
            "browse",
            "web",
            "internet",
            "news",
            "information",
        ],
        skills=["web_search", "browser_automation"],
        priority=5,
    ),
}
