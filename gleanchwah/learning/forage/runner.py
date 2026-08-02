"""L0 foraging runner — outer self-evolution loop (read-only).

Pipeline:
    forage(spec)  ->  save structured notes  ->  write manifest
    ->  write FORAGE_REPORT.md

This stage is strictly READ-ONLY with respect to the running system:
* Only network GET requests are issued.
* Only NEW files are written under ``skills/crystallized/forage_<ts>/``
  and a markdown report under ``docs/``. No existing module is modified,
  and no behavior changes unless this module is explicitly invoked.

``spec`` is interpreted by the chosen source: a query string for code
search (Gitee), or a URL / URL list for web articles (WeChat, Zhihu,
blogs, docs). The produced notes follow the same frontmatter convention
as ``gleanchwah.learning.crystallizer.SKILL_MD_TEMPLATE`` (with an extra
``category: forage`` marker) so that the L1 distillation stage can pick
them up and crystallize approved patterns into the runtime SkillSystem.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from gleanchwah.learning.forage.oss_adapter import (
    CANDIDATE_PATTERN_HINTS,
    ForageSource,
)
from gleanchwah.learning.forage.quality_gate import evaluate_text

logger = logging.getLogger(__name__)

# gleanchwah/ -> repo root is parents[3] of this file.
_ROOT = Path(__file__).resolve().parents[3]
CRYSTAL_DIR = _ROOT / "gleanchwah" / "skills" / "crystallized"
REPORT_DIR = _ROOT / "docs"

_SNIPPET_LIMIT = 2000
_ARTICLE_LIMIT = 6000


def _detect_patterns(text: str) -> list[str]:
    low = (text or "").lower()
    return [p for p in CANDIDATE_PATTERN_HINTS if p in low]


def _slug(value: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return s or "item"


def _render_note(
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
    # Built with an f-string (not str.format) so that arbitrary braces in
    # the fetched source/article never break rendering.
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


@dataclass
class ForageResult:
    spec: str
    ts: str
    items: list = field(default_factory=list)
    output_dir: str | None = None
    report_path: str | None = None

    def to_dict(self) -> dict:
        return {
            "spec": self.spec,
            "ts": self.ts,
            "count": len(self.items),
            "output_dir": self.output_dir,
            "report_path": self.report_path,
            "items": self.items,
        }


def _dedup_items(found: list, limit: int) -> list:
    seen: set[tuple[str, str]] = set()
    unique: list = []
    for it in found:
        key = (it.source, it.url)
        if key in seen:
            continue
        seen.add(key)
        unique.append(it)
    return unique[:limit]


def _emit_notes(found: list, out: Path, ts: str, gate: bool) -> list[dict]:
    notes: list[dict] = []
    for it in found:
        patterns = _detect_patterns(f"{it.content}\n{it.title}\n{it.url}")
        name = (
            f"forage-{it.source}-{_slug(it.title or it.url)}"
            if it.kind == "article"
            else f"forage-{_slug(it.source)}-{_slug(it.title or it.url)}"
        )
        content_preview = (it.content or "")[:_SNIPPET_LIMIT]
        patterns_bullets = (
            "\n".join(f"- {p}" for p in patterns) or "- (no obvious pattern detected)"
        )
        note = _render_note(
            name=name,
            source=it.source,
            title=it.title or it.url,
            url=it.url,
            kind=it.kind,
            language=it.language,
            ts=ts,
            patterns_csv=",".join(patterns),
            content_preview=content_preview,
            patterns_bullets=patterns_bullets,
        )
        note_path = out / f"{name}.md"
        note_path.write_text(note, "utf-8")
        gate_verdict = evaluate_text(note).decision if gate else "SKIP"
        notes.append(
            {
                "name": name,
                "source": it.source,
                "kind": it.kind,
                "title": it.title,
                "url": it.url,
                "language": it.language,
                "patterns": patterns,
                "note": str(note_path),
                "gate": gate_verdict,
            },
        )
    return notes


def run_forage(
    spec: str | list[str],
    *,
    adapter: ForageSource | None = None,
    limit: int = 8,
    output_dir: Path | None = None,
    report_dir: Path | None = None,
    gate: bool = True,
) -> ForageResult:
    """Run a read-only foraging pass and persist candidate notes.

    Args:
        spec: Source-specific specification (query string for code
            search, URL/URL-list for web articles).
        adapter: Knowledge-source provider (defaults to ``GiteeAdapter``).
        limit: Max candidates kept after de-duplication.
        output_dir: Override notes dir (tests use a temp dir).
        report_dir: Override report dir (tests use a temp dir).

    Returns:
        A ``ForageResult`` describing what was written.
    """
    adapter = adapter or ForageSource()
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = Path(output_dir) if output_dir else (CRYSTAL_DIR / f"forage_{ts}")
    rep = Path(report_dir) if report_dir else REPORT_DIR
    out.mkdir(parents=True, exist_ok=True)

    found = adapter.forage(spec, limit=limit)
    found = _dedup_items(found, limit)
    notes = _emit_notes(found, out, ts, gate)

    manifest = {
        "spec": spec if isinstance(spec, str) else spec,
        "ts": ts,
        "provider": getattr(adapter, "name", "unknown"),
        "count": len(notes),
        "notes": notes,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        "utf-8",
    )

    report_path = _write_report(spec, ts, getattr(adapter, "name", "unknown"), notes, rep)

    return ForageResult(
        spec=spec if isinstance(spec, str) else " ".join(spec),
        ts=ts,
        items=notes,
        output_dir=str(out),
        report_path=str(report_path),
    )


def _write_report(
    spec: str | list[str],
    ts: str,
    provider: str,
    notes: list[dict],
    report_dir: Path,
) -> Path:
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    p = report_dir / f"FORAGE_REPORT_{ts}.md"
    spec_str = spec if isinstance(spec, str) else " ".join(spec)
    lines = [
        f"# Forage Report — {ts}",
        "",
        f"- Spec: `{spec_str}`",
        f"- Provider: {provider}",
        f"- Candidates: {len(notes)}",
        "",
        "## Candidates",
        "",
        "| # | source | kind | title | lang | patterns | gate |",
        "|---|--------|------|-------|------|----------|------|",
    ]
    for i, n in enumerate(notes, 1):
        title = (n["title"] or "").replace("|", "/")
        lines.append(
            f"| {i} | {n['source']} | {n['kind']} | {title} | {n['language']} | {', '.join(n['patterns'])} | {n.get('gate', '-')} |",
        )
    lines += [
        "",
        "## Next steps (L1)",
        "- Distill each candidate via `rag/embedder` + LLM synthesis.",
        "- Validate in `sandbox/executor` before any self-apply.",
        "- Crystallize approved skills into `gleanchwah.core.skills.SkillSystem`.",
        "",
    ]
    p.write_text("\n".join(lines), "utf-8")
    return p


if __name__ == "__main__":
    import argparse

    from gleanchwah.learning.forage.oss_adapter import build_source

    ap = argparse.ArgumentParser(description="L0 read-only knowledge foraging (outer loop)")
    ap.add_argument("spec", help="query string (gitee) or URL/URL-list (web)")
    ap.add_argument(
        "--provider", default="gitee", choices=["gitee", "web", "wechat", "browser", "links"]
    )
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument(
        "--urls",
        help="optional path to a .txt/.urls file (one URL per line); "
        "used instead of positional spec for web provider",
    )
    ap.add_argument("--no-gate", action="store_true", help="skip the quality gate on output notes")
    args = ap.parse_args()

    if args.provider in ("web", "wechat") and args.urls:
        spec: str | list[str] = args.urls
    else:
        spec = args.spec

    result = run_forage(
        spec, adapter=build_source(args.provider), limit=args.limit, gate=not args.no_gate
    )
    print(f"foraged {len(result.items)} candidates -> {result.output_dir}")
    print(f"report: {result.report_path}")
