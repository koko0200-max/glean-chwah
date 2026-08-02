"""Onboarding — 首次启动引导流程.

新用户体验路径：

    ┌─ 首次启动（~/.gleanchwah/onboarding_completed 不存在） ─┐
    │                                                          │
    │  1. 欢迎页面                                              │
    │  2. 选择主模型 Provider（deepseek/openai/ollama/glm/...）  │
    │  3. 输入 API Key（CLI / Web 表单 / .env 文件）              │
    │  4. 测试连接（ping 一个简单的 chat）                       │
    │  5. 选择默认 Expert Kit（developer/data_analyst/pm/...）   │
    │  6. 完成 → 写入 ~/.gleanchwah/onboarding_completed         │
    │                                                          │
    └──────────────────────────────────────────────────────────┘

支持两种入口：
  - CLI: `gleanchwah onboard`
  - Web API: POST /api/onboarding/{step}
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from gleanchwah.core.providers import DEFAULT_PROVIDERS, get_provider, list_providers

logger = logging.getLogger(__name__)

ONBOARDING_FLAG = ".onboarding_completed"


class OnboardingStep(StrEnum):
    WELCOME = "welcome"
    CHOOSE_PROVIDER = "choose_provider"
    ENTER_API_KEY = "enter_api_key"
    TEST_CONNECTION = "test_connection"
    CHOOSE_KIT = "choose_kit"
    DONE = "done"


@dataclass
class OnboardingState:
    """持久化的 onboarding 状态（写到 ~/.gleanchwah/onboarding_state.json）。"""

    current_step: OnboardingStep = OnboardingStep.WELCOME
    selected_provider: str | None = None
    api_key_verified: bool = False
    selected_kit: str | None = None
    history: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["current_step"] = self.current_step.value
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OnboardingState:
        return cls(
            current_step=OnboardingStep(data.get("current_step", "welcome")),
            selected_provider=data.get("selected_provider"),
            api_key_verified=data.get("api_key_verified", False),
            selected_kit=data.get("selected_kit"),
            history=data.get("history", []),
        )


class OnboardingManager:
    """首次启动引导管理器。"""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.flag_file = self.data_dir / ONBOARDING_FLAG
        self.state_file = self.data_dir / "onboarding_state.json"
        self.state = self._load_state()

    # ── 状态判断 ──────────────────────────────────────────────────────────

    def is_completed(self) -> bool:
        """检查 onboarding 是否已完成。"""
        return self.flag_file.exists()

    def is_first_launch(self) -> bool:
        """是否首次启动（未完成 onboarding）。"""
        return not self.is_completed()

    def _load_state(self) -> OnboardingState:
        if self.state_file.exists():
            try:
                return OnboardingState.from_dict(
                    json.loads(self.state_file.read_text(encoding="utf-8"))
                )
            except Exception as e:
                logger.warning("Failed to load onboarding state: %s", e)
        return OnboardingState()

    def _save_state(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(
            json.dumps(self.state.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ── 引导步骤执行 ──────────────────────────────────────────────────────

    def available_providers(self) -> list[dict[str, Any]]:
        """列出所有可用 provider（按名称、是否需要 key、推荐度）。"""
        result = []
        for name in list_providers():
            spec = get_provider(name)
            result.append(
                {
                    "name": name,
                    "display_name": name.upper()
                    if name == "ollama" or name == "local"
                    else name.title(),
                    "default_model": spec.default_chat_model,
                    "requires_api_key": spec.requires_api_key,
                    "doc_url": spec.doc_url,
                    "local": not spec.requires_api_key,
                }
            )
        return result

    def available_kits(self) -> list[str]:
        """列出可用的 Expert Kit 名称。"""
        kits_dir = Path(__file__).resolve().parent.parent.parent / "skills" / "kits"
        if not kits_dir.is_dir():
            return ["developer", "data_analyst", "pm", "ops"]
        return sorted(p.stem for p in kits_dir.glob("*.json"))

    def choose_provider(self, provider_name: str) -> dict[str, Any]:
        """Step 2: 选择主模型 provider。"""
        if provider_name not in DEFAULT_PROVIDERS:
            raise ValueError(f"Unknown provider: {provider_name!r}. Available: {list_providers()}")
        self.state.selected_provider = provider_name
        self.state.current_step = OnboardingStep.ENTER_API_KEY
        self.state.history.append(f"choose_provider:{provider_name}")
        self._save_state()
        return self._current_status()

    def enter_api_key(self, api_key: str | None = None) -> dict[str, Any]:
        """Step 3: 输入 API Key（写入 .env 或环境变量）。"""
        if not self.state.selected_provider:
            raise RuntimeError("Must choose provider first")
        spec = get_provider(self.state.selected_provider)
        if spec.requires_api_key and not api_key:
            raise ValueError(f"{self.state.selected_provider} requires an API key")
        # 写入到 ~/.gleanchwah/.env
        env_file = self.data_dir / ".env"
        env_file.parent.mkdir(parents=True, exist_ok=True)
        key_name = f"{self.state.selected_provider.upper()}_API_KEY"
        existing = env_file.read_text(encoding="utf-8") if env_file.exists() else ""
        new_line = f"{key_name}={api_key or ''}\n"
        # 简单替换（重复 key 只保留最新）
        lines = [line for line in existing.splitlines() if not line.startswith(f"{key_name}=")]
        lines.append(new_line.rstrip())
        env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.environ[key_name] = api_key or ""
        self.state.current_step = OnboardingStep.TEST_CONNECTION
        self.state.history.append(f"enter_api_key:{key_name}=***")
        self._save_state()
        return self._current_status()

    async def test_connection(self) -> dict[str, Any]:
        """Step 4: 测试连接（异步调用 model_factory.chat）。"""
        from gleanchwah.core.models import ModelFactory  # lazy import

        if not self.state.selected_provider:
            raise RuntimeError("Must choose provider first")
        provider = self.state.selected_provider
        spec = get_provider(provider)
        factory = ModelFactory(
            api_keys={provider: os.environ.get(f"{provider.upper()}_API_KEY", "")},
        )
        try:
            reply = await factory.chat(
                provider=provider,
                model=spec.default_chat_model,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=20,
            )
            self.state.api_key_verified = bool(reply)
            self.state.current_step = OnboardingStep.CHOOSE_KIT
            self.state.history.append("test_connection:OK")
            self._save_state()
            return {"success": True, "reply_preview": reply[:80]}
        except Exception as e:
            self.state.history.append(f"test_connection:FAIL:{e}")
            self._save_state()
            return {"success": False, "error": str(e)}

    def choose_kit(self, kit_name: str) -> dict[str, Any]:
        """Step 5: 选择默认 Expert Kit。"""
        available = self.available_kits()
        if kit_name not in available:
            raise ValueError(f"Unknown kit: {kit_name!r}. Available: {available}")
        self.state.selected_kit = kit_name
        self.state.current_step = OnboardingStep.DONE
        self.state.history.append(f"choose_kit:{kit_name}")
        self._save_state()
        return self._current_status()

    def complete(self) -> dict[str, Any]:
        """Step 6: 完成 onboarding。"""
        if self.state.current_step != OnboardingStep.DONE:
            raise RuntimeError(f"Cannot complete: current step is {self.state.current_step.value}")
        self.flag_file.touch()
        self.state.history.append("complete")
        self._save_state()
        logger.info(
            "Onboarding completed: provider=%s kit=%s",
            self.state.selected_provider,
            self.state.selected_kit,
        )
        return {
            "completed": True,
            "provider": self.state.selected_provider,
            "kit": self.state.selected_kit,
        }

    # ── 状态查询 ──────────────────────────────────────────────────────────

    def _current_status(self) -> dict[str, Any]:
        return {
            "step": self.state.current_step.value,
            "selected_provider": self.state.selected_provider,
            "api_key_verified": self.state.api_key_verified,
            "selected_kit": self.state.selected_kit,
            "next_steps": self._next_steps(),
        }

    def _next_steps(self) -> list[str]:
        order = [
            OnboardingStep.WELCOME,
            OnboardingStep.CHOOSE_PROVIDER,
            OnboardingStep.ENTER_API_KEY,
            OnboardingStep.TEST_CONNECTION,
            OnboardingStep.CHOOSE_KIT,
            OnboardingStep.DONE,
        ]
        try:
            idx = order.index(self.state.current_step)
            return [s.value for s in order[idx:]]
        except ValueError:
            return []

    def get_status(self) -> dict[str, Any]:
        """获取当前 onboarding 完整状态（用于 Web API）。"""
        return {
            "is_first_launch": self.is_first_launch(),
            "is_completed": self.is_completed(),
            **self._current_status(),
            "available_providers": self.available_providers(),
            "available_kits": self.available_kits(),
        }


# ── CLI 入口 ──────────────────────────────────────────────────────────────


def run_cli_onboarding() -> None:
    """CLI 入口：交互式 onboarding。"""
    from pathlib import Path

    data_dir = Path.home() / ".gleanchwah"
    manager = OnboardingManager(data_dir)

    if manager.is_completed():
        logger.info("[OK] Onboarding already completed.")
        logger.info(f"     Provider: {manager.state.selected_provider}")
        logger.info(f"     Kit: {manager.state.selected_kit}")
        return

    logger.info("=" * 60)
    logger.info("  Welcome to GleanChwah - AI Agent Framework")
    logger.info("=" * 60)

    provider_name = _cli_choose_provider(manager)
    if provider_name is None:
        return
    _cli_enter_api_key(manager, provider_name)
    if not _cli_test_connection(manager):
        return
    kit_name = _cli_choose_kit(manager)
    if kit_name is None:
        return
    manager.choose_kit(kit_name)
    result = manager.complete()
    logger.info("\n[OK] Onboarding complete!")
    logger.info(f"     Provider: {result['provider']}")
    logger.info(f"     Kit: {result['kit']}")
    logger.info("\nRun `gleanchwah run` to start.")


def _cli_choose_provider(manager: OnboardingManager) -> str | None:
    logger.info("\nAvailable providers:")
    providers = manager.available_providers()
    for i, p in enumerate(providers, 1):
        local_tag = " (local)" if p["local"] else ""
        logger.info(f"  {i}. {p['name']}{local_tag} - default: {p['default_model']}")
    while True:
        try:
            choice = input(f"\nChoose provider [1-{len(providers)}]: ").strip()
            idx = int(choice) - 1
            if 0 <= idx < len(providers):
                provider_name = providers[idx]["name"]
                break
            logger.info("Invalid choice.")
        except (ValueError, KeyboardInterrupt):
            logger.info("\nAborted.")
            return None
    status = manager.choose_provider(provider_name)
    logger.info(f"\n[OK] Selected: {status['selected_provider']}")
    return provider_name


def _cli_enter_api_key(manager: OnboardingManager, provider_name: str) -> None:
    spec = get_provider(provider_name)
    if spec.requires_api_key:
        api_key = input(f"Enter {provider_name.upper()}_API_KEY (or paste): ").strip()
        if not api_key:
            logger.warning("[WARN] No API key entered. You can set it later via .env file.")
        manager.enter_api_key(api_key or None)
    else:
        manager.enter_api_key(None)
        logger.info(f"[OK] {provider_name} does not require API key (local model)")


def _cli_test_connection(manager: OnboardingManager) -> bool:
    logger.info("\nTesting connection...")
    import asyncio

    result = asyncio.run(manager.test_connection())
    if result["success"]:
        logger.info(f"[OK] Connection verified: {result.get('reply_preview', '')}")
        return True
    logger.error(f"[FAIL] Connection failed: {result.get('error')}")
    retry = input("Continue anyway? (y/N): ").strip().lower()
    if retry != "y":
        logger.info("Aborted.")
        return False
    return True


def _cli_choose_kit(manager: OnboardingManager) -> str | None:
    kits = manager.available_kits()
    logger.info("\nAvailable Expert Kits:")
    for i, kit in enumerate(kits, 1):
        logger.info(f"  {i}. {kit}")
    while True:
        try:
            choice = input(f"\nChoose kit [1-{len(kits)}] (default=data_analyst): ").strip()
            if not choice:
                kit_name = "data_analyst"
                break
            idx = int(choice) - 1
            if 0 <= idx < len(kits):
                kit_name = kits[idx]
                break
            logger.info("Invalid choice.")
        except (ValueError, KeyboardInterrupt):
            logger.info("\nAborted.")
            return None
    return kit_name
