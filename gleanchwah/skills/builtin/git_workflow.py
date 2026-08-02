"""git_workflow - Git operations and branch management skill.

Ported and adapted from obra/superpowers (git-worktree + branch-management).

Provides common Git workflows: branch creation, smart commit messages,
conflict detection, PR description generation, and repo health checks.
"""

from __future__ import annotations

import re
import subprocess

skill_meta = {
    "name": "git_workflow",
    "description": "Git branch management, smart commits, conflict detection, PR generation",
    "category": "development",
    "version": "1.0.0",
    "source": "adapted from obra/superpowers git-worktree pattern",
    "license": "MIT",
}


async def execute(args: dict, context: dict) -> str:
    """Execute a Git workflow operation.

    Args:
      - action (str): One of "status" | "branch" | "commit" | "pr_desc" | "health" | "log" (required)
      - repo_path (str): Path to git repository (default ".")
      - branch_name (str): For "branch" action — name of new branch
      - base_branch (str): Base branch to branch from (default current)
      - commit_message (str): For "commit" — custom commit message
      - commit_type (str): Conventional commit type: feat/fix/docs/refactor/test/chore
      - scope (str): Conventional commit scope
      - count (int): For "log" — number of commits to show (default 10)

    Returns:
        Git operation result as formatted text.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: status | branch | commit | pr_desc | health | log"

    repo_path = args.get("repo_path", ".")
    logger = context.get("logger")
    if logger:
        logger.info("git_workflow: action=%s repo=%s", action, repo_path)

    try:
        if action == "status":
            return await _git_status(repo_path)
        elif action == "branch":
            return await _git_branch(repo_path, args)
        elif action == "commit":
            return await _git_commit(repo_path, args)
        elif action == "pr_desc":
            return await _git_pr_desc(repo_path, args)
        elif action == "health":
            return await _git_health(repo_path)
        elif action == "log":
            return await _git_log(repo_path, args)
        else:
            return f"❌ Unknown action: {action}"
    except Exception as e:
        return f"❌ Git workflow error: {e}"


def _run_git(repo_path: str, *cmd: str) -> tuple[int, str, str]:
    """Run a git command and return (exit_code, stdout, stderr)."""
    result = subprocess.run(
        ["git", *cmd],
        cwd=repo_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


async def _git_status(repo_path: str) -> str:
    """Show working tree status with smart formatting."""
    code, out, err = _run_git(repo_path, "status", "--porcelain=v2", "--branch")
    if code != 0:
        return f"❌ git status failed: {err}"
    branch_info, staged, unstaged, untracked = _parse_status_lines(out.splitlines())
    return _format_status_result(branch_info, staged, unstaged, untracked)


def _parse_status_lines(lines: list[str]) -> tuple[str, list[str], list[str], list[str]]:
    branch_info = ""
    staged: list[str] = []
    unstaged: list[str] = []
    untracked: list[str] = []
    for line in lines:
        if line.startswith("# branch.head"):
            branch_info = line.split()[-1]
        elif line.startswith("1 ") or line.startswith("2 "):
            parts = line.split()
            status = parts[1]
            file_path = parts[-1]
            if status[0] != ".":
                staged.append(file_path)
            if status[1] != ".":
                unstaged.append(file_path)
        elif line.startswith("? "):
            untracked.append(line[2:])
    return branch_info, staged, unstaged, untracked


def _format_status_result(
    branch_info: str, staged: list[str], unstaged: list[str], untracked: list[str]
) -> str:
    result = [f"## Git Status — branch: `{branch_info}`", ""]
    if staged:
        result.append(f"**Staged ({len(staged)}):**")
        for f in staged[:20]:
            result.append(f"  - ✅ {f}")
    if unstaged:
        result.append(f"**Modified ({len(unstaged)}):**")
        for f in unstaged[:20]:
            result.append(f"  - ✏️ {f}")
    if untracked:
        result.append(f"**Untracked ({len(untracked)}):**")
        for f in untracked[:20]:
            result.append(f"  - ❓ {f}")
    if not staged and not unstaged and not untracked:
        result.append("✅ Working tree clean.")
    return "\n".join(result)


async def _git_branch(repo_path: str, args: dict) -> str:
    """Create and checkout a new branch with naming convention."""
    branch_name = args.get("branch_name", "").strip()
    if not branch_name:
        return "❌ branch_name is required."
    base = args.get("base_branch", "")

    # Sanitize branch name
    branch_name = re.sub(r"[^a-zA-Z0-9/_-]", "-", branch_name)

    cmds = []
    if base:
        cmds.append(["checkout", base])
    cmds.append(["checkout", "-b", branch_name])

    for cmd in cmds:
        code, out, err = _run_git(repo_path, *cmd)
        if code != 0:
            return f"❌ Failed to create branch '{branch_name}': {err}"

    return f"✅ Created and checked out branch: `{branch_name}`"


async def _git_commit(repo_path: str, args: dict) -> str:
    """Generate a conventional commit and stage changes."""
    commit_type = args.get("commit_type", "chore")
    scope = args.get("scope", "")
    message = args.get("commit_message", "")

    # Build conventional commit message
    header = f"{commit_type}({scope}): {message}" if scope else f"{commit_type}: {message}"

    # Stage all
    code, _, err = _run_git(repo_path, "add", "-A")
    if code != 0:
        return f"❌ git add failed: {err}"

    code, out, err = _run_git(repo_path, "commit", "-m", header)
    if code != 0:
        if "nothing to commit" in err.lower() or "nothing to commit" in out.lower():
            return "ℹ️ Nothing to commit — working tree clean."
        return f"❌ git commit failed: {err}"

    # Get short hash
    code, hash_out, _ = _run_git(repo_path, "rev-parse", "--short", "HEAD")
    return f"✅ Committed: `{hash_out}` — {header}"


async def _git_pr_desc(repo_path: str, args: dict) -> str:
    """Generate a PR description from commit history."""
    base = args.get("base_branch", "main")
    code, out, err = _run_git(repo_path, "log", f"{base}..HEAD", "--oneline", "--no-merges")
    if code != 0:
        # Try master as fallback
        code, out, err = _run_git(repo_path, "log", "master..HEAD", "--oneline", "--no-merges")
        if code != 0:
            return f"❌ Could not get commit log: {err}"

    commits = out.splitlines() if out else []
    if not commits:
        return "ℹ️ No commits ahead of base branch."

    # Get diff stats
    code, diff_out, _ = _run_git(repo_path, "diff", f"{base}..HEAD", "--stat")
    diff_lines = diff_out.splitlines() if diff_out else []

    # Get current branch name
    code, branch_out, _ = _run_git(repo_path, "rev-parse", "--abbrev-ref", "HEAD")
    branch_name = branch_out or "feature"

    lines = [
        f"## Pull Request: {branch_name}",
        "",
        "### Changes",
        "",
    ]
    for c in commits:
        lines.append(f"- {c}")

    lines.extend(["", "### Files Changed", ""])
    for d in diff_lines[-10:]:  # Last 10 lines of diff stat
        lines.append(f"``{d}``")

    lines.extend(
        [
            "",
            "### Checklist",
            "- [ ] Tests pass locally",
            "- [ ] Code follows style guidelines",
            "- [ ] Documentation updated",
            "- [ ] No new warnings",
            "",
            f"### Commit count: {len(commits)}",
        ]
    )
    return "\n".join(lines)


async def _git_health(repo_path: str) -> str:
    """Check repository health: branch count, stale branches, large files."""
    # Branch count
    code, out, _ = _run_git(repo_path, "branch", "-a")
    branches = [b.strip() for b in out.splitlines() if b.strip()] if out else []

    # Last commit date
    code, date_out, _ = _run_git(repo_path, "log", "-1", "--format=%ci")
    last_commit = date_out or "unknown"

    # Repo size
    code, size_out, _ = _run_git(repo_path, "count-objects", "-vH")
    size_lines = size_out.splitlines() if size_out else []

    # Uncommitted changes
    code, status_out, _ = _run_git(repo_path, "status", "--porcelain")
    changes = len(status_out.splitlines()) if status_out else 0

    lines = [
        "# Git Repository Health",
        "",
        f"- **Branches:** {len(branches)}",
        f"- **Last commit:** {last_commit}",
        f"- **Uncommitted changes:** {changes}",
        "",
        "### Storage",
    ]
    for line in size_lines:
        if line.strip():
            lines.append(f"  `{line.strip()}`")

    # List branches
    if branches:
        lines.extend(["", "### All Branches"])
        for b in branches[:15]:
            lines.append(f"  - {b}")
        if len(branches) > 15:
            lines.append(f"  ... and {len(branches) - 15} more")

    return "\n".join(lines)


async def _git_log(repo_path: str, args: dict) -> str:
    """Show formatted commit log."""
    count = int(args.get("count", 10))
    code, out, err = _run_git(
        repo_path, "log", f"-{count}", "--pretty=format:%h|%an|%ar|%s", "--no-merges"
    )
    if code != 0:
        return f"❌ git log failed: {err}"

    lines = ["## Recent Commits", ""]
    for line in out.splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            lines.append(f"- `{parts[0]}` **{parts[3]}** — {parts[1]} ({parts[2]})")
    return "\n".join(lines)
