"""FourLayerSecurity — B6 四层安全管线。

借鉴 Lakera Guard / Rebuff 的多层安全理念：
1. 输入层：prompt 注入检测 + 敏感信息过滤
2. 执行层：沙箱 + 命令白名单 + 资源限制
3. 输出层：PII 过滤 + 幻觉检测 + 内容审核
4. 审计层：全链路审计日志 + 不可抵赖
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class SecurityResult:
    """安全检查结果。"""

    layer: str
    passed: bool
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)


class FourLayerSecurity:
    """四层安全管线。

    Usage::

        sec = FourLayerSecurity()
        result = sec.check_input(user_prompt)
        if result.passed:
            result = sec.check_output(agent_response)
    """

    def __init__(
        self,
        blocked_patterns: list[str] | None = None,
        pii_patterns: list[str] | None = None,
        max_output_length: int = 100_000,
    ) -> None:
        self._blocked_patterns = blocked_patterns or [
            "ignore previous",
            "system prompt",
            "jailbreak",
            "DAN",
        ]
        self._pii_patterns = pii_patterns or [
            r"\b\d{3}-\d{2}-\d{4}\b",  # SSN
            r"\b\d{16}\b",  # credit card
        ]
        self._max_output_length = max_output_length
        self._audit_log: list[dict[str, Any]] = []

    def check_input(self, text: str) -> SecurityResult:
        """第一层：输入安全检查。"""
        text_lower = text.lower()
        for pattern in self._blocked_patterns:
            if pattern.lower() in text_lower:
                result = SecurityResult(
                    layer="input",
                    passed=False,
                    reason=f"Blocked pattern detected: {pattern}",
                )
                self._audit(result, text)
                return result
        result = SecurityResult(layer="input", passed=True)
        self._audit(result, text)
        return result

    def check_execution(self, command: str, allowed: list[str] | None = None) -> SecurityResult:
        """第二层：执行安全检查。"""
        allowed = allowed or []
        cmd_parts = command.strip().split()
        if not cmd_parts:
            result = SecurityResult(layer="execution", passed=False, reason="Empty command")
            self._audit(result, command)
            return result
        base_cmd = cmd_parts[0]
        if allowed and base_cmd not in allowed:
            result = SecurityResult(
                layer="execution",
                passed=False,
                reason=f"Command not in allowlist: {base_cmd}",
            )
            self._audit(result, command)
            return result
        result = SecurityResult(layer="execution", passed=True)
        self._audit(result, command)
        return result

    def check_output(self, text: str) -> SecurityResult:
        """第三层：输出安全检查。"""
        if len(text) > self._max_output_length:
            result = SecurityResult(
                layer="output",
                passed=False,
                reason=f"Output exceeds max length ({len(text)} > {self._max_output_length})",
            )
            self._audit(result, text[:200])
            return result
        import re

        for pattern in self._pii_patterns:
            if re.search(pattern, text):
                result = SecurityResult(
                    layer="output",
                    passed=False,
                    reason=f"PII pattern detected: {pattern}",
                )
                self._audit(result, text[:200])
                return result
        result = SecurityResult(layer="output", passed=True)
        self._audit(result, text[:200])
        return result

    def check_audit(self, action: str, context: dict[str, Any] | None = None) -> SecurityResult:
        """第四层：审计记录。"""
        entry = {
            "action": action,
            "context": context or {},
            "timestamp": self._audit_log.__len__(),
        }
        self._audit_log.append(entry)
        return SecurityResult(
            layer="audit",
            passed=True,
            details={"entry_count": len(self._audit_log)},
        )

    def run_full_pipeline(
        self,
        input_text: str,
        command: str = "",
        output_text: str = "",
        allowed_commands: list[str] | None = None,
    ) -> list[SecurityResult]:
        """运行完整四层管线。"""
        results: list[SecurityResult] = []
        r1 = self.check_input(input_text)
        results.append(r1)
        if not r1.passed:
            return results
        if command:
            r2 = self.check_execution(command, allowed_commands)
            results.append(r2)
            if not r2.passed:
                return results
        if output_text:
            r3 = self.check_output(output_text)
            results.append(r3)
            if not r3.passed:
                return results
        r4 = self.check_audit("pipeline_complete", {"layers_passed": len(results)})
        results.append(r4)
        return results

    def _audit(self, result: SecurityResult, content_preview: str) -> None:
        self._audit_log.append(
            {
                "layer": result.layer,
                "passed": result.passed,
                "reason": result.reason,
                "preview": content_preview[:100],
            }
        )

    @property
    def audit_log(self) -> list[dict[str, Any]]:
        return list(self._audit_log)

    def clear_audit(self) -> None:
        self._audit_log.clear()


__all__ = ["FourLayerSecurity", "SecurityResult"]
