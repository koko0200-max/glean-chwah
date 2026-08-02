"""GleanChwah Hub registry model & validator.

Mirrors the registry patterns observed in top open-source communities:
a single JSON catalog (``registry.json``) listing skills by source URL +
SemVer version + metadata, validated by CI before merge.

Pure stdlib — no network, no heavy deps. Unit-testable and CI-runnable offline.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Fields an entry in registry.json must carry.
REQUIRED_ENTRY_FIELDS = ("name", "version", "description", "source_url")
# Fields a referenced SKILL.md frontmatter must carry.
REQUIRED_SKILL_FRONTMATTER = ("name", "version", "description", "category")

_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+([-.][0-9A-Za-z.-]+)?$")


def is_valid_semver(value: str) -> bool:
    """Return True if *value* looks like MAJOR.MINOR.PATCH (+ optional pre/build)."""
    return bool(_SEMVER_RE.match(value or ""))


@dataclass
class SkillEntry:
    name: str
    version: str
    description: str
    source_url: str
    category: str = "uncategorized"
    tags: list[str] = field(default_factory=list)
    compatibility: str = ""
    author: str = ""
    license: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> SkillEntry:
        return cls(
            name=data["name"],
            version=data["version"],
            description=data["description"],
            source_url=data["source_url"],
            category=data.get("category", "uncategorized"),
            tags=list(data.get("tags", []) or []),
            compatibility=data.get("compatibility", ""),
            author=data.get("author", ""),
            license=data.get("license", ""),
        )

    def to_dict(self) -> dict:
        out: dict[str, Any] = {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "source_url": self.source_url,
        }
        if self.category and self.category != "uncategorized":
            out["category"] = self.category
        if self.tags:
            out["tags"] = self.tags
        if self.compatibility:
            out["compatibility"] = self.compatibility
        if self.author:
            out["author"] = self.author
        if self.license:
            out["license"] = self.license
        return out


@dataclass
class ValidationIssue:
    skill: str
    message: str

    def as_dict(self) -> dict[str, str]:
        """Serialise the issue to a plain dict for API responses."""
        return {"skill": self.skill, "message": self.message}


@dataclass
class ValidationReport:
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues

    def as_text(self) -> str:
        if not self.issues:
            return "OK"
        return "\n".join(f"[{i.skill}] {i.message}" for i in self.issues)


def _load_frontmatter(path: Path) -> dict:
    """Parse a minimal YAML frontmatter block (``---`` delimited) into a dict."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[3:end].strip("\n")
    fm: dict[str, str] = {}
    for line in block.splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            fm[key] = value
    return fm


def _validate_skill_entry(
    idx: int, raw: dict, seen: set[str], base: Path, check_skill_files: bool
) -> list[ValidationIssue]:
    """验证单个技能条目，返回问题列表。"""
    issues: list[ValidationIssue] = []
    name = str(raw.get("name", f"#{idx}"))
    for field_name in REQUIRED_ENTRY_FIELDS:
        if not raw.get(field_name):
            issues.append(ValidationIssue(name, f"missing required field '{field_name}'"))
    if raw.get("version") and not is_valid_semver(str(raw["version"])):
        issues.append(ValidationIssue(name, f"version '{raw['version']}' is not SemVer"))
    if name in seen:
        issues.append(ValidationIssue(name, "duplicate skill name"))
    seen.add(name)

    if check_skill_files and raw.get("skill_file"):
        skill_path = base / raw["skill_file"]
        if not skill_path.exists():
            issues.append(ValidationIssue(name, f"skill_file '{raw['skill_file']}' not found"))
        else:
            fm = _load_frontmatter(skill_path)
            for fm_field in REQUIRED_SKILL_FRONTMATTER:
                if not fm.get(fm_field):
                    issues.append(ValidationIssue(name, f"skill frontmatter missing '{fm_field}'"))
            if fm.get("version") and not is_valid_semver(fm["version"]):
                issues.append(ValidationIssue(name, "skill frontmatter version not SemVer"))
    return issues


def validate_registry(registry_path: Path, *, check_skill_files: bool = True) -> ValidationReport:
    """Validate a registry.json file and (optionally) referenced SKILL.md files."""
    report = ValidationReport()
    if not registry_path.exists():
        report.issues.append(ValidationIssue(registry_path.name, "registry file not found"))
        return report
    try:
        data = json.loads(registry_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        report.issues.append(ValidationIssue(registry_path.name, f"invalid JSON: {exc}"))
        return report

    skills = data.get("skills") or data.get("plugins") or []
    if not isinstance(skills, list):
        report.issues.append(ValidationIssue(registry_path.name, "'skills' must be a list"))
        return report

    seen: set[str] = set()
    base = registry_path.parent
    for idx, raw in enumerate(skills):
        if not isinstance(raw, dict):
            report.issues.append(ValidationIssue(f"#{idx}", "entry must be an object"))
            continue
        report.issues.extend(_validate_skill_entry(idx, raw, seen, base, check_skill_files))
    return report


def load_registry(registry_path: Path) -> list[SkillEntry]:
    """Load registry.json into a list of :class:`SkillEntry` (no validation)."""
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    skills = data.get("skills") or data.get("plugins") or []
    return [SkillEntry.from_dict(s) for s in skills if isinstance(s, dict)]
