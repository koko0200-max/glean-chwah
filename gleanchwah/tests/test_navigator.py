"""Tests for P3.1 navigator: playbooks, selector, todo graph."""

from __future__ import annotations

from gleanchwah.engine.navigator import (
    Playbook,
    TodoGraph,
    get_playbook,
    list_playbooks,
    select_playbook,
)


def test_default_playbooks_registered():
    ids = list_playbooks()
    assert "pb_diagnose_anomaly" in ids
    assert "pb_root_cause" in ids
    assert "pb_forecast_review" in ids


def test_select_playbook_by_signal():
    pb = select_playbook("销售额下降的根因定位")
    assert pb is not None
    assert pb.id == "pb_root_cause"

    pb2 = select_playbook("检测到异常")
    assert pb2 is not None
    assert pb2.id == "pb_diagnose_anomaly"


def test_select_playbook_anomaly():
    pb = select_playbook("detect anomaly in server latency")
    assert pb is not None
    assert "anomaly" in pb.id


def test_select_playbook_nomatch():
    assert select_playbook("zzz no signal here") is None


def test_playbook_yaml_roundtrip(tmp_path):
    pb = get_playbook("pb_diagnose_anomaly")
    text = pb.to_yaml()
    p2 = Playbook.from_yaml(text)
    assert p2.id == pb.id
    assert len(p2.steps) == len(pb.steps)


def test_todo_graph_dependency_order():
    tg = TodoGraph(get_playbook("pb_diagnose_anomaly"))
    ready = [n.step.id for n in tg.next_ready()]
    assert "s1" in ready  # first step has no deps
    assert "s2" not in ready  # depends on s1
    tg.complete("s1")
    ready = [n.step.id for n in tg.next_ready()]
    assert "s2" in ready
    for n in list(tg.nodes):
        tg.complete(n)
    assert tg.is_complete()


def test_todo_blocked():
    tg = TodoGraph(get_playbook("pb_diagnose_anomaly"))
    tg.complete("s1")
    tg.complete("s2", blocked=True)
    assert tg.nodes["s2"].status == "blocked"
