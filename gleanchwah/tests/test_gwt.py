"""Tests for the GWT cognitive core."""

from __future__ import annotations

import pytest

from gleanchwah.gwt.attention import AttentionSelector
from gleanchwah.gwt.hub import GlobalBroadcastHub
from gleanchwah.gwt.models import ContentType, GlobalWorkspaceState, WorkspaceContent
from gleanchwah.gwt.scheduler import CycleScheduler
from gleanchwah.gwt.specialist import (
    CodeSpecialist,
    DocSpecialist,
    PlannerSpecialist,
    ReviewSpecialist,
)
from gleanchwah.gwt.workspace import GlobalWorkspace


@pytest.fixture
def specialists() -> list:
    return [
        CodeSpecialist(),
        DocSpecialist(),
        PlannerSpecialist(),
        ReviewSpecialist(),
    ]


@pytest.fixture
def sample_query() -> WorkspaceContent:
    return WorkspaceContent(
        content_type=ContentType.USER_QUERY,
        source="user",
        payload={"query": "refactor the add method", "text": "refactor the add method"},
        salience=0.9,
    )


def test_specialist_relevance(specialists, sample_query):
    ids = {s.specialist_id: s for s in specialists}
    assert ids["code"].relevance(sample_query) > 0.5
    assert ids["planner"].relevance(sample_query) < 0.3
    assert ids["doc"].relevance(sample_query) < 0.5


def test_attention_selector(specialists):
    plan_query = WorkspaceContent(
        content_type=ContentType.USER_QUERY,
        source="user",
        payload={
            "query": "how to refactor the add method step by step",
            "text": "how to refactor the add method step by step",
        },
        salience=0.9,
    )
    selector = AttentionSelector(threshold=0.2, max_winners=3)
    selected, active = selector.select([plan_query], specialists)

    assert len(selected) == 1
    assert selected[0].content_id == plan_query.content_id

    active_ids = {s.specialist_id for s in active}
    assert "code" in active_ids
    assert "planner" in active_ids


def test_attention_boost(specialists):
    selector = AttentionSelector()
    content = WorkspaceContent(
        content_type=ContentType.USER_QUERY,
        source="user",
        payload={"query": "", "text": "plan the roadmap"},
        salience=0.3,
    )
    selector.boost([content], "plan roadmap")
    assert content.salience > 0.3


def test_broadcast_hub():
    hub = GlobalBroadcastHub()
    content = WorkspaceContent(
        content_type=ContentType.OBSERVATION,
        source="test",
        payload={"message": "hello"},
    )
    summary = hub.broadcast("c1", [content], ["code", "planner"])

    assert summary["cycle_id"] == "c1"
    assert summary["content_count"] == 1
    assert "code" in summary["active_specialists"]
    assert hub.last(1)[0]["cycle_id"] == "c1"


@pytest.mark.asyncio
async def test_scheduler_run_once(specialists, sample_query):
    selector = AttentionSelector(threshold=0.2)
    hub = GlobalBroadcastHub()
    scheduler = CycleScheduler(
        selector=selector,
        hub=hub,
        specialists=specialists,
        cycle_period_ms=50,
        max_cycles=1,
    )

    cycle = await scheduler.run_once([sample_query])

    assert cycle.cycle_id
    assert cycle.duration_ms >= 0
    assert "code" in cycle.active_specialists
    assert any(r.specialist_id == "code" for r in cycle.results)
    assert cycle.broadcast_summary["content_count"] == 1


@pytest.mark.asyncio
async def test_global_workspace_think():
    workspace = GlobalWorkspace(max_cycles=2)
    cycles = await workspace.think("how do I refactor the add method?")

    assert len(cycles) >= 1
    assert workspace.snapshot().cycles
    assert workspace.last_result() is not None
    assert any("code" in c.active_specialists for c in cycles)


def test_workspace_reset():
    workspace = GlobalWorkspace(max_cycles=1)
    workspace.add_content(
        WorkspaceContent(
            content_type=ContentType.USER_QUERY,
            source="user",
            payload={"query": "test"},
        )
    )
    assert len(workspace.snapshot().contents) == 1
    workspace.reset()
    assert len(workspace.snapshot().contents) == 0


def test_state_serialization_round_trip():
    workspace = GlobalWorkspace(max_cycles=1)
    workspace.add_content(
        WorkspaceContent(
            content_type=ContentType.USER_QUERY,
            source="user",
            payload={"query": "test"},
        )
    )
    state = workspace.snapshot()
    data = state.to_dict()
    restored = GlobalWorkspaceState.from_dict(data)
    assert restored.workspace_id == state.workspace_id
    assert len(restored.contents) == len(state.contents)
    assert restored.contents[0].source == "user"
