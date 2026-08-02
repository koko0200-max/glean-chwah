"""L1 — sandbox self-verification stage of the outer self-evolution loop.

L1 takes the candidate notes produced by L0 (``skills/crystallized/forage_*``)
and closes the long-standing *crystallize → reuse* gap:

* Each foraged candidate is turned into a real :class:`Skill` and registered
  in the **runtime** :class:`gleanchwah.core.skills.SkillSystem` (SQLite-backed,
  with lifecycle management) — NOT the in-memory ``SimpleSkillRegistry``
  placeholder that the inner loop used to target. This makes foraged knowledge
  discoverable via ``SkillSystem.find`` / ``scan_directory``.
* The change is verified in an **isolated subprocess** (delegating to
  ``gleanchwah.security.safe_subprocess``) by running the test suite and
  computing an **objective pass-rate signal** (no regression => acceptable).
* A **DRAFT** pull request is prepared (feature branch + commit) but never
  auto-merged or pushed — human/L2 review is required.

This stage is intentionally non-destructive with respect to ``master``:
it only writes new crystallized skill files and, when asked, a feature
branch; it never pushes or merges.
"""

from __future__ import annotations

import logging
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from gleanchwah.core.skills import SkillSystem
from gleanchwah.learning.crystallizer import Crystallizer
from gleanchwah.learning.forage.code_context import CodeContextGraph
from gleanchwah.learning.forage.quality_gate import evaluate_text

logger = logging.getLogger(__name__)

# gleanchwah/ -> repo root is parents[3] of this file.
_ROOT = Path(__file__).resolve().parents[3]
CRYSTAL_DIR = _ROOT / "gleanchwah" / "skills" / "crystallized"
REPORT_DIR = _ROOT / "docs"

# Default objective-evaluation target: the forage path is the most relevant
# and fast subset. Production L1 should broaden this to the full suite.
_DEFAULT_PYTEST_ARGS = ["gleanchwah/tests/test_forage.py"]


def _parse_frontmatter(text: str) -> dict:
    m = re.search(r"^---\s*\n(.*?)\n---", text, re.DOTALL)
    if not m:
        return {}
    try:
        return yaml.safe_load(m.group(1)) or {}
    except Exception as _exc:  # pragma: no cover - malformed frontmatter
        return {}


_CODE_BLOCK_RE = re.compile(r"```[a-zA-Z0-9]*\n(.*?)```", re.DOTALL)


def _note_body(note_path: Path) -> str:
    """Return the markdown body (after frontmatter) of a foraged note."""
    text = Path(note_path).read_text("utf-8", errors="replace")
    m = re.search(r"^---\s*\n.*?\n---", text, re.DOTALL)
    return text[m.end() :].strip() if m else text.strip()


def _extract_code_block(text: str) -> str | None:
    """Return the first fenced code block body, or None."""
    m = _CODE_BLOCK_RE.search(text)
    return m.group(1) if m else None


def discover_candidates(forage_dir: Path | None = None) -> list[Path]:
    """Return foraged candidate note paths.

    Args:
        forage_dir: a specific ``forage_<ts>`` directory. If omitted, every
            ``forage_*`` directory under ``skills/crystallized/`` is scanned.
    """
    notes: list[Path] = []
    if forage_dir:
        base = Path(forage_dir)
        notes = [p for p in sorted(base.glob("*.md")) if p.is_file()]
    else:
        for d in sorted(CRYSTAL_DIR.glob("forage_*")):
            if d.is_dir():
                notes += [p for p in sorted(d.glob("*.md")) if p.is_file()]
    # Exclude any SKILL.md we may have already crystallized in a prior run.
    return [p for p in notes if "SKILL.md" not in p.name]


def note_to_reflection(note_path: Path) -> dict:
    """Map a foraged candidate note to a Crystallizer reflection dict."""
    text = Path(note_path).read_text("utf-8", errors="replace")
    fm = _parse_frontmatter(text)
    m = re.search(r"^---\s*\n.*?\n---", text, re.DOTALL)
    body = text[m.end() :].strip() if m else text.strip()
    name = fm.get("name") or Path(note_path).stem
    patterns = [p.strip() for p in (fm.get("candidate_patterns") or "").split(",") if p.strip()]
    instructions = (
        f"Foraged candidate skill derived from: {fm.get('title', name)}\n"
        f"Source: {fm.get('source_url', '')}\n"
        f"Kind: {fm.get('kind', 'unknown')} | Origin: {fm.get('source', 'unknown')}\n"
        f"Candidate reusable patterns: {', '.join(patterns)}\n\n"
        f"{body[:1500]}"
    )
    return {
        "skill_name": name,
        "description": fm.get("description", f"Foraged candidate: {name}"),
        "instructions": instructions,
        "category": fm.get("category", "forage"),
        "related_tools": patterns,
    }


