"""Tests for skill scaffolding and the online registry service."""

import pytest

from gleanchwah.community import scaffold, service


def test_scaffold_creates_files(tmp_path):
    d = scaffold.scaffold_skill("my_skill", tmp_path, description="demo", author="me")
    assert d.is_dir()
    assert (d / "SKILL.md").exists()
    assert (d / "skill.py").exists()
    assert (d / "meta.json").exists()


def test_scaffold_invalid_name(tmp_path):
    with pytest.raises(ValueError):
        scaffold.scaffold_skill("bad name!", tmp_path)


def test_submit_and_get(tmp_path, monkeypatch):
    # Point the service registry at a temp file
    monkeypatch.setattr(service, "_REGISTRY_PATH", tmp_path / "registry.json")
    entry = {
        "name": "test_skill",
        "version": "1.2.3",
        "description": "demo",
        "source_url": "file://x",
    }
    ok, msg = service.submit_skill(entry)
    assert ok
    assert service.get_skill("test_skill")["version"] == "1.2.3"


def test_submit_invalid_version(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "_REGISTRY_PATH", tmp_path / "registry.json")
    ok, msg = service.submit_skill(
        {"name": "x", "version": "notsemver", "description": "d", "source_url": "u"}
    )
    assert not ok
    assert "SemVer" in msg


def test_render_entry_from_scaffold(tmp_path):
    d = scaffold.scaffold_skill("rendered", tmp_path)
    entry = scaffold.render_entry_from_skill(d)
    assert entry["name"] == "rendered"
    assert "source_url" in entry
