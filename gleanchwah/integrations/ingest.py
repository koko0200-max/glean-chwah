"""Bridge parsed MinerU documents into the GleanChwah RAG knowledge store
and the L0 foraging pipeline.

This module deliberately stays free of any MinerU model code: it only knows
about :class:`~gleanchwah.integrations.mineru_client.ParsedDocument` (produced
by the AGPL-isolated client) and the existing RAG pipeline
(``KBManager.add_text``). Ingestion therefore never pulls in MinerU's SDK.

``write_foraged_note`` additionally emits a L0-compatible candidate note so the
parsed document can be picked up by the self-evolution loop (L1 crystallization
→ runtime SkillSystem). All forage-package imports are lazy so this module
stays importable and unit-testable offline.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gleanchwah.integrations.mineru_client import ParsedDocument

_SNIPPET_LIMIT = 2000


def index_parsed_document(
    doc: ParsedDocument,
    *,
    kb_name: str | None = None,
    manager: Any = None,
) -> int:
    """Index a parsed MinerU document into the RAG knowledge store.

    Args:
        doc: A :class:`ParsedDocument` produced by a MinerU client.
        kb_name: Target knowledge base name (defaults to the manager's default).
        manager: Optional pre-built ``KBManager`` (dependency injection for tests).
            When ``None``, a fresh ``KBManager()`` is constructed lazily.

    Returns:
        Number of chunks added (0 when there is no markdown to index).
    """
    markdown = doc.markdown or ""
    if not markdown.strip():
        return 0
    if manager is None:
        from gleanchwah.rag import KBManager

        manager = KBManager()
    metadata = dict(doc.metadata or {})
    metadata.setdefault("source", "mineru")
    metadata.setdefault("engine", "mineru")
    return manager.add_text(markdown, kb_name=kb_name, metadata=metadata)


# ── L0 foraging bridge ──────────────────────────────────────────────────────


def _slug(value: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return s or "item"


def _first_heading(markdown: str) -> str:
    """Best-effort title from the first markdown heading."""
    for line in (markdown or "").splitlines():
        line = line.strip()
        if line.startswith("#"):
            text = line.lstrip("#").strip()
            if text:
                return text
    return ""


def _derive_title(meta: dict, source: str) -> str:
    src = meta.get("source") or source or ""
    if src and (
        "/" in src
        or "\\" in src
        or src.lower().endswith((".pdf", ".docx", ".md", ".txt", ".pptx", ".html", ".epub"))
    ):
        return Path(src).stem or "mineru-document"
    return "mineru-document"


def _detect_patterns_for_doc(markdown: str, title: str, url: str) -> list[str]:
    """Reuse the canonical L0 pattern matcher when available."""
    try:
        from gleanchwah.learning.forage.runner import _detect_patterns

        return list(_detect_patterns(f"{markdown}\n{title}\n{url}"))
    except Exception as _exc:  # pragma: no cover - only if forage package layout changes
        return []


def _render_foraged_note(
    *,
    name: str,
    source: str,
    title: str,
    url: str,
    kind: str,
    language: str,
    ts: str,
    patterns_csv: str,
    content_preview: str,
    patterns_bullets: str,
) -> str:
    # Mirrors gleanchwah.learning.forage.runner._render_note exactly so that
    # L1's note_to_reflection reads it correctly. Built with an f-string (not
    # str.format) so braces in the parsed document never break rendering.
    return f"""---
name: {name}
description: Foraged from {source} — candidate pattern for GleanChwah
category: forage
version: 0.1.0
source: {source}
kind: {kind}
title: {title}
source_url: {url}
language: {language}
foraged_at: {ts}
candidate_patterns: {patterns_csv}
---

# {name}

> Source: [{title}]({url}) · `{source}` / `{kind}`

## Snippet (truncated)
```
{content_preview}
```

## 📌 Candidate reusable patterns
{patterns_bullets}

## 💡 Potential application to GleanChwah
<!-- To be synthesized by L1 (distillation). Leave notes here. -->
-
"""


def write_foraged_note(
    doc: ParsedDocument,
    *,
    output_dir: Path | None = None,
    source: str | None = None,
) -> Path | None:
    """Write a parsed MinerU document as a L0 foraged candidate note.

    The note uses the exact same frontmatter schema produced by
    ``gleanchwah.learning.forage.runner._render_note`` so that ``run_l1``'s
    ``discover_candidates`` + ``note_to_reflection`` pick it up and can
    crystallize the parsed document into the runtime SkillSystem.

    Args:
        doc: parsed document.
        output_dir: directory to write the ``forage_<ts>/`` note into. Defaults
            to the same ``skills/crystallized/forage_<ts>`` location ``run_forage``
            uses (lazy-imported, so this module stays importable offline).
        source: override the ``source`` label (defaults to doc metadata or
            ``"mineru"``).

    Returns:
        Path to the written note, or ``None`` when there is no markdown to
        forage (no file is written in that case).
    """
    markdown = doc.markdown or ""
    if not markdown.strip():
        return None
    meta = dict(doc.metadata or {})

    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    if output_dir is None:
        try:
            from gleanchwah.learning.forage.runner import CRYSTAL_DIR

            output_dir = CRYSTAL_DIR / f"forage_{ts}"
        except Exception as _exc:  # pragma: no cover - fallback if layout changes
            output_dir = Path(f"forage_{ts}")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    src = source or meta.get("source") or "mineru"
    kind = meta.get("kind") or "document"
    lang = meta.get("lang") or "ch"
    raw_source = meta.get("source") or ""
    url = meta.get("source_url") or (
        raw_source if str(raw_source).startswith(("http://", "https://")) else ""
    )
    title = _first_heading(markdown) or _derive_title(meta, src)
    patterns = _detect_patterns_for_doc(markdown, title, url)
    name = f"forage-mineru-{_slug(title)}"
    content_preview = markdown[:_SNIPPET_LIMIT]
    patterns_bullets = "\n".join(f"- {p}" for p in patterns) or "- (no obvious pattern detected)"
    note = _render_foraged_note(
        name=name,
        source=src,
        title=title,
        url=url,
        kind=kind,
        language=lang,
        ts=ts,
        patterns_csv=",".join(patterns),
        content_preview=content_preview,
        patterns_bullets=patterns_bullets,
    )
    note_path = output_dir / f"{name}.md"
    note_path.write_text(note, "utf-8")
    return note_path
