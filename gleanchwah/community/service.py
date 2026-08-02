"""Online registry service — in-process catalog backed by ``community/registry.json``.

Exposes a small CRUD layer used by the FastAPI endpoints and CLI:

    GET    /api/registry/skills
    GET    /api/registry/skills/{name}
    POST   /api/registry/submit        (contributor submission)
    POST   /api/registry/validate

Submissions are appended to ``registry.json`` (and validated first).  This
gives the project a real "online registry" surface without an external DB,
while remaining trivially portable (single JSON file) and CI-validatable.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from gleanchwah.community.registry import (
    ValidationIssue,
    ValidationReport,
    is_valid_semver,
    validate_registry,
)

_REGISTRY_PATH = Path(__file__).resolve().parents[1] / "community" / "registry.json"

_lock = threading.RLock()


def registry_path() -> Path:
    return _REGISTRY_PATH


def _read_all() -> dict[str, Any]:
    if not _REGISTRY_PATH.exists():
        return {"skills": []}
    try:
        return json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"skills": []}


def _write_all(data: dict[str, Any]) -> None:
    _REGISTRY_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def list_skills(category: str | None = None, keyword: str | None = None) -> list[dict[str, Any]]:
    """Return registry entries as dicts, optionally filtered."""
    data = _read_all()
    entries = list(data.get("skills", []))
    if category:
        entries = [e for e in entries if e.get("category") == category]
    if keyword:
        kw = keyword.lower()
        entries = [
            e
            for e in entries
            if kw in e.get("name", "").lower()
            or kw in e.get("description", "").lower()
            or kw in ",".join(e.get("tags", []))
        ]
    return entries


def get_skill(name: str) -> dict[str, Any] | None:
    for e in _read_all().get("skills", []):
        if e.get("name") == name:
            return e
    return None


def validate_entry(entry: dict[str, Any]) -> ValidationReport:
    """Validate a single submission's fields."""
    report = ValidationReport()
    for field_name in ("name", "version", "description", "source_url"):
        if not entry.get(field_name):
            report.issues.append(
                ValidationIssue(
                    str(entry.get("name", "?")), f"missing required field '{field_name}'"
                )
            )
    if entry.get("version") and not is_valid_semver(str(entry["version"])):
        report.issues.append(
            ValidationIssue(
                str(entry.get("name", "?")), f"version '{entry['version']}' is not SemVer"
            )
        )
    return report


def submit_skill(entry: dict[str, Any]) -> tuple[bool, str]:
    """Append a validated entry to the registry.

    Returns (success, message).
    """
    report = validate_entry(entry)
    if not report.ok:
        return False, report.as_text()

    with _lock:
        data = _read_all()
        skills = data.setdefault("skills", [])
        name = entry["name"]
        for existing in skills:
            if existing.get("name") == name:
                # Update in place (new version submission)
                if (
                    is_valid_semver(str(existing.get("version", "0.0.0")))
                    and is_valid_semver(str(entry.get("version", "0.0.0")))
                    and _semver_lt(existing["version"], entry["version"])
                ):
                    existing.update(entry)
                    _write_all(data)
                    return True, f"updated {name} to {entry['version']}"
                return False, f"skill '{name}' already exists (use a newer version to update)"
        skills.append(entry)
        _write_all(data)
    return True, f"added {name} {entry.get('version')}"


def _semver_lt(a: str, b: str) -> bool:
    def _parts(v: str):
        core = v.split("-")[0].split("+")[0]
        return [int(x) for x in core.split(".") if x.isdigit()]

    return _parts(a) < _parts(b)


def validate_registry_file() -> ValidationReport:
    return validate_registry(_REGISTRY_PATH)