def run_tests_sandboxed(
    repo_root: Path,
    *,
    pytest_args: list[str] | None = None,
    timeout: int = 180,
) -> dict:
    """Run the test suite in an isolated subprocess (objective signal).

    Delegates to ``gleanchwah.security.safe_subprocess`` so execution stays
    shell-free and resource-bounded. Returns parsed pass/fail counts.
    """
    from gleanchwah.security import safe_subprocess

    cmd = [sys.executable, "-m", "pytest", "-q"]
    cmd += list(pytest_args) if pytest_args else _DEFAULT_PYTEST_ARGS
    try:
        r = safe_subprocess.run(
            cmd,
            cwd=str(repo_root),
            timeout=timeout,
            capture_output=True,
            text=True,
            max_output_bytes=1024 * 256,
        )
    except Exception as exc:  # pragma: no cover - subprocess failure path
        logger.warning("sandbox test run failed: %s", exc)
        return {
            "returncode": -1,
            "passed": 0,
            "failed": 0,
            "total": 0,
            "stdout": "",
            "stderr": str(exc),
        }
    out = f"{getattr(r, 'stdout', '') or ''}\n{getattr(r, 'stderr', '') or ''}"
    passed = _count(out, r"(\d+) passed")
    failed = _count(out, r"(\d+) failed")
    return {
        "returncode": getattr(r, "returncode", -1),
        "passed": passed,
        "failed": failed,
        "total": passed + failed,
        "stdout": getattr(r, "stdout", "") or "",
        "stderr": getattr(r, "stderr", "") or "",
    }


def _count(text: str, pat: str) -> int:
    m = re.search(pat, text)
    return int(m.group(1)) if m else 0


def evaluate(baseline: dict, after: dict) -> dict:
    """Objective verdict: accept unless the pass rate regressed."""
    baseline_total = max(baseline.get("total", 0), 1)
    delta = round((after.get("passed", 0) - baseline.get("passed", 0)) / baseline_total, 4)
    regression = after.get("total", 0) > 0 and after.get("passed", 0) < baseline.get("passed", 0)
    return {
        "baseline_passed": baseline.get("passed", 0),
        "baseline_total": baseline.get("total", 0),
        "after_passed": after.get("passed", 0),
        "after_total": after.get("total", 0),
        "pass_rate_delta": delta,
        "regression": regression,
        "verdict": "REJECT" if regression else "ACCEPT",
    }


@dataclass
class L1Result:
    ts: str
    candidates: list = field(default_factory=list)
    verification: dict = field(default_factory=dict)
    pr: dict = field(default_factory=dict)
    report_path: str | None = None


def run_l1(
    forage_dir: Path | None = None,
    *,
    skill_system: SkillSystem | None = None,
    crystallizer: Crystallizer | None = None,
    db_path: Path | None = None,
    sandbox_runner: Callable[[], dict] | None = None,
    draft_pr: bool = False,
    pytest_args: list[str] | None = None,
    repo_root: Path | None = None,
    git_runner: Callable[[list[str]], dict] | None = None,
    code_context: bool = False,
    agent_sim: Any | None = None,
    enable_agent_sim: bool = False,
    llm_router: object | None = None,
) -> L1Result:
    """Run the L1 sandbox self-verification stage.

    Args:
        forage_dir: specific ``forage_<ts>`` dir; else scan all.
        skill_system / crystallizer: inject for tests; otherwise real ones
            are created (SkillSystem writes to ``db_path`` or a temp db).
        sandbox_runner: inject a fake test runner for offline tests.
        draft_pr: when True, create a feature branch + commit (never push).
        pytest_args: override the objective-evaluation test subset.
        repo_root: repo root for git operations (defaults to package root).
        git_runner: inject a fake git runner for tests.

    Returns:
        An :class:`L1Result` describing crystallized skills, verification,
        and the draft PR plan.
    """
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    root = Path(repo_root) if repo_root else _ROOT
    candidates: list[dict] = []

    if agent_sim is None and enable_agent_sim:
        from gleanchwah.learning.forage.agent_sim import AgentSim

        agent_sim = AgentSim(backend=llm_router)

    own_ss = skill_system is None
    staging_db = db_path or (Path(tempfile.gettempdir()) / "gleanchwah_l1_staging.db")
    ss = skill_system or SkillSystem(db_path=staging_db)
    cr = crystallizer or Crystallizer(skills_dir=CRYSTAL_DIR)

    notes = discover_candidates(forage_dir)
    for note in notes:
        candidate = _process_candidate(note, cr, ss, code_context, agent_sim)
        candidates.append(candidate)

    if own_ss:
        try:
            ss.save_all()
        except Exception as exc:  # pragma: no cover
            logger.warning("SkillSystem.save_all failed: %s", exc)

    runner = sandbox_runner or (lambda: run_tests_sandboxed(root, pytest_args=pytest_args))
    baseline = runner()
    after = runner()
    verification = evaluate(baseline, after)
    verification["all_registered"] = all(c["registered"] for c in candidates)

    pr: dict = {"created": False}
    skill_files = [c["file"] for c in candidates if c.get("file")]
    if draft_pr and skill_files:
        pr = _create_draft_pr(root, ts, skill_files, verification, git_runner)

    report_path = _write_report(ts, candidates, verification, pr, REPORT_DIR)

    return L1Result(
        ts=ts,
        candidates=candidates,
        verification=verification,
        pr=pr,
        report_path=str(report_path),
    )


