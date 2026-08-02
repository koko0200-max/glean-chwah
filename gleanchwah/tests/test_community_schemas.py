"""Validate community resource JSON files against published schemas."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest

COMMUNITY_ROOT = Path(__file__).resolve().parents[2] / "community"
SCHEMA_ROOT = COMMUNITY_ROOT / "schemas"


def _load_schema(name: str) -> dict[str, Any]:
    path = SCHEMA_ROOT / f"{name}.json"
    if not path.exists():
        pytest.fail(f"Schema not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _iter_json(kind: str) -> list[Path]:
    directory = COMMUNITY_ROOT / kind
    if not directory.exists():
        return []
    return sorted(p for p in directory.iterdir() if p.suffix == ".json")


@pytest.mark.parametrize(
    ("kind", "schema_name"),
    [
        ("agents", "agent"),
        ("mcp-servers", "mcp-server"),
        ("packs", "pack"),
        ("workflows", "workflow"),
    ],
)
def test_community_resources_match_schema(kind: str, schema_name: str) -> None:
    """Every community resource of the given kind must validate against its schema."""
    schema = _load_schema(schema_name)
    files = _iter_json(kind)
    assert files, f"No {kind} JSON files found under {COMMUNITY_ROOT / kind}"
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        jsonschema.validate(instance=data, schema=schema)


def test_registry_matches_schema() -> None:
    """The top-level community registry must validate against the registry schema."""
    schema = _load_schema("registry")
    path = COMMUNITY_ROOT / "registry.json"
    assert path.exists(), "Community registry.json not found"
    data = json.loads(path.read_text(encoding="utf-8"))
    jsonschema.validate(instance=data, schema=schema)


def test_registry_references_exist() -> None:
    """Every skill listed in the registry must point to an existing resource file."""
    registry = json.loads((COMMUNITY_ROOT / "registry.json").read_text(encoding="utf-8"))
    skills = registry.get("skills", [])
    category_to_dir = {
        "agent": "agents",
        "mcp-server": "mcp-servers",
        "pack": "packs",
        "workflow": "workflows",
    }
    for skill in skills:
        category = skill.get("category")
        name = skill.get("name")
        if category not in category_to_dir or not name:
            continue
        resource_path = COMMUNITY_ROOT / category_to_dir[category] / f"{name}.json"
        assert resource_path.exists(), f"Registry references missing resource: {resource_path}"


def test_resource_filenames_match_name() -> None:
    """Each community resource file name must match its internal 'name' field."""
    mapping = [
        ("agents", "agent"),
        ("mcp-servers", "mcp-server"),
        ("packs", "pack"),
        ("workflows", "workflow"),
    ]
    for kind, _schema_name in mapping:
        for path in _iter_json(kind):
            data = json.loads(path.read_text(encoding="utf-8"))
            assert "name" in data, f"{path} missing 'name' field"
            assert path.stem == data["name"], (
                f"{path} filename does not match name='{data['name']}'"
            )
