"""Lineage audit — provenance tracing for GleanChwah's outer self-evolution loop.

Every skill that survives the outer loop (L0→L1→L2) leaves a provenance trail:

    foraged note (URL/title) -> crystallized skill file
                              -> applied  (merged into master @ commit SHA)
                              -> (optional) rolled_back

The audit is a JSON-lines log (append-only, thread-safe) under
``docs/evolution/lineage.jsonl``. It gives the system an auditable "genome":
who learned what, from where, and whether it stuck. This is the backbone of
the L2 lineage-backtrace guardrail.

.. note::
    This ``LineageAudit`` tracks the **outer loop** (foraging → L1 → L2).
    For the **inner GEP evolution cycle** (gene mutation/selection), see
    :class:`gleanchwah.learning.gep.evolution_audit.EvolutionAudit`.
"""

# gleanchwah/gep/lineage_audit.py (renamed 2026-07-27 from evolution_audit.py
# to disambiguate from learning/gep/evolution_audit.py which tracks the
# inner GEP gene-evolution cycle).
from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

logger = logging.getLogger(__name__)

# gleanchwah/gep/evolution_audit.py -> parents[2] == repo root
_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AUDIT_DIR = _ROOT / "docs" / "evolution"
DEFAULT_AUDIT_FILE = DEFAULT_AUDIT_DIR / "lineage.jsonl"

# Lifecycle stages a skill can occupy.
STAGE_FORAGED = "foraged"
STAGE_CRYSTALLIZED = "crystallized"
STAGE_APPLIED = "applied"
STAGE_ROLLED_BACK = "rolled_back"


@dataclass
class LineageRecord:
    """A single lineage event for one skill."""

    ts: str
    skill_name: str
    stage: str
    origin_url: str | None = None
    origin_title: str | None = None
    source: str | None = None  # gitee | wechat | web
    kind: str | None = None
    skill_file: str | None = None
    branch: str | None = None
    commit_sha: str | None = None
    verdict: str | None = None
    note: str | None = None

    def to_jsonl(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


class LineageAudit:
    """Append-only, thread-safe lineage log for the outer evolution loop."""

    def __init__(self, audit_file: Path | str = DEFAULT_AUDIT_FILE) -> None:
        self._path = Path(audit_file)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    # ── Write ──────────────────────────────────────────────────────────

    def append(self, rec: LineageRecord) -> None:
        with self._lock, self._path.open("a", encoding="utf-8") as f:
            f.write(rec.to_jsonl() + "\n")

    def record(
        self,
        *,
        skill_name: str,
        stage: str,
        origin_url: str | None = None,
        origin_title: str | None = None,
        source: str | None = None,
        kind: str | None = None,
        skill_file: str | None = None,
        branch: str | None = None,
        commit_sha: str | None = None,
        verdict: str | None = None,
        note: str | None = None,
    ) -> LineageRecord:
        """Record a lineage event and return the written record."""
        rec = LineageRecord(
            ts=datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
            skill_name=skill_name,
            stage=stage,
            origin_url=origin_url,
            origin_title=origin_title,
            source=source,
            kind=kind,
            skill_file=skill_file,
            branch=branch,
            commit_sha=commit_sha,
            verdict=verdict,
            note=note,
        )
        self.append(rec)
        return rec

    # ── Read ───────────────────────────────────────────────────────────

    def _load(self) -> list[LineageRecord]:
        if not self._path.exists():
            return []
        out: list[LineageRecord] = []
        for line in self._path.read_text("utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(LineageRecord(**json.loads(line)))
            except Exception as _exc:  # pragma: no cover - corrupt line
                continue
        return out

    def history(self, skill_name: str) -> list[LineageRecord]:
        """Return every lineage record for a given skill, oldest first."""
        return [r for r in self._load() if r.skill_name == skill_name]

    def all(self) -> list[LineageRecord]:
        """Return all lineage records, oldest first."""
        return self._load()

    def summary(self) -> dict:
        """Aggregate stats across the whole audit log."""
        recs = self._load()
        by_stage: dict[str, int] = {}
        skills: set[str] = set()
        for r in recs:
            by_stage[r.stage] = by_stage.get(r.stage, 0) + 1
            skills.add(r.skill_name)
        return {
            "total_records": len(recs),
            "unique_skills": len(skills),
            "by_stage": by_stage,
            "audit_file": str(self._path),
        }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Inspect the evolution audit log")
    ap.add_argument("--skill", default=None, help="filter by skill name")
    ap.add_argument("--summary", action="store_true", help="print aggregate stats")
    args = ap.parse_args()

    audit = LineageAudit()
    if args.summary:
        print(json.dumps(audit.summary(), ensure_ascii=False, indent=2))
    elif args.skill:
        for r in audit.history(args.skill):
            print(r.to_jsonl())
    else:
        for r in audit.all():
            print(r.to_jsonl())