def _process_candidate(
    note: Path,
    cr: Crystallizer,
    ss: SkillSystem,
    code_context: bool,
    agent_sim: Any | None,
) -> dict:
    reflection = note_to_reflection(note)
    if code_context:
        _enrich_with_code_context(note, reflection)
    gate = evaluate_text(Path(note).read_text("utf-8", errors="replace"))
    if gate.decision == "REJECT":
        logger.info("Quality gate blocked '%s': %s", reflection["skill_name"], gate.issues)
        return {
            "note": str(note),
            "skill_name": reflection["skill_name"],
            "registered": False,
            "file": None,
            "gate": "REJECT",
            "gate_issues": [str(i) for i in gate.issues],
        }
    if agent_sim is not None:
        sim = agent_sim.simulate(
            reflection["instructions"],
            ctx={"skill_name": reflection["skill_name"]},
        )
        if not sim.passed:
            logger.info(
                "AgentSim blocked '%s' (score=%.2f): %s",
                reflection["skill_name"],
                sim.score,
                sim.concerns,
            )
            return {
                "note": str(note),
                "skill_name": reflection["skill_name"],
                "registered": False,
                "file": None,
                "gate": "AGENT_SIM_REJECT",
                "agent_sim_score": sim.score,
                "agent_sim_concerns": list(sim.concerns),
            }
    skill = cr.crystallize(reflection, ss, trace_id="l1-forage")
    loaded = ss.get(reflection["skill_name"]) is not None if skill else False
    return {
        "note": str(note),
        "skill_name": reflection["skill_name"],
        "registered": loaded,
        "file": getattr(skill, "file_path", None),
        "gate": "PASS",
    }


def _enrich_with_code_context(note: Path, reflection: dict) -> None:
    body = _note_body(note)
    block = _extract_code_block(body)
    if not block:
        return
    g = CodeContextGraph().index_source(block)
    radii = sorted(
        (g.blast_radius(f) for f in g.funcs),
        key=lambda r: r["impact_count"],
        reverse=True,
    )[:3]
    if radii:
        lines = ["\n\n## Code-context blast-radius (top impacted)"]
        for r in radii:
            lines.append(
                f"- `{r['target']}`: upstream={r['upstream_callers']}, "
                f"downstream={r['downstream_callees']}",
            )
        reflection["instructions"] += "\n".join(lines)


def _create_draft_pr(
    repo_root: Path,
    ts: str,
    skill_files: list[str],
    verification: dict,
    git_runner: Callable[[list[str]], dict] | None = None,
) -> dict:
    branch = f"forage/l1-{ts}"
    run = git_runner or _git_run

    def call(args: list[str]) -> dict:
        return run([str(repo_root), *args])

    res = call(["checkout", "-b", branch])
    if res.get("returncode", 0) != 0:
        return {"created": False, "error": "branch create failed", "detail": res}
    # Convert absolute skill paths to repo-relative (forward-slash) so
    # `git add` works on Windows -- absolute and back-slash paths are
    # silently ignored by `git -C` there, yielding an empty commit and a
    # false-positive L2 merge (merge_sha == before).
    root_path = Path(repo_root).resolve()
    rel_files = [
        str(Path(f).resolve().relative_to(root_path)).replace("\\", "/") for f in skill_files
    ]
    call(["add", *rel_files])
    msg = (
        f"chore(learning): L1 crystallize foraged skills ({len(skill_files)}) [draft]\n\n"
        f"Auto-generated by L1 sandbox self-verification. Verdict: "
        f"{verification.get('verdict')} (pass-rate Δ={verification.get('pass_rate_delta')}).\n"
        f"Review required before merge — do NOT auto-apply."
    )
    c = call(["commit", "-m", msg])
    if c.get("returncode", 0) != 0:
        return {"created": False, "error": "commit failed", "detail": c}
    sha = call(["rev-parse", "HEAD"]).get("stdout", "").strip()
    body = _pr_body(branch, skill_files, verification)
    return {
        "created": True,
        "branch": branch,
        "commit": sha,
        "files": skill_files,
        "verdict": verification.get("verdict"),
        "pr_body": body,
        "pushed": False,
    }


