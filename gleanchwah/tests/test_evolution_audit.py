"""Tests for the evolution audit / lineage tracing (GEP)."""

from __future__ import annotations

from pathlib import Path

from gleanchwah.gep.lineage_audit import (
    STAGE_APPLIED,
    STAGE_CRYSTALLIZED,
    STAGE_FORAGED,
    STAGE_ROLLED_BACK,
    LineageAudit,
    LineageRecord,
)


def test_record_and_history(tmp_path: Path) -> None:
    audit = LineageAudit(tmp_path / "lineage.jsonl")
    audit.record(skill_name="foo", stage=STAGE_FORAGED, origin_url="https://x/1")
    audit.record(skill_name="foo", stage=STAGE_CRYSTALLIZED, commit_sha="abc")
    audit.record(skill_name="foo", stage=STAGE_APPLIED, commit_sha="def")
    audit.record(skill_name="bar", stage=STAGE_APPLIED, commit_sha="ghi")

    foo = audit.history("foo")
    assert [r.stage for r in foo] == [STAGE_FORAGED, STAGE_CRYSTALLIZED, STAGE_APPLIED]
    assert foo[-1].commit_sha == "def"
    assert audit.history("bar")[0].commit_sha == "ghi"
    assert audit.history("nope") == []


def test_summary(tmp_path: Path) -> None:
    audit = LineageAudit(tmp_path / "lineage.jsonl")
    for sn in ("a", "b", "a"):
        audit.record(skill_name=sn, stage=STAGE_APPLIED)
    s = audit.summary()
    assert s["total_records"] == 3
    assert s["unique_skills"] == 2
    assert s["by_stage"][STAGE_APPLIED] == 3


def test_rolled_back_stage(tmp_path: Path) -> None:
    audit = LineageAudit(tmp_path / "lineage.jsonl")
    audit.record(skill_name="x", stage=STAGE_APPLIED, commit_sha="1")
    audit.record(
        skill_name="x", stage=STAGE_ROLLED_BACK, commit_sha="1", note="post-merge regression"
    )
    recs = audit.history("x")
    assert recs[-1].stage == STAGE_ROLLED_BACK
    assert recs[-1].note == "post-merge regression"


def test_append_only_file(tmp_path: Path) -> None:
    p = tmp_path / "lineage.jsonl"
    a1 = LineageAudit(p)
    a1.record(skill_name="z", stage=STAGE_FORAGED)
    a2 = LineageAudit(p)
    a2.record(skill_name="z", stage=STAGE_APPLIED)
    # Both writes landed in the same file.
    assert len(a2.all()) == 2


def test_lineage_record_roundtrip() -> None:
    r = LineageRecord(ts="t", skill_name="s", stage=STAGE_APPLIED, source="web")
    again = LineageRecord(**__import__("json").loads(r.to_jsonl()))
    assert again.skill_name == "s" and again.source == "web"
