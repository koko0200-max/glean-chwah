"""Tests for the workflow engine (DAG + retry + persistence)."""

from pathlib import Path

import pytest

from gleanchwah.workflow import WorkflowEngine, list_workflows, load_workflow, run_workflow
from gleanchwah.workflow.parser import default_workflow_dir

WF_YAML = """
name: test-wf
description: unit test workflow
nodes:
  - name: calc
    type: skill
    skill: calculator
    args: {expression: "6 * 7"}
  - name: transform
    type: transform
    expr: "42 + 1"
    depends_on: [calc]
  - name: summarize
    type: prompt
    prompt: "result={{ calc.output }}"
    depends_on: [calc, transform]
"""

CYCLIC = """
name: cyc
nodes:
  - name: a
    type: log
    depends_on: [b]
  - name: b
    type: log
    depends_on: [a]
"""


def _write(tmp: Path, content: str, name: str = "wf.yaml") -> Path:
    p = tmp / name
    p.write_text(content, encoding="utf-8")
    return p


@pytest.mark.asyncio
async def test_run_calcs_and_persists(tmp_path):
    wf = _write(tmp_path, WF_YAML)
    engine = WorkflowEngine(store_dir=tmp_path / "runs")
    result = await engine.run(load_workflow(wf))
    assert result.success
    assert "calc" in result.node_status and result.node_status["calc"] == "success"
    assert result.node_status["summarize"] == "success"
    # persistence
    runs = engine.list_runs()
    assert any(r.workflow == "test-wf" and r.status == "success" for r in runs)


@pytest.mark.asyncio
async def test_cycle_detection(tmp_path):
    wf = _write(tmp_path, CYCLIC, "cyc.yaml")
    defn = load_workflow(wf)
    engine = WorkflowEngine(store_dir=tmp_path / "runs")
    with pytest.raises(ValueError):
        await engine.run(defn)


def test_list_workflows_finds_builtin():
    names = list_workflows(default_workflow_dir())
    assert "data-quality-pipeline" in names


@pytest.mark.asyncio
async def test_run_workflow_helper(tmp_path):
    wf = _write(tmp_path, WF_YAML)
    result = await run_workflow(wf, store_dir=tmp_path / "runs")
    assert result.success
