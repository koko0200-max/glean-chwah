"""测试 gleanchwah.core.plugin_manager — 插件管理器。"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from gleanchwah.core.plugin_manager import (
    PluginManager,
    _scan_plugin_safety,
    sign_plugin_package,
    verify_plugin_signature,
)


@pytest.fixture
def temp_plugins_dir(tmp_path):
    """创建临时插件目录。"""
    builtin = tmp_path / "builtin"
    user = tmp_path / "user"
    builtin.mkdir()
    user.mkdir()
    return builtin, user


@pytest.fixture
def sample_plugin_dir(tmp_path):
    """创建示例插件目录（含 plugin.json）。"""
    plugin_dir = tmp_path / "sample-plugin"
    plugin_dir.mkdir()
    (plugin_dir / "plugin.json").write_text(
        json.dumps(
            {
                "name": "sample-plugin",
                "version": "1.0.0",
                "description": "测试插件",
                "skills": ["web_search", "file_ops"],
            }
        ),
        encoding="utf-8",
    )
    return plugin_dir


@pytest.fixture
def manager(temp_plugins_dir):
    """创建 PluginManager 实例。"""
    builtin, user = temp_plugins_dir
    return PluginManager(builtin_dir=str(builtin), user_dir=str(user))


# ── 初始化 ────────────────────────────────────────────────────────────────


def test_create_manager():
    """测试创建 PluginManager。"""
    mgr = PluginManager()
    assert mgr.list() == []


def test_manager_creates_dirs(tmp_path):
    """测试自动创建用户插件目录。"""
    user_dir = tmp_path / "plugins"
    PluginManager(user_dir=str(user_dir))
    assert user_dir.exists()


# ── 发现 ──────────────────────────────────────────────────────────────────


def test_discover_all(manager, sample_plugin_dir, temp_plugins_dir):
    """测试发现所有插件。"""
    builtin_dir, _ = temp_plugins_dir
    # 复制插件到 builtin 目录
    import shutil

    shutil.copytree(sample_plugin_dir, builtin_dir / "sample-plugin")

    count = manager.discover_all()
    assert count == 1
    assert manager.get("sample-plugin") is not None


def test_discover_skips_underscore_dirs(manager, temp_plugins_dir):
    """测试跳过下划线开头的目录。"""
    builtin_dir, _ = temp_plugins_dir
    hidden_dir = builtin_dir / "_hidden"
    hidden_dir.mkdir()
    (hidden_dir / "plugin.json").write_text(json.dumps({"name": "_hidden"}), encoding="utf-8")

    count = manager.discover_all()
    assert count == 0  # _hidden 被跳过


def test_discover_empty_dirs(manager):
    """测试扫描空目录。"""
    count = manager.discover_all()
    assert count == 0


# ── 加载 ──────────────────────────────────────────────────────────────────


def test_load_plugin(manager, sample_plugin_dir, temp_plugins_dir):
    """测试加载插件。"""
    builtin_dir, _ = temp_plugins_dir
    import shutil

    shutil.copytree(sample_plugin_dir, builtin_dir / "sample-plugin")

    manager.discover_all()
    result = manager.load("sample-plugin")
    assert result is True
    plugin = manager.get("sample-plugin")
    assert plugin.state == "loaded"


def test_load_nonexistent_plugin(manager):
    """测试加载不存在的插件。"""
    result = manager.load("nonexistent")
    assert result is False


def test_load_already_loaded(manager, sample_plugin_dir, temp_plugins_dir):
    """测试重复加载已加载的插件。"""
    builtin_dir, _ = temp_plugins_dir
    import shutil

    shutil.copytree(sample_plugin_dir, builtin_dir / "sample-plugin")

    manager.discover_all()
    manager.load("sample-plugin")
    result = manager.load("sample-plugin")  # 第二次加载
    assert result is True  # 不报错


# ── 激活/停用 ─────────────────────────────────────────────────────────────


def test_activate_plugin(manager, sample_plugin_dir, temp_plugins_dir):
    """测试激活插件。"""
    builtin_dir, _ = temp_plugins_dir
    import shutil

    shutil.copytree(sample_plugin_dir, builtin_dir / "sample-plugin")

    manager.discover_all()
    manager.load("sample-plugin")
    result = manager.activate("sample-plugin")
    assert result is True
    plugin = manager.get("sample-plugin")
    assert plugin.state == "activated"


def test_deactivate_plugin(manager, sample_plugin_dir, temp_plugins_dir):
    """测试停用插件。"""
    builtin_dir, _ = temp_plugins_dir
    import shutil

    shutil.copytree(sample_plugin_dir, builtin_dir / "sample-plugin")

    manager.discover_all()
    manager.load("sample-plugin")
    manager.activate("sample-plugin")
    result = manager.deactivate("sample-plugin")
    assert result is True
    plugin = manager.get("sample-plugin")
    assert plugin.state == "deactivated"


# ── 查询 ──────────────────────────────────────────────────────────────────


def test_list_by_state(manager, sample_plugin_dir, temp_plugins_dir):
    """测试按状态过滤插件列表。"""
    builtin_dir, _ = temp_plugins_dir
    import shutil

    shutil.copytree(sample_plugin_dir, builtin_dir / "sample-plugin")

    manager.discover_all()
    discovered = manager.list(state_filter="discovered")
    assert len(discovered) == 1

    activated = manager.list(state_filter="activated")
    assert len(activated) == 0


def test_get_skills_for_plugin(manager, sample_plugin_dir, temp_plugins_dir):
    """测试获取插件的技能列表。"""
    builtin_dir, _ = temp_plugins_dir
    import shutil

    shutil.copytree(sample_plugin_dir, builtin_dir / "sample-plugin")

    manager.discover_all()
    skills = manager.get_skills_for_plugin("sample-plugin")
    assert len(skills) > 0
    assert "web_search" in skills or any("web_search" in s for s in skills)


def test_get_nonexistent_plugin(manager):
    """测试获取不存在的插件返回 None。"""
    assert manager.get("nonexistent") is None


# ── 安装/卸载 ─────────────────────────────────────────────────────────────


def test_install_from_dir(manager, sample_plugin_dir):
    """测试从目录安装插件。"""
    name = manager.install_from_dir(str(sample_plugin_dir))
    assert name == "sample-plugin"
    assert manager.get("sample-plugin") is not None


def test_install_from_dir_no_manifest(tmp_path, manager):
    """测试安装无 plugin.json 的目录。"""
    empty = tmp_path / "empty"
    empty.mkdir()
    result = manager.install_from_dir(str(empty))
    assert result is None


def test_uninstall_plugin(manager, sample_plugin_dir):
    """测试卸载插件。"""
    manager.install_from_dir(str(sample_plugin_dir))
    result = manager.uninstall("sample-plugin")
    assert result is True
    assert manager.get("sample-plugin") is None


def test_uninstall_nonexistent(manager):
    """测试卸载不存在的插件。"""
    result = manager.uninstall("nonexistent")
    assert result is False


# ── 安全扫描 ──────────────────────────────────────────────────────────────


def test_scan_plugin_safety_clean(tmp_path):
    """测试安全扫描干净的插件源码。"""
    plugin = tmp_path / "clean"
    plugin.mkdir()
    (plugin / "main.py").write_text("def hello():\n    return 'world'\n", encoding="utf-8")

    findings = _scan_plugin_safety(plugin)
    assert findings == []


def test_scan_plugin_safety_detects_eval(tmp_path):
    """测试安全扫描检测 eval。"""
    plugin = tmp_path / "dangerous"
    plugin.mkdir()
    (plugin / "evil.py").write_text("result = eval(user_input)\n", encoding="utf-8")

    findings = _scan_plugin_safety(plugin)
    assert len(findings) > 0
    assert any("eval" in f.lower() for f in findings)


def test_scan_plugin_safety_detects_exec(tmp_path):
    """测试安全扫描检测 exec。"""
    plugin = tmp_path / "dangerous2"
    plugin.mkdir()
    (plugin / "evil.py").write_text("exec(code_string)\n", encoding="utf-8")

    findings = _scan_plugin_safety(plugin)
    assert len(findings) > 0


def test_scan_plugin_safety_detects_os_system(tmp_path):
    """测试安全扫描检测 os.system。"""
    plugin = tmp_path / "dangerous3"
    plugin.mkdir()
    (plugin / "evil.py").write_text("import os; os.system('rm -rf /')\n", encoding="utf-8")

    findings = _scan_plugin_safety(plugin)
    assert len(findings) > 0


# ── 签名验证 ──────────────────────────────────────────────────────────────


def test_sign_and_verify_plugin(tmp_path):
    """测试签名生成和验证。"""
    plugin = tmp_path / "signed"
    plugin.mkdir()
    (plugin / "main.py").write_text("print('hello')\n", encoding="utf-8")
    (plugin / "plugin.json").write_text('{"name":"signed"}', encoding="utf-8")

    secret = "test-secret-12345"
    signature = sign_plugin_package(secret, plugin)
    assert signature.startswith("sha256=")

    # 验证通过
    assert verify_plugin_signature(secret, plugin, signature) is True


def test_verify_invalid_signature(tmp_path):
    """测试无效签名验证失败。"""
    plugin = tmp_path / "bad-sig"
    plugin.mkdir()
    (plugin / "main.py").write_text("print(1)\n", encoding="utf-8")

    secret = "test-secret"
    assert verify_plugin_signature(secret, plugin, "sha256=badsignature") is False


def test_verify_no_signature(tmp_path):
    """测试无签名时验证失败。"""
    plugin = tmp_path / "no-sig"
    plugin.mkdir()
    (plugin / "main.py").write_text("print(1)\n", encoding="utf-8")

    secret = "test-secret"
    assert verify_plugin_signature(secret, plugin, None) is False


# ── 列表查询 ──────────────────────────────────────────────────────────────


def test_list_available_plugins():
    """测试列出可用插件（mock 数据）。"""
    with patch("urllib.request.urlopen", side_effect=OSError("network disabled")):
        plugins = PluginManager.list_available_plugins()
    assert len(plugins) > 0
    for p in plugins:
        assert p["name"].startswith("gleanchwah-plugin-")


def test_list_available_plugins_with_query():
    """测试查询特定插件。"""
    with patch("urllib.request.urlopen", side_effect=OSError("network disabled")):
        plugins = PluginManager.list_available_plugins(query="web")
    assert len(plugins) >= 1
    for p in plugins:
        assert "web" in p["name"].lower() or "web" in p.get("summary", "").lower()
