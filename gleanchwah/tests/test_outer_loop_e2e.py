"""Opt-in outer-loop (L1 -> L2) integration test on a REAL temporary git repo.

Unlike the unit tests (which inject a fake git runner), this test stands up a
genuine git repository and runs the *real* ``_git_run`` through the entire
outer loop:

    L1  crystallize + draft branch  (real git add / commit)
      -> L2  auto-apply + lineage audit (real git merge, push=False)

It therefore catches platform-specific ``git add`` behaviour that unit tests
with a fake runner cannot -- most importantly the Windows bug where absolute /
back-slash skill paths are silently ignored by ``git -C <root>``, producing an
EMPTY draft commit and a FALSE-POSITIVE L2 merge (merge_sha == before).

SKIPPED by default (it spawns real git + writes a temp repo). Enable with:

    GLEANCHWAH_RUN_E2E=1 pytest gleanchwah/tests/test_outer_loop_e2e.py

The real repo is never touched: the crystallized skill, the draft branch, the
merge, and the L1 report are all created inside the pytest ``tmp_path``.
"""

from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from gleanchwah.core.skills import SkillSystem
from gleanchwah.gep.lineage_audit import LineageAudit
from gleanchwah.learning.crystallizer import Crystallizer
from gleanchwah.learning.forage import l1 as l1_module
from gleanchwah.learning.forage.l1 import run_l1
from gleanchwah.learning.forage.l2 import run_l2


class FakeSandbox:
    """Constant-pass fake: no regression, so L1/L2 verification ACCEPTs."""

    def __call__(self) -> dict:
        return {
            "returncode": 0,
            "passed": 10,
            "failed": 0,
            "total": 10,
            "stdout": "10 passed",
            "stderr": "",
        }


class FakeSkillSystem(SkillSystem):
    """Minimal stand-in for the runtime SkillSystem (register/get)."""

    def __init__(self) -> None:
        # Skip the real DB-backed __init__ for offline tests.
        self._skills: dict[str, Any] = {}

    def register(self, skill) -> None:
        self._skills[skill.name] = skill

    def get(self, name: str):
        return self._skills.get(name)


def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


@pytest.mark.skipif(
    os.environ.get("GLEANCHWAH_RUN_E2E") != "1",
    reason="opt-in only: set GLEANCHWAH_RUN_E2E=1 to run the real outer-loop integration",
)
def test_outer_loop_l1_to_l2_real_git(tmp_path: Path, monkeypatch) -> None:
    # Keep the L1 report inside tmp_path -- never the real repo's docs/.
    monkeypatch.setattr(l1_module, "REPORT_DIR", tmp_path / "reports")

    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    _git("init", "-q", cwd=repo_root)
    _git("config", "user.email", "e2e@test", cwd=repo_root)
    _git("config", "user.name", "e2e", cwd=repo_root)
    (repo_root / "README.md").write_text("# e2e\n", "utf-8")
    _git("add", "README.md", cwd=repo_root)
    _git("commit", "-q", "-m", "baseline", cwd=repo_root)
    before = _git("rev-parse", "HEAD", cwd=repo_root)

    # Unique skill name so we never re-crystallize an already-tracked file.
    ts = datetime.now().strftime("%Y%m%dT%H%M%S")
    skill_name = f"forge-e2e-{ts}"

    crystal_dir = repo_root / "gleanchwah" / "skills" / "crystallized"
    forage_dir = crystal_dir / "forage_e2e"
    forage_dir.mkdir(parents=True, exist_ok=True)
    (forage_dir / f"{skill_name}.md").write_text(
        "---\n"
        f"name: {skill_name}\n"
        "description: e2e integration candidate\n"
        "category: forage\n"
        "version: 0.1.0\n"
        "source: gitee\n"
        "kind: code\n"
        "title: E2E Candidate\n"
        "source_url: https://gitee.com/demo/e2e\n"
        "candidate_patterns: lineage,rag\n"
        "---\n\n# e2e\n\n```python\ndef harvest():\n    return 'ok'\n```\n",
        "utf-8",
    )

    # 1) Real L1: crystallize + draft branch (no push). Real git, fake sandbox.
    res1 = run_l1(
        forage_dir=forage_dir,
        skill_system=FakeSkillSystem(),
        crystallizer=Crystallizer(skills_dir=crystal_dir),
        sandbox_runner=FakeSandbox(),
        draft_pr=True,
        repo_root=repo_root,
    )
    assert res1.verification["verdict"] == "ACCEPT"
    assert res1.pr["created"] is True

    # The draft commit MUST actually contain the crystallized skill file.
    # (This is exactly what the Windows absolute-path bug broke: an empty
    # commit with no files staged.)
    draft_show = _git("show", "--stat", "--oneline", res1.pr["commit"], cwd=repo_root)
    assert skill_name in draft_show, "draft commit is empty -- git add staged nothing"

    # 2) Real L2: auto-apply + lineage audit (no push).
    audit = LineageAudit(audit_file=tmp_path / "e2e_lineage.jsonl")
    res2 = run_l2(
        repo_root=repo_root,
        auto_apply=True,
        push=False,
        sandbox_runner=FakeSandbox(),
        audit=audit,
    )
    assert res2.found is True
    assert res2.branch is not None
    assert res2.branch.startswith("forage/l1-")
    assert res2.pre_merge.get("verdict") == "ACCEPT"
    assert res2.merge_sha is not None
    # CRITICAL: merge_sha must differ from `before` -- i.e. a REAL new commit
    # was merged, not a false-positive empty/self merge (the Windows bug).
    assert res2.merge_sha != before
    assert skill_name in (res2.applied or [])
