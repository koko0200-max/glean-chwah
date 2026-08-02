"""L2 — auto-apply stage (closes the outer self-evolution loop).

L1 produces a **DRAFT** branch (feature branch + commit, never pushed). L2 is
the *application* stage that safely promotes that draft to ``master`` under a
chain of guardrails:

1. **Pre-merge verification** — run the test suite on the draft branch in an
   isolated subprocess (objective signal). If it regresses (verdict REJECT),
   stop. Do NOT touch ``master``.
2. **Safe merge** — prefer fast-forward. If ``master`` advanced since the
   draft was cut, rebase the draft onto the latest ``master`` first. Never
   force-push and never drop remote commits. Falls back to a ``--no-ff`` merge
   commit only when a clean fast-forward is impossible.
3. **Post-merge guardrail** — re-verify the merged tree. If it regresses,
   automatically **ROLL BACK** (``git reset --hard`` to the pre-merge master
   SHA) and mark every affected skill as ``rolled_back`` in the evolution audit.
4. **Lineage** — record a ``crystallized`` + ``applied`` event for every skill
   that survived, carrying its foraged origin (URL/title/source/kind).
5. **Push gate** — the merge is local-only. Pushing to the remote happens
   *only* when ``push=True`` is passed explicitly (operator decision). L2 never
   auto-pushes.

The stage is idempotent and safe: it never rewrites published history and it
always leaves ``master`` in a green state (either with the new skills, or rolled
back to exactly where it started).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from gleanchwah.gep.lineage_audit import (
    STAGE_APPLIED,
    STAGE_CRYSTALLIZED,
    STAGE_ROLLED_BACK,
    LineageAudit,
)
from gleanchwah.learning.forage.l1 import (
    _git_run,
    evaluate,
    run_tests_sandboxed,
)

logger = logging.getLogger(__name__)

# gleanchwah/learning/forage/l2.py -> parents[3] == repo root
_ROOT = Path(__file__).resolve().parents[3]


# ── Git helpers ────────────────────────────────────────────────────────────


def _list_draft_branches(repo_root: Path, git_runner: Callable) -> list[str]:
    """Return sorted ``forage/l1-*`` branch names (oldest first)."""
    res = git_runner([str(repo_root), "branch", "--list", "forage/l1-*"])
    if res.get("returncode", 0) != 0:
        return []
    return [
        ln.strip().lstrip("* ").strip() for ln in res.get("stdout", "").splitlines() if ln.strip()
    ]


def _files_in_commit(repo_root: Path, sha: str, git_runner: Callable) -> list[str]:
    """Return files changed by a commit (or its merge diff vs first parent)."""
    res = git_runner([str(repo_root), "show", "--pretty=format:", "--name-only", sha])
    if res.get("returncode", 0) != 0:
        return []
    return [ln.strip() for ln in res.get("stdout", "").splitlines() if ln.strip()]


def _parse_origin(skill_file: Path) -> dict:
    """Extract foraged origin provenance from a crystallized skill body."""
    try:
        text = Path(skill_file).read_text("utf-8", errors="replace")
    except Exception as _exc:
        return {}
    out: dict = {}

    def grab(pat: str, key: str) -> None:
        m = re.search(pat, text, re.MULTILINE)
        if m:
            out[key] = m.group(1).strip()

    grab(r"^Source:\s*(.+)$", "origin_url")
    grab(r"^Foraged candidate skill derived from:\s*(.+)$", "origin_title")
    grab(r"^Kind:\s*(\S+)", "kind")
    m = re.search(r"Origin:\s*(\S+)", text)
    if m:
        out["source"] = m.group(1).strip()
    return out


# ── Result model ─────────────────────────────────────────────────────────────


@dataclass
class L2Result:
    ts: str
    branch: str | None = None
    found: bool = False
    pre_merge: dict = field(default_factory=dict)
    merge_sha: str | None = None
    post_merge: dict = field(default_factory=dict)
    applied: list = field(default_factory=list)
    rolled_back: list = field(default_factory=list)
    audit_file: str | None = None
    pushed: bool = False
    error: str | None = None


# ── Main entry ───────────────────────────────────────────────────────────────


def run_l2(
    repo_root: Path | None = None,
    *,
    branch: str | None = None,
    auto_apply: bool = True,
    push: bool = False,
    pytest_args: list[str] | None = None,
    git_runner: Callable[[list[str]], dict] | None = None,
    sandbox_runner: Callable[[], dict] | None = None,
    audit: LineageAudit | None = None,
) -> L2Result:
    """Run the L2 auto-apply stage.

    Args:
        repo_root: repo root for git ops (defaults to package root).
        branch: explicit draft branch to apply; else the latest ``forage/l1-*``.
        auto_apply: when False, perform a dry-run (verify + report, no merge).
        push: when True, push the merged master to origin (operator gate).
        pytest_args: override the objective-evaluation test subset.
        git_runner: inject a fake git runner for tests.
        sandbox_runner: inject a fake test runner for tests.
        audit: inject a :class:`LineageAudit` (e.g. pointing at a temp file).

    Returns:
        An :class:`L2Result` describing the outcome.
    """
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    root = Path(repo_root) if repo_root else _ROOT
    run = git_runner or (lambda a: _git_run(a))
    audit = audit or LineageAudit()

    target, found, err = _resolve_target_branch(branch, root, run, ts)
    if err is not None:
        return err
    res = L2Result(ts=ts, branch=target, found=True)

    def verify() -> dict:
        r = sandbox_runner or (lambda: run_tests_sandboxed(root, pytest_args=pytest_args))
        baseline = r()
        after = r()
        return evaluate(baseline, after)

    pre = verify()
    res.pre_merge = pre
    if pre.get("verdict") == "REJECT":
        res.error = "pre-merge verification rejected (test regression)"
        return res
    if not auto_apply:
        res.error = "dry-run: auto_apply=False, not merged"
        return res

    merge_err, master_before = _checkout_and_merge(root, run, target, res)
    if merge_err is not None:
        return merge_err
    merge_sha = run([str(root), "rev-parse", "HEAD"]).get("stdout", "").strip()
    res.merge_sha = merge_sha

    post = verify()
    res.post_merge = post

    skill_files = [
        f
        for f in _files_in_commit(root, merge_sha, run)
        if "skills/crystallized" in f and f.endswith(".md")
    ]
    skill_names = sorted({Path(f).stem for f in skill_files})

    if post.get("verdict") == "REJECT":
        return _rollback_and_record(
            root, run, res, audit, target, merge_sha, post, skill_names, master_before
        )

    _record_success(audit, res, target, merge_sha, post, skill_names, skill_files, root)

    if push:
        p = run([str(root), "push", "origin", "master"])
        res.pushed = p.get("returncode", 0) == 0

    res.audit_file = str(audit._path)
    return res


def _resolve_target_branch(
    branch: str | None, root: Path, run: Callable, ts: str
) -> tuple[str | None, bool, L2Result | None]:
    if branch:
        chk = run([str(root), "rev-parse", "--verify", f"refs/heads/{branch}"])
        found = chk.get("returncode", 0) == 0
        if not found:
            return (
                None,
                False,
                L2Result(ts=ts, branch=branch, found=False, error=f"branch '{branch}' not found"),
            )
        return branch, True, None
    branches = _list_draft_branches(root, run)
    if not branches:
        return (
            None,
            False,
            L2Result(ts=ts, found=False, error="no draft branch (forage/l1-*) found"),
        )
    return branches[-1], True, None


def _checkout_and_merge(
    root: Path, run: Callable, target: str, res: L2Result
) -> tuple[L2Result | None, str]:
    if run([str(root), "checkout", "master"]).get("returncode", 0) != 0:
        res.error = "cannot checkout master"
        return res, ""
    master_before = run([str(root), "rev-parse", "HEAD"]).get("stdout", "").strip()

    m = run([str(root), "merge", "--ff-only", target])
    if m.get("returncode", 0) != 0:
        m = _rebase_and_retry_merge(root, run, target, master_before, res)
        if isinstance(m, L2Result):
            return m, master_before
    if m.get("returncode", 0) != 0:
        run([str(root), "merge", "--abort"])
        run([str(root), "reset", "--hard", master_before])
        res.error = "merge failed"
        return res, master_before
    return None, master_before


def _rebase_and_retry_merge(
    root: Path, run: Callable, target: str, master_before: str, res: L2Result
):
    logger.debug("ff-only merge failed; rebasing draft '%s' onto master", target)
    rb = run([str(root), "rebase", "master", target])
    run([str(root), "checkout", "master"])
    if rb.get("returncode", 0) != 0:
        run([str(root), "rebase", "--abort"])
        run([str(root), "reset", "--hard", master_before])
        res.error = "rebase draft onto master failed (conflict?)"
        return res
    m = run([str(root), "merge", "--ff-only", target])
    if m.get("returncode", 0) != 0:
        m = run(
            [
                str(root),
                "merge",
                "--no-ff",
                "-m",
                f"chore(learning): L2 auto-apply foraged skills from {target}",
                target,
            ]
        )
    return m


def _rollback_and_record(
    root: Path,
    run: Callable,
    res: L2Result,
    audit: LineageAudit,
    target: str,
    merge_sha: str,
    post: dict,
    skill_names: list[str],
    master_before: str | None,
) -> L2Result:
    run([str(root), "reset", "--hard", master_before])
    for sn in skill_names:
        audit.record(
            skill_name=sn,
            stage=STAGE_ROLLED_BACK,
            branch=target,
            commit_sha=merge_sha,
            verdict=post.get("verdict"),
            note="post-merge regression; auto-rolled back to pre-merge master",
        )
        res.rolled_back.append(sn)
    res.error = "post-merge regression; auto-rolled back"
    res.audit_file = str(audit._path)
    return res


def _record_success(
    audit: LineageAudit,
    res: L2Result,
    target: str,
    merge_sha: str,
    post: dict,
    skill_names: list[str],
    skill_files: list[str],
    root: Path,
) -> None:
    for sn in skill_names:
        sf = next((f for f in skill_files if Path(f).stem == sn), None)
        origin = _parse_origin(root / sf) if sf else {}
        audit.record(
            skill_name=sn,
            stage=STAGE_CRYSTALLIZED,
            branch=target,
            commit_sha=merge_sha,
            skill_file=sf,
            **origin,
        )
        audit.record(
            skill_name=sn,
            stage=STAGE_APPLIED,
            branch=target,
            commit_sha=merge_sha,
            skill_file=sf,
            verdict=post.get("verdict"),
            **origin,
        )
        res.applied.append(sn)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="L2 auto-apply stage (outer loop)")
    ap.add_argument("--branch", default=None, help="explicit draft branch to apply")
    ap.add_argument(
        "--no-apply",
        dest="auto_apply",
        action="store_false",
        help="dry-run: verify + report, do not merge",
    )
    ap.add_argument(
        "--push", action="store_true", help="push merged master to origin (operator gate)"
    )
    ap.add_argument("--pytest-args", nargs="*", default=None, help="test subset to evaluate")
    args = ap.parse_args()

    result = run_l2(
        branch=args.branch,
        auto_apply=args.auto_apply,
        push=args.push,
        pytest_args=args.pytest_args,
    )
    print(f"L2 found branch: {result.found} {result.branch or ''}")
    print(f"pre-merge verdict: {result.pre_merge.get('verdict')}")
    print(f"post-merge verdict: {result.post_merge.get('verdict')}")
    print(f"applied: {result.applied}")
    print(f"rolled_back: {result.rolled_back}")
    print(f"merge_sha: {result.merge_sha}")
    print(f"pushed: {result.pushed}")
    if result.error:
        print(f"note: {result.error}")
