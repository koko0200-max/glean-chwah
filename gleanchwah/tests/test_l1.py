"""Tests for the L1 sandbox self-verification stage (outer loop).

Fully offline: a fake SkillSystem, fake sandbox test runner, and fake git
runner are injected. One test also exercises the REAL runtime SkillSystem to
prove the crystallize→reuse bridge works end-to-end.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import gleanchwah.learning.forage.l1 as _l1_module
from gleanchwah.core.skills import SkillSystem
from gleanchwah.learning.forage.l1 import (
    discover_candidates,
    note_to_reflection,
    run_l1,
)


@pytest.fixture(autouse=True)
def _redirect_report_dir(tmp_path: Path, monkeypatch) -> None:
    """Keep L1 report writes out of the real repo's docs/ tree.

    `_write_report` runs unconditionally inside `run_l1`, so every test that
    exercises `run_l1` would otherwise drop an untracked `L1_REPORT_*.md`
    into the real `docs/`. Redirect the module-global `REPORT_DIR` to a
    tmp dir for the whole module.
    """
    monkeypatch.setattr(_l1_module, "REPORT_DIR", tmp_path)


class FakeSkillSystem(SkillSystem):
    """Minimal stand-in for the runtime SkillSystem (register/get)."""

    def __init__(self) -> None:
        # Skip the real DB-backed __init__ for offline tests.
        self._skills: dict[str, Any] = {}

    def register(self, skill) -> None:
        self._skills[skill.name] = skill

    def get(self, name: str):
        return self._skills.get(name)


class FakeSandbox:
    """Stateful fake: returns `after` pass count lower to force regression."""

    def __init__(self, baseline: int = 10, after: int = 10) -> None:
        self._calls = 0
        self._baseline = baseline
        self._after = after

    def __call__(self) -> dict:
        self._calls += 1
        passed = self._after if self._calls > 1 else self._baseline
        return {
            "returncode": 0,
            "passed": passed,
            "failed": 0,
            "total": passed,
            "stdout": f"{passed} passed",
            "stderr": "",
        }


def _fake_git(plan: dict):
    def _run(args: list[str]) -> dict:
        cmd = args[1:]  # args[0] is repo_root
        if cmd[:2] == ["checkout", "-b"]:
            plan["branch"] = cmd[2]
            return {"returncode": 0, "stdout": "", "stderr": ""}
        if cmd[0] == "add":
            plan["added"] = cmd[1:]
            return {"returncode": 0, "stdout": "", "stderr": ""}
        if cmd[0] == "commit":
            return {"returncode": 0, "stdout": "", "stderr": ""}
        if cmd == ["rev-parse", "HEAD"]:
            return {"returncode": 0, "stdout": "deadbeef\n", "stderr": ""}
        return {"returncode": 0, "stdout": "", "stderr": ""}

    return _run


def _write_foraged_note(d: Path, name: str = "forage-wechat-demo") -> Path:
    d.mkdir(parents=True, exist_ok=True)
    note = d / f"{name}.md"
    note.write_text(
        "---\n"
        f"name: {name}\n"
        "description: Foraged from wechat — candidate pattern for GleanChwah\n"
        "category: forage\n"
        "version: 0.1.0\n"
        "source: wechat\n"
        "kind: article\n"
        "title: Demo Article\n"
        "source_url: https://mp.weixin.qq.com/s/demo\n"
        "language: zh\n"
        "foraged_at: 20260727T000000Z\n"
        "candidate_patterns: lineage,skill,rag,自进化\n"
        "---\n\n# demo\n\nbody text about self-evolution.\n",
        "utf-8",
    )
    return note


def test_discover_and_reflection(tmp_path: Path) -> None:
    note = _write_foraged_note(tmp_path / "forage_x")
    found = discover_candidates(tmp_path / "forage_x")
    assert found == [note]
    ref = note_to_reflection(note)
    assert ref["skill_name"] == "forage-wechat-demo"
    assert "lineage" in ref["related_tools"]
    assert ref["category"] == "forage"


def test_run_l1_accepts_without_regression(tmp_path: Path) -> None:
    _write_foraged_note(tmp_path / "forage_x")
    ss = FakeSkillSystem()
    res = run_l1(
        forage_dir=tmp_path / "forage_x",
        skill_system=ss,
        sandbox_runner=FakeSandbox(baseline=10, after=10),
    )
    assert res.verification["verdict"] == "ACCEPT"
    assert res.verification["all_registered"] is True
    assert len(res.candidates) == 1
    assert res.candidates[0]["registered"] is True
    assert ss.get("forage-wechat-demo") is not None


def test_run_l1_rejects_on_regression(tmp_path: Path) -> None:
    _write_foraged_note(tmp_path / "forage_x")
    ss = FakeSkillSystem()
    res = run_l1(
        forage_dir=tmp_path / "forage_x",
        skill_system=ss,
        sandbox_runner=FakeSandbox(baseline=10, after=7),
    )
    assert res.verification["verdict"] == "REJECT"
    assert res.verification["regression"] is True


def test_run_l1_draft_pr_not_pushed(tmp_path: Path) -> None:
    _write_foraged_note(tmp_path / "forage_x")
    plan: dict = {}
    res = run_l1(
        forage_dir=tmp_path / "forage_x",
        skill_system=FakeSkillSystem(),
        sandbox_runner=FakeSandbox(baseline=10, after=10),
        draft_pr=True,
        git_runner=_fake_git(plan),
    )
    assert res.pr["created"] is True
    assert res.pr["pushed"] is False
    assert plan["branch"].startswith("forage/l1-")
    assert res.pr["commit"] == "deadbeef"
    # Report must land in tmp_path (autouse fixture), never in the real docs/.
    assert res.report_path is not None
    assert str(tmp_path) in res.report_path


def test_create_draft_pr_uses_repo_relative_paths(tmp_path: Path) -> None:
    """Windows regression guard: `git add` must receive repo-relative
    forward-slash paths, NOT absolute / back-slash paths.

    Git-Bash silently ignores absolute and back-slash paths under
    `git -C <root>`, yielding an empty commit and a false-positive L2 merge
    (merge_sha == before). This test locks the conversion in place.
    """
    from gleanchwah.learning.forage.l1 import _create_draft_pr

    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    abs_file = repo_root / "gleanchwah" / "skills" / "crystallized" / "demo.md"
    abs_file.parent.mkdir(parents=True, exist_ok=True)
    abs_file.write_text("# demo\n", "utf-8")

    plan: dict = {}
    pr = _create_draft_pr(
        repo_root,
        "20260727T000000Z",
        [str(abs_file.resolve())],  # absolute, OS-native separators
        {"verdict": "ACCEPT", "pass_rate_delta": 0.0},
        git_runner=_fake_git(plan),
    )
    assert pr["created"] is True
    added = plan.get("added", [])
    assert len(added) == 1
    rel = added[0]
    # Repo-relative and forward-slash — never absolute or back-slash.
    assert "\\" not in rel
    assert not Path(rel).is_absolute()
    assert rel == "gleanchwah/skills/crystallized/demo.md"


def test_run_l1_bridges_real_skill_system(tmp_path: Path) -> None:
    """Prove the crystallize→reuse gap is closed with the real runtime SS."""
    from gleanchwah.core.skills import SkillSystem
    from gleanchwah.learning.crystallizer import Crystallizer

    _note = _write_foraged_note(tmp_path / "forage_x")
    crystal_dir = tmp_path / "crystal"
    ss = SkillSystem(db_path=tmp_path / "skills.db")
    cr = Crystallizer(skills_dir=crystal_dir)
    res = run_l1(
        forage_dir=tmp_path / "forage_x",
        skill_system=ss,
        crystallizer=cr,
        sandbox_runner=FakeSandbox(baseline=5, after=5),
    )
    assert res.verification["all_registered"] is True
    # The skill is discoverable via the runtime SkillSystem.
    assert ss.get("forage-wechat-demo") is not None
    # Round-trip: scan_directory reloads it from disk.
    ss2 = SkillSystem(db_path=tmp_path / "skills2.db")
    n = ss2.scan_directory(crystal_dir)
    assert n >= 1
    assert any(s.name == "forage-wechat-demo" for s in ss2.list())


def test_run_l1_blocks_on_quality_gate_reject(tmp_path: Path) -> None:
    """A candidate carrying a leaked secret must NOT be crystallized."""
    note = tmp_path / "forage_x" / "forage-wechat-leaky.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(
        "---\n"
        "name: forage-wechat-leaky\n"
        "description: leaky\n"
        "category: forage\n"
        "version: 0.1.0\n"
        "source: wechat\n"
        "kind: article\n"
        "title: Leaky\n"
        "source_url: https://mp.weixin.qq.com/s/leak\n"
        "language: zh\n"
        "foraged_at: 20260727T000000Z\n"
        "candidate_patterns: lineage\n"
        "---\n\n# leaky\n\naccess_token = 'abcdefghijklmnopqrstuvwxyz012345'\n",
        "utf-8",
    )
    ss = FakeSkillSystem()
    res = run_l1(
        forage_dir=tmp_path / "forage_x",
        skill_system=ss,
        sandbox_runner=FakeSandbox(baseline=10, after=10),
    )
    assert len(res.candidates) == 1
    assert res.candidates[0]["gate"] == "REJECT"
    assert res.candidates[0]["registered"] is False
    assert ss.get("forage-wechat-leaky") is None


def test_run_l1_code_context_enriches_skill(tmp_path: Path) -> None:
    """code_context=True attaches a blast-radius summary for code blocks."""
    from gleanchwah.learning.crystallizer import Crystallizer

    d = tmp_path / "forage_x"
    d.mkdir()
    note = d / "forage-code.md"
    note.write_text(
        "---\n"
        "name: forage-code\n"
        "description: code candidate\n"
        "category: forage\n"
        "version: 0.1.0\n"
        "source: gitee\n"
        "kind: code\n"
        "title: Code Candidate\n"
        "source_url: https://gitee.com/x/y\n"
        "candidate_patterns: lineage\n"
        "---\n\n# code\n\n```python\ndef foo():\n    bar()\n\ndef bar():\n    pass\n```\n",
        "utf-8",
    )
    crystal = tmp_path / "crystal"
    ss = FakeSkillSystem()
    _res = run_l1(
        forage_dir=d,
        skill_system=ss,
        crystallizer=Crystallizer(skills_dir=crystal),
        code_context=True,
        sandbox_runner=FakeSandbox(baseline=5, after=5),
    )
    sk = ss.get("forage-code")
    assert sk is not None
    assert "blast-radius" in sk.instructions


class FakeAgentSim:
    """Injectable stand-in for ``AgentSim.simulate`` returning a verdict-like."""

    def __init__(self, passed: bool = True, score: float = 0.9, concerns=None) -> None:
        self._passed = passed
        self._score = score
        self._concerns = concerns or []
        self.calls = 0

    def simulate(self, skill_text: str, ctx=None):
        self.calls += 1
        return SimpleNamespace(
            passed=self._passed,
            score=self._score,
            concerns=self._concerns,
            roles=[],
            notes=[],
        )


def test_run_l1_agent_sim_rejects_blocks_crystallize(tmp_path: Path) -> None:
    """AgentSim REJECT keeps the candidate out of the runtime SkillSystem."""
    _write_foraged_note(tmp_path / "forage_x")
    ss = FakeSkillSystem()
    sim = FakeAgentSim(passed=False, score=0.3, concerns=["too thin per critic"])
    res = run_l1(
        forage_dir=tmp_path / "forage_x",
        skill_system=ss,
        sandbox_runner=FakeSandbox(baseline=10, after=10),
        agent_sim=sim,
    )
    assert sim.calls == 1
    assert len(res.candidates) == 1
    assert res.candidates[0]["gate"] == "AGENT_SIM_REJECT"
    assert res.candidates[0]["registered"] is False
    assert res.candidates[0]["agent_sim_score"] == 0.3
    assert ss.get("forage-wechat-demo") is None


def test_run_l1_agent_sim_accepts_crystallizes(tmp_path: Path) -> None:
    """AgentSim ACCEPT leaves the default crystallization path intact."""
    _write_foraged_note(tmp_path / "forage_x")
    ss = FakeSkillSystem()
    sim = FakeAgentSim(passed=True, score=0.85)
    res = run_l1(
        forage_dir=tmp_path / "forage_x",
        skill_system=ss,
        sandbox_runner=FakeSandbox(baseline=10, after=10),
        agent_sim=sim,
    )
    assert len(res.candidates) == 1
    assert res.candidates[0]["gate"] == "PASS"
    assert res.candidates[0]["registered"] is True
    assert ss.get("forage-wechat-demo") is not None


def test_run_l1_default_no_agent_sim_unchanged(tmp_path: Path) -> None:
    """Default L1 (no AgentSim injected/enabled) does not gate on AgentSim."""
    _write_foraged_note(tmp_path / "forage_x")
    ss = FakeSkillSystem()
    res = run_l1(
        forage_dir=tmp_path / "forage_x",
        skill_system=ss,
        sandbox_runner=FakeSandbox(baseline=10, after=10),
    )
    assert len(res.candidates) == 1
    assert res.candidates[0]["gate"] == "PASS"
    assert res.candidates[0]["registered"] is True
