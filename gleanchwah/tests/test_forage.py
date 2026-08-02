"""Tests for the L0 read-only foraging pipeline.

Network is fully mocked via a fake source, so this verifies the offline
behaviour: note/manifest/report generation, frontmatter convention, and
pattern detection — across both ``code`` (Gitee) and ``article`` (web)
items — without touching any live system.
"""

from __future__ import annotations

from pathlib import Path

from gleanchwah.learning.forage.oss_adapter import ForagedItem, ForageSource
from gleanchwah.learning.forage.runner import run_forage


class FakeSource(ForageSource):
    """In-memory stand-in for a forage source (no network)."""

    name = "fake"

    def forage(self, spec, limit: int = 10):
        return [
            ForagedItem(
                source="gitee",
                title="octo/cool",
                url="http://example.com/octo/cool/src/retry.py",
                content="def retry():\n    # backoff and circuit breaker\n    pass\n",
                kind="code",
                language="py",
                score=1.0,
            ),
            ForagedItem(
                source="wechat",
                title="自我进化 Agent 架构",
                url="https://mp.weixin.qq.com/s/abc123",
                content="本文介绍自我进化与反思循环、技能蒸馏和血缘(lineage)机制。",
                kind="article",
                language="zh",
            ),
        ]


def test_run_forage_writes_outputs(tmp_path: Path) -> None:
    res = run_forage(
        "retry pattern",
        adapter=FakeSource(),
        limit=8,
        output_dir=tmp_path / "notes",
        report_dir=tmp_path / "docs",
    )
    notes = list((tmp_path / "notes").glob("*.md"))
    assert len(notes) >= 1
    assert (tmp_path / "notes" / "manifest.json").is_file()

    report = list((tmp_path / "docs").glob("FORAGE_REPORT_*.md"))
    assert report

    # Find the code-type note (glob order is not guaranteed)
    code_notes = [n for n in notes if "kind: code" in n.read_text("utf-8")]
    assert code_notes, "Expected at least one code-type forage note"
    text = code_notes[0].read_text("utf-8")
    assert text.startswith("---")
    assert "candidate_patterns:" in text
    assert "category: forage" in text
    assert "kind: code" in text
    assert res.report_path is not None


def test_run_forage_detects_code_and_article_patterns(tmp_path: Path) -> None:
    res = run_forage(
        "retry",
        adapter=FakeSource(),
        output_dir=tmp_path / "n",
        report_dir=tmp_path / "d",
    )
    flat = [p for sub in res.items for p in sub["patterns"]]
    # code hints
    assert any(p in flat for p in ("retry", "backoff", "circuit breaker"))
    # article hints (from the WeChat item)
    assert any(p in flat for p in ("自我进化", "反思", "蒸馏", "lineage"))


def test_run_forage_article_note_frontmatter(tmp_path: Path) -> None:
    res = run_forage(
        "self-evolution",
        adapter=FakeSource(),
        output_dir=tmp_path / "n",
        report_dir=tmp_path / "d",
    )
    article_notes = [n for n in res.items if n["kind"] == "article"]
    assert article_notes, "expected at least one article note"
    note_text = Path(article_notes[0]["note"]).read_text("utf-8")
    assert "source: wechat" in note_text
    assert "kind: article" in note_text


def test_run_forage_is_read_only(tmp_path: Path) -> None:
    # FakeSource records no network; just assert the run completes and
    # produces the expected artifact count without raising.
    res = run_forage(
        "pool",
        adapter=FakeSource(),
        output_dir=tmp_path / "n",
        report_dir=tmp_path / "d",
    )
    assert len(res.items) == 2
    assert Path(res.output_dir or "").is_dir()