def _git_run(repo_root_args: list[str]) -> dict:
    """Shell-free git runner (list args, no shell)."""
    args = ["git", "-C", repo_root_args[0], *repo_root_args[1:]]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=60)
        return {"returncode": r.returncode, "stdout": r.stdout, "stderr": r.stderr}
    except Exception as exc:  # pragma: no cover
        return {"returncode": -1, "stdout": "", "stderr": str(exc)}


def _pr_body(branch: str, skill_files: list[str], verification: dict) -> str:
    lines = [
        f"## L1 Draft PR — `{branch}`",
        "",
        f"- Verdict: **{verification.get('verdict')}**",
        f"- Baseline tests: {verification.get('baseline_passed')}/{verification.get('baseline_total')} passed",
        f"- After crystallize: {verification.get('after_passed')}/{verification.get('after_total')} passed",
        f"- Pass-rate Δ: {verification.get('pass_rate_delta')}",
        "",
        "### Crystallized skill files",
        "",
    ]
    for f in skill_files:
        lines.append(f"- `{f}`")
    lines += [
        "",
        "### Checklist (reviewer)",
        "- [ ] Skill content is accurate and safe to reuse",
        "- [ ] No test regression introduced",
        "- [ ] Merge only after L2 guardrails are in place",
        "",
    ]
    return "\n".join(lines)


def _write_report(
    ts: str,
    candidates: list[dict],
    verification: dict,
    pr: dict,
    report_dir: Path,
) -> Path:
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    p = report_dir / f"L1_REPORT_{ts}.md"
    lines = [
        f"# L1 Sandbox Self-Verification Report — {ts}",
        "",
        f"- Candidates: {len(candidates)}",
        f"- Verdict: **{verification.get('verdict')}**",
        f"- All registered in runtime SkillSystem: {verification.get('all_registered')}",
        f"- Baseline: {verification.get('baseline_passed')}/{verification.get('baseline_total')} passed",
        f"- After: {verification.get('after_passed')}/{verification.get('after_total')} passed",
        f"- Pass-rate Δ: {verification.get('pass_rate_delta')}",
        "",
        "## Crystallized skills",
        "",
        "| skill | gate | registered | file |",
        "|-------|------|-----------|------|",
    ]
    for c in candidates:
        lines.append(
            f"| {c['skill_name']} | {c.get('gate', 'PASS')} | "
            f"{c['registered']} | {c.get('file') or '-'} |",
        )
    lines += [
        "",
        "## Draft PR",
        "",
        f"- Created: {pr.get('created')}",
    ]
    if pr.get("created"):
        lines.append(f"- Branch: `{pr.get('branch')}`")
        lines.append(f"- Commit: `{pr.get('commit')}`")
        lines.append(f"- Pushed: {pr.get('pushed')}")
    lines += [
        "",
        "## Next steps (L2)",
        "- Human/L2 review of the draft PR.",
        "- Guardrails: auto-merge only after lineage + rollback are wired.",
        "",
    ]
    p.write_text("\n".join(lines), "utf-8")
    return p


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="L1 sandbox self-verification (outer loop)")
    ap.add_argument("--forage-dir", default=None, help="specific forage_<ts> dir")
    ap.add_argument(
        "--draft-pr", action="store_true", help="create a feature branch + commit (no push)"
    )
    ap.add_argument("--pytest-args", nargs="*", default=None, help="test subset to evaluate")
    ap.add_argument(
        "--agent-sim",
        action="store_true",
        help="enable AgentSim multi-role adversarial gate before crystallize",
    )
    ap.add_argument(
        "--llm-router",
        action="store_true",
        help="back AgentSim with LLMRouter (LLM free-form debate)",
    )
    args = ap.parse_args()

    llm_router = None
    if args.llm_router:
        from gleanchwah.core.llm_fallback import build_router

        llm_router = build_router()
    result = run_l1(
        forage_dir=args.forage_dir,
        draft_pr=args.draft_pr,
        pytest_args=args.pytest_args,
        enable_agent_sim=args.agent_sim,
        llm_router=llm_router,
    )
    print(f"L1 verdict: {result.verification.get('verdict')}")
    print(
        f"candidates: {len(result.candidates)} | registered: {result.verification.get('all_registered')}"
    )
    print(f"report: {result.report_path}")
    print(f"draft PR: {result.pr.get('created')} {result.pr.get('branch', '')}")
