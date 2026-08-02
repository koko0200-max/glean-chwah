"""Offline tests for the MinerU -> L0 foraging note bridge.

``write_foraged_note`` emits a candidate note that L1's ``discover_candidates``
+ ``note_to_reflection`` consume. These tests verify the note is written with
the exact frontmatter schema L1 expects, without needing MinerU, the RAG
manager, or the forage package's heavier dependencies (all such imports are
lazy and degrade gracefully).
"""

import re

from gleanchwah.integrations import ParsedDocument
from gleanchwah.integrations.ingest import write_foraged_note


def _parse_frontmatter(text: str) -> dict:
    """Minimal YAML-ish frontmatter parser (no external deps)."""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[3:end].strip("\n")
    fm = {}
    for line in block.splitlines():
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        fm[key.strip()] = val.strip()
    return fm


def test_write_foraged_note_writes_compatible_note(tmp_path):
    doc = ParsedDocument(
        markdown="# My Doc\n\nContent about self-evolution and RAG retrieval.",
        metadata={"mode": "rest", "source": "x.pdf", "lang": "ch"},
    )
    note_path = write_foraged_note(doc, output_dir=tmp_path)

    assert note_path is not None
    assert note_path.is_file()
    # filename stem == frontmatter name (what L1 uses as the skill name)
    assert note_path.stem == "forage-mineru-my-doc"

    text = note_path.read_text("utf-8")
    fm = _parse_frontmatter(text)
    assert fm["name"] == "forage-mineru-my-doc"
    assert fm["category"] == "forage"
    # ``source`` reflects the *origin* of the document. For a file parsed via
    # MinerU that's the actual filesystem path; ``mineru`` is only the fallback
    # when metadata.source is missing.
    assert fm["source"] == "x.pdf"
    assert fm["kind"] == "document"
    assert fm["title"] == "My Doc"
    assert fm["source_url"] == ""  # non-URL source leaves source_url empty
    assert "candidate_patterns" in fm
    # L1 reads the body; ensure the derived title is present there too.
    assert "My Doc" in text


def test_write_foraged_note_uses_url_source(tmp_path):
    doc = ParsedDocument(
        markdown="# Remote Report\n\nSome text.",
        metadata={"mode": "rest", "source": "https://example.com/report.pdf", "lang": "en"},
    )
    note_path = write_foraged_note(doc, output_dir=tmp_path)
    assert note_path is not None
    fm = _parse_frontmatter(note_path.read_text("utf-8"))
    assert fm["source_url"] == "https://example.com/report.pdf"
    assert fm["language"] == "en"


def test_write_foraged_note_empty_returns_none(tmp_path):
    doc = ParsedDocument(markdown="   ", metadata={"mode": "cli"})
    note_path = write_foraged_note(doc, output_dir=tmp_path)
    assert note_path is None
    # no note file should have been written
    assert list(tmp_path.glob("*.md")) == []


def test_write_foraged_note_filename_stem_matches_name(tmp_path):
    """discover_candidates globs *.md and note_to_reflection falls back to the
    filename stem when frontmatter name is absent — they must agree."""
    doc = ParsedDocument(
        markdown="# 架构设计\n\n关于双环自进化与 RAG 检索的内容。",
        metadata={"mode": "rest", "source": "design.pdf"},
    )
    note_path = write_foraged_note(doc, output_dir=tmp_path)
    fm = _parse_frontmatter(note_path.read_text("utf-8"))
    # slug is ASCII-folded; the stem and the name must be identical strings.
    assert note_path.stem == fm["name"]
    assert re.fullmatch(r"forage-mineru-[a-z0-9-]+", fm["name"])
