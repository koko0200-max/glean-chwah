"""Onboarding v2 — 修正版（_step_status 持久化到 JSON）.

修正点（v1 → v2）：
  1. `_step_status` 持久化到 `onboarding_state.json`（v1 仅内存中，重启后丢失）
  2. 精简代码
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from gleanchwah.core.onboarding import (
    OnboardingManager,
    OnboardingState,
    OnboardingStep,
)
from gleanchwah.core.providers import get_provider

logger = logging.getLogger(__name__)


class OnboardingStepStatus(StrEnum):
    """步骤状态。"""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class StepResult:
    """单步执行结果。"""

    step: OnboardingStep
    status: OnboardingStepStatus
    message: str = ""
    data: dict[str, Any] | None = None


class OnboardingManagerV2(OnboardingManager):
    """Onboarding v2：失败恢复 + 批量导入 + 进度持久化（修正版）。"""

    def __init__(self, data_dir: Path):
        super().__init__(data_dir)
        # 修正：_step_status 持久化到 onboarding_state.json
        self._step_status: dict[OnboardingStep, OnboardingStepStatus] = self._load_step_status()
        self._last_error: str = ""

    def _load_step_status(self) -> dict[OnboardingStep, OnboardingStepStatus]:
        """从 JSON 文件加载步骤状态。"""
        if self.state_file.exists():
            try:
                data = json.loads(self.state_file.read_text(encoding="utf-8"))
                status_dict = data.get("step_status", {})
                return {
                    OnboardingStep(step): OnboardingStepStatus(status)
                    for step, status in status_dict.items()
                }
            except Exception as e:
                logger.warning("Failed to load step status: %s", e)
        return dict.fromkeys(OnboardingStep, OnboardingStepStatus.PENDING)

    def _save_state(self) -> None:
        """保存状态（修正：同时保存 step_status）。"""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        data = {
            **self.state.to_dict(),
            "step_status": {step.value: status.value for step, status in self._step_status.items()},
        }
        self.state_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ── 失败恢复 ──────────────────────────────────────────────────────────

    def _complete_step(self, step: OnboardingStep) -> None:
        self._step_status[step] = OnboardingStepStatus.COMPLETED
        self._save_state()

    def get_failed_step(self) -> OnboardingStep | None:
        """获取最后失败的步骤。"""
        for step in OnboardingStep:
            if self._step_status.get(step) == OnboardingStepStatus.FAILED:
                return step
        return None

    def rollback_to_step(self, step: OnboardingStep) -> dict[str, Any]:
        """回滚到指定步骤。"""
        order = list(OnboardingStep)
        try:
            target_idx = order.index(step)
        except ValueError:
            return {"success": False, "error": f"Unknown step: {step}"}

        for i, s in enumerate(order):
            if i >= target_idx:
                self._step_status[s] = OnboardingStepStatus.PENDING

        if target_idx == 0:
            self.state = OnboardingState()
        else:
            prev_step = order[target_idx - 1]
            self.state.current_step = prev_step
            if prev_step == OnboardingStep.CHOOSE_PROVIDER:
                self.state.selected_provider = None
                self.state.api_key_verified = False
                self.state.selected_kit = None

        self._save_state()
        return {"success": True, "rolled_back_to": step.value}

    def retry_failed_step(self) -> dict[str, Any]:
        """重试最后失败的步骤。"""
        failed = self.get_failed_step()
        if failed is None:
            return {"success": False, "error": "No failed step to retry"}
        return {"retry_step": failed.value, "message": f"Retry from step: {failed.value}"}

    # ── 批量配置导入 ──────────────────────────────────────────────────────

    def import_config(
        self,
        config: dict[str, Any],
        dry_run: bool = False,
    ) -> StepResult:
        """批量导入配置。"""
        provider = config.get("provider")
        if not provider:
            return StepResult(
                step=OnboardingStep.CHOOSE_PROVIDER,
                status=OnboardingStepStatus.FAILED,
                message="Missing 'provider' in config",
            )
        try:
            spec = get_provider(provider)
        except KeyError:
            return StepResult(
                step=OnboardingStep.CHOOSE_PROVIDER,
                status=OnboardingStepStatus.FAILED,
                message=f"Unknown provider: {provider}",
            )

        api_key = config.get("api_key")
        if spec.requires_api_key and not api_key:
            return StepResult(
                step=OnboardingStep.ENTER_API_KEY,
                status=OnboardingStepStatus.FAILED,
                message=f"{provider} requires API key",
            )

        kit = config.get("kit")
        if kit and kit not in self.available_kits():
            return StepResult(
                step=OnboardingStep.CHOOSE_KIT,
                status=OnboardingStepStatus.FAILED,
                message=f"Unknown kit: {kit}. Available: {self.available_kits()}",
            )

        if dry_run:
            return StepResult(
                step=OnboardingStep.DONE,
                status=OnboardingStepStatus.COMPLETED,
                message="Config validation passed (dry-run)",
                data={"provider": provider, "kit": kit},
            )

        try:
            self.choose_provider(provider)
            self.enter_api_key(api_key or None)
            if kit:
                self.choose_kit(kit)
            self.complete()
            return StepResult(
                step=OnboardingStep.DONE,
                status=OnboardingStepStatus.COMPLETED,
                message="Config imported successfully",
                data={"provider": provider, "kit": kit},
            )
        except Exception as e:
            self._last_error = str(e)
            self._step_status[self.state.current_step] = OnboardingStepStatus.FAILED
            return StepResult(
                step=self.state.current_step,
                status=OnboardingStepStatus.FAILED,
                message=str(e),
            )

    def import_from_file(self, file_path: Path) -> StepResult:
        """从 JSON/YAML 文件导入配置。"""
        if not file_path.exists():
            return StepResult(
                step=OnboardingStep.WELCOME,
                status=OnboardingStepStatus.FAILED,
                message=f"File not found: {file_path}",
            )

        try:
            content = file_path.read_text(encoding="utf-8")
            if file_path.suffix in (".yaml", ".yml"):
                import yaml

                config = yaml.safe_load(content)
            else:
                config = json.loads(content)
            return self.import_config(config)
        except Exception as e:
            return StepResult(
                step=OnboardingStep.WELCOME,
                status=OnboardingStepStatus.FAILED,
                message=f"Failed to parse config file: {e}",
            )

    # ── 进度持久化增强 ──────────────────────────────────────────────────────

    def get_progress_percentage(self) -> float:
        """获取完成百分比（0-100）。"""
        total = len(OnboardingStep)
        completed = sum(
            1 for s in self._step_status.values() if s == OnboardingStepStatus.COMPLETED
        )
        return (completed / total) * 100

    def get_step_details(self) -> list[dict[str, Any]]:
        """获取每一步的详细状态。"""
        order = list(OnboardingStep)
        current_idx = (
            order.index(self.state.current_step) if self.state.current_step in order else 0
        )
        return [
            {
                "step": step.value,
                "status": self._step_status.get(step, OnboardingStepStatus.PENDING).value,
                "is_current": i == current_idx,
            }
            for i, step in enumerate(order)
        ]

    # ── 验证增强 ──────────────────────────────────────────────────────────

    def validate_provider(self, provider_name: str) -> StepResult:
        """验证 provider 是否可用。"""
        try:
            spec = get_provider(provider_name)
            return StepResult(
                step=OnboardingStep.CHOOSE_PROVIDER,
                status=OnboardingStepStatus.COMPLETED,
                message=f"Provider '{provider_name}' is valid",
                data={"spec": {"name": spec.name, "base_url": spec.base_url}},
            )
        except KeyError as e:
            return StepResult(
                step=OnboardingStep.CHOOSE_PROVIDER,
                status=OnboardingStepStatus.FAILED,
                message=str(e),
            )

    def validate_api_key_format(self, provider_name: str, api_key: str) -> StepResult:
        """验证 API key 格式。"""
        if not api_key:
            return StepResult(
                step=OnboardingStep.ENTER_API_KEY,
                status=OnboardingStepStatus.FAILED,
                message="API key is empty",
            )
        if len(api_key) < 10:
            return StepResult(
                step=OnboardingStep.ENTER_API_KEY,
                status=OnboardingStepStatus.FAILED,
                message="API key too short (min 10 chars)",
            )
        return StepResult(
            step=OnboardingStep.ENTER_API_KEY,
            status=OnboardingStepStatus.COMPLETED,
            message="API key format valid",
        )

    # ── 状态导出 ──────────────────────────────────────────────────────────

    def export_config(self) -> dict[str, Any]:
        """导出当前配置。"""
        return {
            "provider": self.state.selected_provider,
            "kit": self.state.selected_kit,
            "api_key_verified": self.state.api_key_verified,
            "current_step": self.state.current_step.value,
            "history": self.state.history,
            "step_status": {step.value: status.value for step, status in self._step_status.items()},
        }
