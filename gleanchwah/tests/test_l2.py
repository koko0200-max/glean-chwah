"""Tests for the L2 auto-apply stage (outer self-evolution loop).

These use a real throwaway git repo so the merge / rollback mechanics are
exercised for real; the test runner is injected so verdicts stay deterministic.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from gleanchwah.gep.lineage_audit import STAGE_APPLIED, STAGE_ROLLED_BACK, LineageAudit
from gleanchwah.learning.forage.l2 import run_l2


def _git(root: Path, *args: str, **kw) -> dict:
    r = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, timeout=60, **kw
    )
    return {"returncode": r.returncode, "stdout": r.stdout, "stderr": r.stderr}


def _init_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "test@glean.local")
    _git(root, "config", "user.name", "Glean Test")
    (root / "README.md").write_text("# repo\n", "utf-8")
    _git(root, "add", "README.md")
    _git(root, "commit", "-q", "-m", "init")
    return root


def _write_skill(root: Path, name: str, branch: str) -> None:
    _git(root, "checkout", "-q", "-b", branch)
    d = root / "gleanchwah" / "skills" / "crystallized"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.md").write_text(
        "---\n"
        f"name: {name}\n"
        "description: demo\n"
        "category: forage\n"
        "version: 1.0.0\n"
        "---\n\n"
        "Foraged candidate skill derived from: Example Article\n"
        "Source: https://example.com/article\n"
        "Kind: pattern | Origin: web\n\n"
        "Some reusable instructions.\n",
        "utf-8",
    )
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", f"crystallize {name}")
    _git(root, "checkout", "-q", "master")


def _accept_runner():
    return {
        "returncode": 0,
        "passed": 5,
        "failed": 0,
        "total": 5,
        "stdout": "5 passed",
        "stderr": "",
        "verdict": "ACCEPT",
        "baseline_passed": 5,
        "baseline_total": 5,
        "after_passed": 5,
        "after_total": 5,
        "pass_rate_delta": 0.0,
        "regression": False,
    }


def test_l2_applies_draft_branch(tmp_path: Path) -> None:
    root = _init_repo(tmp_path)
    _write_skill(root, "demo-skill", "forage/l1-20260101T000000Z")

    audit = LineageAudit(tmp_path / "lineage.jsonl")
    res = run_l2(root, sandbox_runner=_accept_runner, audit=audit)

    assert res.found is True
    assert res.pre_merge["verdict"] == "ACCEPT"
    assert res.post_merge["verdict"] == "ACCEPT"
    assert res.applied == ["demo-skill"]
    assert res.rolled_back == []
    assert res.pushed is False  # never auto-push
    assert res.error is None

    # master now contains the skill file.
    assert (root / "gleanchwah" / "skills" / "crystallized" / "demo-skill.md").exists()
    # lineage recorded both crystallized + applied.
    hist = audit.history("demo-skill")
    stages = [h.stage for h in hist]
    assert STAGE_APPLIED in stages
    assert hist[-1].origin_url == "https://example.com/article"
    assert hist[-1].source == "web"


def test_l2_rolls_back_on_post_merge_regression(tmp_path: Path) -> None:
    root = _init_repo(tmp_path)
    _write_skill(root, "risky-skill", "forage/l1-20260101T000000Z")

    # verify() calls the runner twice (baseline + after).
    # calls 1-2 = pre-merge (ACCEPT), call 3 = post baseline (ACCEPT, passed 5),
    # call 4 = post after (REJECT, passed 3 < 5 -> regression) -> roll back.
    calls = {"n": 0}

    def runner():
        calls["n"] += 1
        if calls["n"] <= 3:
            return _accept_runner()
        return {
            **_accept_runner(),
            "verdict": "REJECT",
            "regression": True,
            "passed": 3,
            "failed": 2,
            "after_passed": 3,
            "after_total": 5,
        }

    audit = LineageAudit(tmp_path / "lineage.jsonl")
    res = run_l2(root, sandbox_runner=runner, audit=audit)

    assert res.post_merge["verdict"] == "REJECT"
    assert res.rolled_back == ["risky-skill"]
    # master reverted to green state: skill file gone.
    assert not (root / "gleanchwah" / "skills" / "crystallized" / "risky-skill.md").exists()
    # draft branch preserved for human inspection.
    assert (
        _git(root, "rev-parse", "--verify", "refs/heads/forage/l1-20260101T000000Z")["returncode"]
        == 0
    )
    # lineage marked rolled_back.
    assert audit.history("risky-skill")[-1].stage == STAGE_ROLLED_BACK


def test_l2_no_draft_branch(tmp_path: Path) -> None:
    root = _init_repo(tmp_path)  # no forage/l1-* branch
    res = run_l2(root, sandbox_runner=_accept_runner)
    assert res.found is False
    assert "no draft branch" in (res.error or "")


def test_l2_dry_run_does_not_merge(tmp_path: Path) -> None:
    root = _init_repo(tmp_path)
    _write_skill(root, "dry-skill", "forage/l1-20260101T000000Z")
    before = _git(root, "rev-parse", "HEAD")["stdout"].strip()

    res = run_l2(root, auto_apply=False, sandbox_runner=_accept_runner)
    assert res.error and "dry-run" in res.error
    after = _git(root, "rev-parse", "HEAD")["stdout"].strip()
    assert before == after  # master unchanged
    assert res.applied == []


def test_l2_explicit_branch_not_found(tmp_path: Path) -> None:
    root = _init_repo(tmp_path)
    res = run_l2(root, branch="forage/l1-missing", sandbox_runner=_accept_runner)
    assert res.found is False
    assert "not found" in (res.error or "")


def test_l2_explicit_branch_override(tmp_path: Path) -> None:
    root = _init_repo(tmp_path)
    _write_skill(root, "explicit-skill", "forage/l1-custom")
    audit = LineageAudit(tmp_path / "lineage.jsonl")
    res = run_l2(root, branch="forage/l1-custom", sandbox_runner=_accept_runner, audit=audit)
    assert res.branch == "forage/l1-custom"
    assert res.applied == ["explicit-skill"]
