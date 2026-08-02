"""Workflow definition parsing (YAML / JSON).

Supports both the canonical GleanChwah workflow schema used by the bundled
``community/workflows/*.json`` files and a simplified schema used by the
scaffold tool:

    # Canonical (community/workflows/*.json)
    {
      "name": "...",
      "nodes": [
        {"id": "load", "type": "skill", "skill": "data_table",
         "params": {"operation": "load"}},
        {"id": "report", "type": "agent", "agent": "report-writer",
         "input_from": ["load"], "prompt": "..."}
      ],
      "edges": [["load", "report"]]
    }

    # Simplified
    {"name": "...", "nodes": [
       {"name": "fetch", "type": "skill", "skill": "x", "args": {...},
        "depends_on": ["prev"]}]}
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml

    _YAML_AVAILABLE = True
except ImportError:  # pragma: no cover
    _YAML_AVAILABLE = False


@dataclass
class WorkflowNode:
    name: str
    type: str = "skill"
    skill: str = ""
    agent: str = ""
    args: dict[str, Any] = field(default_factory=dict)
    prompt: str = ""
    expr: str = ""
    depends_on: list[str] = field(default_factory=list)
    max_retries: int = 2
    timeout: float = 30.0


@dataclass
class WorkflowDef:
    name: str
    description: str = ""
    nodes: list[WorkflowNode] = field(default_factory=list)
    source: str = ""

    def validate(self) -> list[str]:
        errors: list[str] = []
        names = {n.name for n in self.nodes}
        if not names:
            errors.append("workflow has no nodes")
        for n in self.nodes:
            for dep in n.depends_on:
                if dep not in names:
                    errors.append(f"node '{n.name}' depends on unknown node '{dep}'")
        return errors


def _coerce_node(raw: dict, edges: list[list[str]]) -> WorkflowNode:
    name = raw.get("id") or raw.get("name")
    if not name:
        raise ValueError(f"workflow node missing 'id'/'name': {raw!r}")

    # args: prefer 'args', fall back to 'params'
    args = dict(raw.get("args") or raw.get("params") or {})

    # dependencies: depends_on + input_from + reverse edges
    depends_on: list[str] = list(raw.get("depends_on") or [])
    input_from = raw.get("input_from")
    if isinstance(input_from, str):
        depends_on.append(input_from)
    elif isinstance(input_from, list):
        depends_on.extend(input_from)
    for src, dst in edges or []:
        if dst == name and src not in depends_on:
            depends_on.append(src)

    node_type = raw.get("type", "skill")
    # canonical schema uses "agent" nodes
    agent = raw.get("agent", "")
    prompt = raw.get("prompt", "")

    return WorkflowNode(
        name=str(name),
        type="agent" if node_type == "agent" else node_type,
        skill=raw.get("skill", ""),
        agent=str(agent),
        args=args,
        prompt=prompt,
        expr=raw.get("expr", ""),
        depends_on=depends_on,
        max_retries=int(raw.get("max_retries", 2)),
        timeout=float(raw.get("timeout", 30.0)),
    )


def _parse_obj(data: dict) -> WorkflowDef:
    edges = [list(e) for e in data.get("edges", [])]
    nodes = [_coerce_node(n, edges) for n in data.get("nodes", [])]
    return WorkflowDef(
        name=data.get("name", "unnamed"),
        description=data.get("description", ""),
        nodes=nodes,
    )


def load_workflow(path: str | Path) -> WorkflowDef:
    """Load a workflow definition from YAML or JSON."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() in (".yaml", ".yml"):
        if not _YAML_AVAILABLE:
            raise RuntimeError("PyYAML required to load .yaml workflows (pip install pyyaml)")
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    wf = _parse_obj(data)
    if not wf.source:
        wf.source = str(p)
    return wf


def list_workflows(root: str | Path) -> list[str]:
    """List available workflow definition names under ``root``."""
    root = Path(root)
    names: list[str] = []
    if not root.exists():
        return names
    candidates = (
        sorted(root.rglob("*.yaml")) + sorted(root.rglob("*.yml")) + sorted(root.rglob("*.json"))
    )
    for p in candidates:
        try:
            wf = load_workflow(p)
            if wf.nodes:
                names.append(wf.name)
        except Exception as e:  # pragma: no cover
            logger = __import__("logging").getLogger(__name__)
            logger.debug("skip %s: %s", p, e)
    return names


def default_workflow_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "community" / "workflows"
