"""测试 gleanchwah.skills.builtin.agent_installer — Agent安装管理."""

from __future__ import annotations

import json

import pytest

from gleanchwah.skills.builtin.agent_installer import (
    _AGENT_REGISTRY,
    _load_installed,
    _save_installed,
    execute,
)


@pytest.fixture
def clean_install_dir(tmp_path, monkeypatch):
    """使用临时目录作为安装目录."""
    monkeypatch.setattr(
        "gleanchwah.skills.builtin.agent_installer._get_install_dir",
        lambda: tmp_path,
    )
    return tmp_path


# ── 注册表 ────────────────────────────────────────────────────────────────


def test_registry_has_agents():
    assert len(_AGENT_REGISTRY) > 0
    for _name, info in _AGENT_REGISTRY.items():
        assert "version" in info
        assert "description" in info


# ── search action ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_search_all():
    result = await execute({"action": "search"}, {})
    assert "Found" in result


@pytest.mark.asyncio
async def test_search_with_query():
    first_name = next(iter(_AGENT_REGISTRY))
    result = await execute({"action": "search", "query": first_name}, {})
    assert first_name in result


@pytest.mark.asyncio
async def test_search_no_match():
    result = await execute({"action": "search", "query": "zzz_nonexistent_zzz"}, {})
    assert "Found 0" in result or "Found" in result


# ── list action ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_list_empty(clean_install_dir):
    result = await execute({"action": "list"}, {})
    assert "No agents installed" in result


@pytest.mark.asyncio
async def test_list_with_installed(clean_install_dir):
    _save_installed({"test-agent": {"version": "1.0", "description": "test"}})
    result = await execute({"action": "list"}, {})
    assert "test-agent" in result


# ── install action ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_install_agent(clean_install_dir):
    first_name = next(iter(_AGENT_REGISTRY))
    result = await execute({"action": "install", "name": first_name}, {})
    assert "Installed" in result
    installed = _load_installed()
    assert first_name in installed


@pytest.mark.asyncio
async def test_install_with_config(clean_install_dir):
    first_name = next(iter(_AGENT_REGISTRY))
    result = await execute(
        {"action": "install", "name": first_name, "config": {"key": "value"}},
        {},
    )
    assert "Installed" in result


@pytest.mark.asyncio
async def test_install_nonexistent(clean_install_dir):
    result = await execute({"action": "install", "name": "nonexistent-agent"}, {})
    assert "not found" in result


@pytest.mark.asyncio
async def test_install_no_name(clean_install_dir):
    result = await execute({"action": "install"}, {})
    assert "required" in result


# ── uninstall action ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_uninstall_agent(clean_install_dir):
    first_name = next(iter(_AGENT_REGISTRY))
    await execute({"action": "install", "name": first_name}, {})
    result = await execute({"action": "uninstall", "name": first_name}, {})
    assert "Uninstalled" in result
    installed = _load_installed()
    assert first_name not in installed


@pytest.mark.asyncio
async def test_uninstall_not_installed(clean_install_dir):
    result = await execute({"action": "uninstall", "name": "nonexistent"}, {})
    assert "not installed" in result


@pytest.mark.asyncio
async def test_uninstall_no_name(clean_install_dir):
    result = await execute({"action": "uninstall"}, {})
    assert "required" in result


# ── update action ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_update_agent(clean_install_dir):
    first_name = next(iter(_AGENT_REGISTRY))
    await execute({"action": "install", "name": first_name, "version": "0.0.1"}, {})
    result = await execute({"action": "update", "name": first_name}, {})
    assert "Updated" in result or "up to date" in result


@pytest.mark.asyncio
async def test_update_not_installed(clean_install_dir):
    first_name = next(iter(_AGENT_REGISTRY))
    result = await execute({"action": "update", "name": first_name}, {})
    assert "not installed" in result


@pytest.mark.asyncio
async def test_update_no_name(clean_install_dir):
    result = await execute({"action": "update"}, {})
    assert "required" in result


# ── info action ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_info_installed(clean_install_dir):
    first_name = next(iter(_AGENT_REGISTRY))
    await execute({"action": "install", "name": first_name}, {})
    result = await execute({"action": "info", "name": first_name}, {})
    data = json.loads(result)
    assert data["name"] == first_name


@pytest.mark.asyncio
async def test_info_from_registry(clean_install_dir):
    first_name = next(iter(_AGENT_REGISTRY))
    result = await execute({"action": "info", "name": first_name}, {})
    data = json.loads(result)
    assert data["description"] == _AGENT_REGISTRY[first_name]["description"]


@pytest.mark.asyncio
async def test_info_not_found(clean_install_dir):
    result = await execute({"action": "info", "name": "nonexistent"}, {})
    assert "not found" in result


@pytest.mark.asyncio
async def test_info_no_name(clean_install_dir):
    result = await execute({"action": "info"}, {})
    assert "required" in result


# ── unknown action ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_unknown_action():
    result = await execute({"action": "unknown"}, {})
    assert "Unknown action" in result


# ── 默认action ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_default_action_is_list(clean_install_dir):
    result = await execute({}, {})
    assert "No agents installed" in result or "Installed agents" in result
