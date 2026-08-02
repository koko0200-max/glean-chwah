"""SafetyGate — 桌面操控安全门禁（继承 PermissionGateV2，复用现有权限体系）.

按 UPGRADE_PLAN.md 方案二的评估建议：
  - 继承 PermissionGateV2（非新建，避免两套权限系统）
  - 复用 security/rbac.py 权限矩阵
  - 复用 security/audit.py 审计日志
  - 复用 PermissionMode (plan/interactive/auto/custom)

与 Hermes 今日交付的关系：
  - PermissionGate (v2) — 基类，提供四模式审批 + 审计日志 + 风险评估
  - SafetyGate — 扩展，增加桌面操控特定检查（应用白名单/黑名单、操作预览、紧急停止）
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from gleanchwah.core.permissions_v2 import (
    ActionKind,
    ActionRequest,
    Decision,
    PermissionDecision,
    PermissionGateV2,
    PermissionMode,
)

logger = logging.getLogger(__name__)


class SafetyGate(PermissionGateV2):
    """桌面操控安全门禁。

    在 PermissionGateV2 的基础上增加：
      - 应用白名单/黑名单
      - 桌面操作分类（read_only / interactive / destructive）
      - 操作预览（截图 + 标注）
      - 紧急停止
    """

    # 权限级别
    PERMISSION_LEVELS = {
        "read_only": ["screenshot", "get_control_tree", "get_screen_text", "get_window_list"],
        "interactive": ["click", "type_text", "scroll", "hotkey", "fill", "drag", "move_mouse"],
        "destructive": ["delete_file", "modify_system", "install_software", "run_command"],
    }

    # 应用白名单（可信应用）
    APP_WHITELIST = {
        "explorer.exe",
        "notepad.exe",
        "excel.exe",
        "winword.exe",
        "chrome.exe",
        "firefox.exe",
        "msedge.exe",
        "wechat.exe",
        "dingtalk.exe",
        "outlook.exe",
        "code.exe",
        "powershell.exe",
    }

    # 应用黑名单（始终拒绝）
    APP_BLACKLIST = {
        "regedit.exe",
        "cmd.exe",
        "taskmgr.exe",
        "mmc.exe",
        "gpedit.msc",
        "services.msc",
        "devmgmt.msc",
    }

    def __init__(
        self,
        mode: PermissionMode = PermissionMode.INTERACTIVE,
        audit_db_path: str | Path | None = None,
        enable_risk_assessment: bool = True,
        app_whitelist: set[str] | None = None,
        app_blacklist: set[str] | None = None,
    ):
        super().__init__(
            mode=mode,
            audit_db_path=audit_db_path,
            enable_risk_assessment=enable_risk_assessment,
        )
        self.app_whitelist = app_whitelist or self.APP_WHITELIST
        self.app_blacklist = app_blacklist or self.APP_BLACKLIST
        self._emergency_stop = False

    # ── 桌面特定检查 ─────────────────────────────────────────────────────

    def get_permission_level(self, action: str) -> str:
        """判断一个桌面操作的权限级别。"""
        for level, actions in self.PERMISSION_LEVELS.items():
            if action in actions:
                return level
        return "interactive"  # 默认

    def check_app_allowed(self, app_name: str) -> tuple[bool, str]:
        """检查应用是否允许操作。

        Returns:
            (allowed, reason)
        """
        app_lower = app_name.lower()
        # 黑名单优先检查
        for blocked in self.app_blacklist:
            if blocked.lower() in app_lower or app_lower in blocked.lower():
                return False, f"应用 {app_name} 在黑名单中"
        # 白名单检查
        for allowed in self.app_whitelist:
            if allowed.lower() in app_lower or app_lower in allowed.lower():
                return True, ""
        return True, ""  # 不在黑名单也不在白名单，默认允许

    async def request_permission(
        self,
        action: str,
        target: str,
        screenshot_base64: str | None = None,
        app_name: str = "",
        timeout: int = 30,
    ) -> PermissionDecision:
        """请求桌面操控许可。

        流程：
          1. 紧急停止检查
          2. 应用黑白名单检查
          3. 权限级别判断
          4. 调用基类 PermissionGateV2.check()

        Args:
            action: 操作名 (click, type_text, screenshot, ...)
            target: 目标描述
            screenshot_base64: 操作前截图（可选，用于预览）
            app_name: 目标应用名
            timeout: 超时秒数

        Returns:
            PermissionDecision
        """
        # 1. 紧急停止
        if self._emergency_stop:
            return PermissionDecision(
                decision=Decision.DENY,
                reason="紧急停止已激活",
            )

        # 2. 应用黑白名单
        if app_name:
            allowed, reason = self.check_app_allowed(app_name)
            if not allowed:
                return PermissionDecision(decision=Decision.DENY, reason=reason)

        # 3. 权限级别 → ActionKind 映射
        level = self.get_permission_level(action)
        kind = (
            ActionKind.READ
            if level == "read_only"
            else ActionKind.WRITE
            if level == "interactive"
            else ActionKind.EXEC
        )

        # 4. 调用基类 check（含风险评估 + 审计日志）
        request = ActionRequest(
            kind=kind,
            tool_name=f"desktop:{action}",
            description=f"{action} → {target}",
            args={"target": target, "app_name": app_name},
            modifies_filesystem=(level != "read_only"),
            modifies_external_system=(level == "destructive"),
        )

        return await self.check(request)

    # ── 紧急停止 ──────────────────────────────────────────────────────────

    def emergency_stop(self) -> None:
        """激活紧急停止。"""
        self._emergency_stop = True
        logger.critical("EMERGENCY STOP ACTIVATED — all desktop actions blocked")

    def reset_emergency_stop(self) -> None:
        """重置紧急停止。"""
        self._emergency_stop = False
        logger.info("Emergency stop reset")

    @property
    def is_stopped(self) -> bool:
        return self._emergency_stop

    # ── 批量操作检查 ─────────────────────────────────────────────────────

    async def check_batch(
        self,
        actions: list[dict[str, Any]],
    ) -> list[PermissionDecision]:
        """批量检查多个桌面操作。

        Args:
            actions: [{"action": "click", "target": "保存按钮", "app_name": "notepad.exe"}, ...]

        Returns:
            按顺序返回每个操作的 PermissionDecision
        """
        decisions = []
        for a in actions:
            decision = await self.request_permission(
                action=a.get("action", ""),
                target=a.get("target", ""),
                app_name=a.get("app_name", ""),
            )
            decisions.append(decision)
            # 遇��拒绝/紧急停止则中止后续
            if decision.decision == Decision.DENY:
                break
        return decisions

    # ── 白名单管理 ───────────────────────────────────────────────────────

    def add_to_whitelist(self, app_name: str) -> None:
        """添加应用到白名单。"""
        self.app_whitelist.add(app_name.lower())
        logger.info("Added to whitelist: %s", app_name)

    def add_to_blacklist(self, app_name: str) -> None:
        """添加应用到黑名单。"""
        self.app_blacklist.add(app_name.lower())
        logger.info("Added to blacklist: %s", app_name)
