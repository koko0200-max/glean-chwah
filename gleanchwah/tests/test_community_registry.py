import json
from pathlib import Path

from gleanchwah.community.registry import (
    SkillEntry,
    ValidationReport,
    is_valid_semver,
    load_registry,
    validate_registry,
)


def _write_registry(directory: Path, skills) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "registry.json").write_text(
        json.dumps({"name": "test-hub", "skills": skills}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return directory / "registry.json"


def test_valid_empty_registry(tmp_path):
    path = _write_registry(tmp_path, [])
    assert validate_registry(path).ok


def test_missing_required_field(tmp_path):
    # missing description + source_url
    path = _write_registry(tmp_path, [{"name": "x", "version": "1.0.0"}])
    report = validate_registry(path)
    assert not report.ok
    messages = " ".join(i.message for i in report.issues)
    assert "description" in messages and "source_url" in messages


def test_bad_semver(tmp_path):
    path = _write_registry(
        tmp_path,
        [{"name": "x", "version": "1.0", "description": "d", "source_url": "https://e/x"}],
    )
    report = validate_registry(path)
    assert not report.ok
    assert any("SemVer" in i.message for i in report.issues)


def test_duplicate_name(tmp_path):
    entry = {"name": "x", "version": "1.0.0", "description": "d", "source_url": "https://e/x"}
    path = _write_registry(tmp_path, [entry, dict(entry)])
    report = validate_registry(path)
    assert any("duplicate" in i.message for i in report.issues)


def test_load_registry(tmp_path):
    entry = {
        "name": "x",
        "version": "1.0.0",
        "description": "d",
        "source_url": "https://e/x",
        "category": "rag",
        "tags": ["a", "b"],
    }
    path = _write_registry(tmp_path, [entry])
    skills = load_registry(path)
    assert len(skills) == 1
    assert isinstance(skills[0], SkillEntry)
    assert skills[0].name == "x"
    assert skills[0].category == "rag"
    assert skills[0].tags == ["a", "b"]


def test_is_valid_semver():
    assert is_valid_semver("1.2.3")
    assert is_valid_semver("0.1.0")
    assert is_valid_semver("1.0.0-rc.1")
    assert not is_valid_semver("1.0")
    assert not is_valid_semver("v1.0.0")
    assert not is_valid_semver("")


def test_skill_file_frontmatter_check(tmp_path):
    path = _write_registry(
        tmp_path,
        [
            {
                "name": "x",
                "version": "1.0.0",
                "description": "d",
                "source_url": "https://e/x",
                "skill_file": "skills/x/SKILL.md",
            }
        ],
    )
    skill_dir = tmp_path / "skills" / "x"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: x\nversion: 1.0.0\ndescription: d\ncategory: rag\n---\n# x\n",
        encoding="utf-8",
    )
    assert validate_registry(path).ok

    # break the frontmatter -> should fail
    (skill_dir / "SKILL.md").write_text("# x\nno frontmatter\n", encoding="utf-8")
    report = validate_registry(path)
    assert not report.ok
    assert any("frontmatter" in i.message for i in report.issues)


def test_report_as_text_ok():
    assert ValidationReport().as_text() == "OK"
