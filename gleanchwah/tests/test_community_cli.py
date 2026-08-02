"""Offline tests for the community Hub CLI (``python -m gleanchwah.community``).

Covers the thin CLI wrapper over :class:`gleanchwah.community.hub.Hub`:
stats / list (all + per-category) / info (hit + miss) / search (hit + miss)
/ validate (registry sanity).

Run via subprocess so we exercise the real ``runpy`` path, not just the
``main()`` function — this catches argparse regressions, accidental imports
of optional heavy deps at module load time, and exit-code regressions.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON = sys.executable


def _run(args: list[str]) -> subprocess.CompletedProcess:
    """Invoke the CLI as a subprocess and return the result."""
    return subprocess.run(
        [PYTHON, "-m", "gleanchwah.community", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


# ── stats ───────────────────────────────────────────────────────────────────


def test_stats_prints_per_category_counts():
    r = _run(["stats"])
    assert r.returncode == 0, r.stderr
    # Hub().stats() returns prompts/agents/workflows/packs/mcp_servers keys.
    for key in ("prompts", "agents", "workflows", "packs", "mcp_servers"):
        assert key in r.stdout, f"missing {key!r} in stats output:\n{r.stdout}"


# ── list ────────────────────────────────────────────────────────────────────


def test_list_all_categories_runs_clean():
    r = _run(["list"])
    assert r.returncode == 0, r.stderr
    # Each category should appear at least once in the output.
    assert "agents" in r.stdout
    assert "mcp-servers" in r.stdout


def test_list_single_category_filters_correctly():
    r = _run(["list", "agents"])
    assert r.returncode == 0, r.stderr
    # Only the agents column should appear; other categories should not.
    assert "agents" in r.stdout
    # prompts/workflow/packs/mcp-servers should NOT appear as a category tag
    # on any row (the category tag is the second column).
    for cat in ("prompts", "workflows", "packs", "mcp-servers"):
        assert f"  {cat} " not in r.stdout, (
            f"unexpected category {cat!r} leaked into list-agents:\n{r.stdout}"
        )


def test_list_rejects_unknown_category():
    r = _run(["list", "nonsense"])
    assert r.returncode != 0, "expected non-zero exit on unknown category"
    # argparse usage error lands on stderr
    assert r.stderr.strip(), "expected usage error on stderr"


# ── info ────────────────────────────────────────────────────────────────────


def test_info_happy_path_returns_json():
    r = _run(["info", "agents", "code-reviewer"])
    assert r.returncode == 0, r.stderr
    # stdout must be valid JSON
    payload = json.loads(r.stdout)
    assert payload["name"] == "code-reviewer"
    assert "description" in payload


def test_info_unknown_name_returns_exit_1():
    r = _run(["info", "agents", "no-such-agent-xyz"])
    assert r.returncode == 1
    assert "not found" in r.stderr


def test_info_unknown_category_rejected_by_argparse():
    r = _run(["info", "bogus-cat", "x"])
    assert r.returncode != 0


# ── search ──────────────────────────────────────────────────────────────────


def test_search_hit_returns_matches():
    r = _run(["search", "supply"])
    assert r.returncode == 0, r.stderr
    # 'supply-chain-analyst' and 'supply-chain-pack' both contain 'supply'.
    assert "supply-chain-analyst" in r.stdout
    assert "supply-chain-pack" in r.stdout


def test_search_miss_reports_no_matches_cleanly():
    r = _run(["search", "this-keyword-has-zero-hits-xyzzy"])
    assert r.returncode == 0  # miss is not a CLI error
    assert "no matches" in r.stdout.lower()


# ── validate (registry sanity) ─────────────────────────────────────────────


def test_validate_exits_zero_when_registry_present():
    r = _run(["validate"])
    assert r.returncode == 0, r.stderr


# ── help / error handling ───────────────────────────────────────────────────


def test_help_exits_zero_and_lists_subcommands():
    r = _run(["--help"])
    assert r.returncode == 0
    for cmd in ("stats", "list", "info", "search", "validate"):
        assert cmd in r.stdout, f"missing subcommand {cmd!r} in help output"


def test_missing_subcommand_is_rejected_by_argparse():
    r = _run([])
    # argparse with required=True subparsers exits 2 on no subcommand
    assert r.returncode != 0
