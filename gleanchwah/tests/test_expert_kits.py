"""测试 gleanchwah.core.expert_kits — 专家工具包注册表。"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from gleanchwah.core.expert_kits import KITS_DIR, ExpertKits
from gleanchwah.types import ExpertKit


@pytest.fixture
def kits():
    """创建全新 ExpertKits 实例。"""
    return ExpertKits()


@pytest.fixture
def sample_kit_json(tmp_path):
    """创建示例 kit JSON 文件。"""
    kit_data = {
        "name": "test-developer",
        "description": "测试开发者工具包",
        "skills": ["web_search", "code_execution", "file_operations"],
        "icon": "🔧",
    }
    kit_file = tmp_path / "test-developer.json"
    kit_file.write_text(json.dumps(kit_data), encoding="utf-8")
    return kit_file


# ── 初始化 ────────────────────────────────────────────────────────────────


def test_create_expert_kits(kits):
    """测试创建 ExpertKits 实例。"""
    assert isinstance(kits, ExpertKits)
    assert kits.list() == []


def test_kits_dir_exists():
    """测试 KITS_DIR 是有效的路径。"""
    assert isinstance(KITS_DIR, Path)


# ── 文件加载 ──────────────────────────────────────────────────────────────


def test_load_from_file(kits, sample_kit_json):
    """测试从 JSON 文件加载 kit。"""
    kit = kits.load_from_file(str(sample_kit_json))
    assert isinstance(kit, ExpertKit)
    assert kit.name == "test-developer"
    assert kit.description == "测试开发者工具包"
    assert kit.skills == ["web_search", "code_execution", "file_operations"]
    assert kit.icon == "🔧"


def test_load_from_file_not_found(kits):
    """测试加载不存在的文件抛出异常。"""
    with pytest.raises(FileNotFoundError):
        kits.load_from_file("/nonexistent/path/kit.json")


def test_load_from_file_invalid_json(tmp_path, kits):
    """测试加载无效 JSON 文件抛出异常。"""
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("not valid json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        kits.load_from_file(str(bad_file))


def test_load_from_file_missing_required_field(tmp_path, kits):
    """测试加载缺少必需字段的 kit 抛出 KeyError。"""
    bad_file = tmp_path / "bad.json"
    bad_file.write_text('{"description": "no name field"}', encoding="utf-8")
    with pytest.raises(KeyError):
        kits.load_from_file(str(bad_file))


# ── 目录扫描 ──────────────────────────────────────────────────────────────


def test_scan_directory(tmp_path, kits):
    """测试扫描目录加载所有 JSON kit 文件。"""
    # 创建多个 kit 文件
    (tmp_path / "kit-a.json").write_text(
        json.dumps({"name": "kit-a", "skills": ["s1"]}), encoding="utf-8"
    )
    (tmp_path / "kit-b.json").write_text(
        json.dumps({"name": "kit-b", "skills": ["s2", "s3"]}), encoding="utf-8"
    )

    count = kits.scan_directory(str(tmp_path))
    assert count == 2
    assert kits.get("kit-a") is not None
    assert kits.get("kit-b") is not None


def test_scan_directory_not_found(kits):
    """测试扫描不存在的目录。"""
    count = kits.scan_directory("/nonexistent/dir")
    assert count == 0


def test_scan_directory_empty(tmp_path, kits):
    """测试扫描空目录。"""
    count = kits.scan_directory(str(tmp_path))
    assert count == 0


def test_scan_directory_skips_invalid_files(tmp_path, kits):
    """测试扫描时跳过无效文件。"""
    (tmp_path / "valid.json").write_text(
        json.dumps({"name": "valid", "skills": ["s1"]}), encoding="utf-8"
    )
    (tmp_path / "invalid.json").write_text("not json", encoding="utf-8")

    count = kits.scan_directory(str(tmp_path))
    assert count == 1  # 只加载有效文件
    assert kits.get("valid") is not None


# ── 查询 ──────────────────────────────────────────────────────────────────


def test_get_existing_kit(kits, sample_kit_json):
    """测试获取已注册的 kit。"""
    kit = kits.load_from_file(str(sample_kit_json))
    kits._kits[kit.name] = kit
    assert kits.get("test-developer") is not None


def test_get_nonexistent_kit(kits):
    """测试获取不存在的 kit 返回 None。"""
    assert kits.get("nonexistent") is None


def test_list_kits(kits, sample_kit_json):
    """测试列出所有 kit。"""
    kit = kits.load_from_file(str(sample_kit_json))
    kits._kits[kit.name] = kit
    all_kits = kits.list()
    assert len(all_kits) == 1


def test_names(kits, sample_kit_json):
    """测试获取所有 kit 名称。"""
    kit = kits.load_from_file(str(sample_kit_json))
    kits._kits[kit.name] = kit
    names = kits.names()
    assert "test-developer" in names


# ── 应用 ──────────────────────────────────────────────────────────────────


def test_apply_kit_to_skill_system(kits, sample_kit_json):
    """测试将 kit 应用到技能系统。"""
    kit = kits.load_from_file(str(sample_kit_json))
    kits._kits[kit.name] = kit

    mock_system = MagicMock()
    mock_system.get.return_value = None  # 所有技能都不存在

    registered = kits.apply("test-developer", mock_system)
    assert registered == 3  # 3 个技能
    assert mock_system.register.call_count == 3


def test_apply_kit_skips_existing_skills(kits, sample_kit_json):
    """测试应用时跳过已存在的技能。"""
    kit = kits.load_from_file(str(sample_kit_json))
    kits._kits[kit.name] = kit

    mock_system = MagicMock()
    # 前两个技能已存在
    mock_system.get.side_effect = ["exists", "exists", None]

    registered = kits.apply("test-developer", mock_system)
    assert registered == 1  # 只注册了一个新技能


def test_apply_unknown_kit_raises(kits, sample_kit_json):
    """测试应用不存在的 kit 抛出 ValueError。"""
    mock_system = MagicMock()
    with pytest.raises(ValueError, match="Unknown expert kit"):
        kits.apply("unknown-kit", mock_system)
