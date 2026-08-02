"""Tests for gleanchwah.core.onboarding — First-launch wizard."""

import json
from pathlib import Path

import pytest

from gleanchwah.core.onboarding import (
    OnboardingManager,
    OnboardingStep,
)


@pytest.fixture
def tmp_data_dir(tmp_path: Path) -> Path:
    """临时数据目录（隔离 ~/.gleanchwah）。"""
    d = tmp_path / ".gleanchwah"
    d.mkdir()
    return d


@pytest.fixture
def manager(tmp_data_dir: Path) -> OnboardingManager:
    return OnboardingManager(tmp_data_dir)


# ── 状态判断 ─────────────────────────────────────────────────────────────


def test_first_launch_true_initially(manager: OnboardingManager):
    assert manager.is_first_launch() is True
    assert manager.is_completed() is False


def test_not_first_launch_after_complete(manager: OnboardingManager):
    manager.state.current_step = OnboardingStep.DONE
    manager.choose_kit("data_analyst")
    manager.complete()
    assert manager.is_completed() is True
    assert manager.is_first_launch() is False


# ── Provider 列表 ────────────────────────────────────────────────────────


def test_available_providers_includes_p0(tmp_data_dir: Path):
    mgr = OnboardingManager(tmp_data_dir)
    providers = mgr.available_providers()
    names = {p["name"] for p in providers}
    assert "deepseek" in names
    assert "glm" in names
    assert "kimi" in names
    assert "qwen" in names
    assert "grok" in names
    assert "mistral" in names
    assert "ollama" in names


def test_ollama_is_local(manager: OnboardingManager):
    providers = {p["name"]: p for p in manager.available_providers()}
    assert providers["ollama"]["local"] is True
    assert providers["deepseek"]["local"] is False


# ── Kit 列表 ─────────────────────────────────────────────────────────────


def test_available_kits_returns_list(manager: OnboardingManager):
    kits = manager.available_kits()
    assert isinstance(kits, list)
    assert len(kits) > 0


# ── 选择 provider ─────────────────────────────────────────────────────────


def test_choose_provider_unknown_raises(manager: OnboardingManager):
    with pytest.raises(ValueError, match="Unknown provider"):
        manager.choose_provider("nonexistent")


def test_choose_provider_advances_state(manager: OnboardingManager):
    status = manager.choose_provider("deepseek")
    assert manager.state.selected_provider == "deepseek"
    assert manager.state.current_step == OnboardingStep.ENTER_API_KEY
    assert status["selected_provider"] == "deepseek"


def test_choose_provider_persists_state(manager: OnboardingManager, tmp_data_dir: Path):
    manager.choose_provider("glm")
    # 重新加载管理器
    mgr2 = OnboardingManager(tmp_data_dir)
    assert mgr2.state.selected_provider == "glm"


# ── 输入 API Key ─────────────────────────────────────────────────────────


def test_enter_api_key_requires_provider(manager: OnboardingManager):
    with pytest.raises(RuntimeError, match="choose provider"):
        manager.enter_api_key("test-key")


def test_enter_api_key_writes_env_file(manager: OnboardingManager, tmp_data_dir: Path):
    manager.choose_provider("glm")
    manager.enter_api_key("test-glm-key-123")
    env_file = tmp_data_dir / ".env"
    assert env_file.exists()
    content = env_file.read_text(encoding="utf-8")
    assert "GLM_API_KEY=test-glm-key-123" in content


def test_enter_api_key_local_provider_no_key_needed(manager: OnboardingManager):
    manager.choose_provider("ollama")
    # 不需要 key
    status = manager.enter_api_key(None)
    assert status["api_key_verified"] is False
    assert status["step"] == "test_connection"


def test_enter_api_key_cloud_provider_requires_key(manager: OnboardingManager):
    manager.choose_provider("deepseek")
    with pytest.raises(ValueError, match="requires an API key"):
        manager.enter_api_key(None)


# ── 测试连接 ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_test_connection_requires_provider(manager: OnboardingManager):
    with pytest.raises(RuntimeError, match="choose provider"):
        await manager.test_connection()


@pytest.mark.asyncio
async def test_test_connection_failure_returns_error(manager: OnboardingManager, monkeypatch):
    """Mock 失败的 ModelFactory.chat。"""
    from gleanchwah.core import models

    async def fake_chat(*args, **kwargs):
        raise RuntimeError("network unreachable")

    monkeypatch.setattr(models.ModelFactory, "chat", fake_chat)
    manager.choose_provider("deepseek")
    manager.enter_api_key("fake-key")
    result = await manager.test_connection()
    assert result["success"] is False
    assert "network unreachable" in result["error"]


# ── 选择 kit ─────────────────────────────────────────────────────────────


def test_choose_kit_unknown_raises(manager: OnboardingManager):
    with pytest.raises(ValueError, match="Unknown kit"):
        manager.choose_kit("nonexistent_kit")


def test_choose_kit_advances_to_done(manager: OnboardingManager):
    kits = manager.available_kits()
    manager.choose_kit(kits[0])
    assert manager.state.current_step == OnboardingStep.DONE
    assert manager.state.selected_kit == kits[0]


# ── 完成 ─────────────────────────────────────────────────────────────────


def test_complete_requires_done_state(manager: OnboardingManager):
    with pytest.raises(RuntimeError, match="Cannot complete"):
        manager.complete()


def test_complete_writes_flag_file(manager: OnboardingManager, tmp_data_dir: Path):
    manager.choose_provider("ollama")
    manager.enter_api_key(None)
    manager.choose_kit("data_analyst")
    result = manager.complete()
    assert result["completed"] is True
    assert (tmp_data_dir / ".onboarding_completed").exists()


# ── 状态持久化 ───────────────────────────────────────────────────────────


def test_state_persisted_to_json(manager: OnboardingManager, tmp_data_dir: Path):
    manager.choose_provider("glm")
    state_file = tmp_data_dir / "onboarding_state.json"
    assert state_file.exists()
    data = json.loads(state_file.read_text(encoding="utf-8"))
    assert data["selected_provider"] == "glm"
    assert data["current_step"] == "enter_api_key"


def test_state_loads_from_existing_file(tmp_data_dir: Path):
    """预先写入状态文件，验证加载。"""
    state_file = tmp_data_dir / "onboarding_state.json"
    state_file.write_text(
        json.dumps(
            {
                "current_step": "choose_kit",
                "selected_provider": "qwen",
                "api_key_verified": True,
                "selected_kit": None,
                "history": ["choose_provider:qwen"],
            }
        ),
        encoding="utf-8",
    )
    mgr = OnboardingManager(tmp_data_dir)
    assert mgr.state.selected_provider == "qwen"
    assert mgr.state.current_step == OnboardingStep.CHOOSE_KIT


def test_get_status_returns_full_info(manager: OnboardingManager):
    status = manager.get_status()
    assert "is_first_launch" in status
    assert "is_completed" in status
    assert "step" in status
    assert "available_providers" in status
    assert "available_kits" in status
    assert isinstance(status["available_providers"], list)
    assert isinstance(status["available_kits"], list)
