"""Workflow engine — DAG orchestration with retry and persistence.

Loads workflow definitions (YAML/JSON), builds a dependency graph, executes
nodes in topological order with per-node retries, and persists run state so a
workflow can be inspected or resumed.

Node types:
    - skill   : invoke a registered skill via the orchestrator
    - prompt  : call the LLM with a rendered prompt
    - transform: evaluate a small expression on the shared context
    - log     : record a message

Definition shape (YAML):
    name: example
    description: ...
    nodes:
      - name: fetch
        type: skill
        skill: web_search
        args: { query: "GleanChwah" }
      - name: summarize
        type: prompt
        prompt: "Summarize: {{ fetch.output }}"
        depends_on: [fetch]
"""

from __future__ import annotations

from gleanchwah.workflow.engine import (
    NodeStatus,
    RunRecord,
    WorkflowEngine,
    WorkflowResult,
    run_workflow,
)
from gleanchwah.workflow.parser import (
    WorkflowDef,
    default_workflow_dir,
    list_workflows,
    load_workflow,
)

__all__ = [
    "WorkflowEngine",
    "WorkflowResult",
    "WorkflowDef",
    "RunRecord",
    "NodeStatus",
    "run_workflow",
    "load_workflow",
    "list_workflows",
    "default_workflow_dir",
]
