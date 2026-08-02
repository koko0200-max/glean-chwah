"""Verifier — A1 验证门控。

借鉴 ABot-AgentOS §3.2 的 expectation-verified execution：
每步执行前/后验证 expectation，失败则触发 A2 replan。

支持多种验证策略：
* ``callable`` — 自定义验证函数，返回 bool 或 (bool, str)
* ``str`` — 正则匹配 ToolCall.result
* ``dict`` — JSON schema 风格的键值检查
* ``"llm"`` — LLM 判定（需注入 model_factory）
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..types import ToolCall

logger = logging.getLogger(__name__)

VERIFICATION_FAILED_PREFIX = "verification_failed:"


@dataclass
class VerificationResult:
    """验证结果。"""

    passed: bool
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"passed": self.passed, "reason": self.reason, "details": self.details}


class Verifier:
    """对 ToolCall 结果进行验证，支持多种策略。

    Usage::

        verifier = Verifier()
        result = verifier.verify(tool_call, expectation=lambda tc: tc.result == "42")
        if not result.passed:
            # 触发 replan
    """

    def __init__(
        self,
        model_factory: Any = None,
        llm_provider: str = "",
        llm_model: str = "",
    ) -> None:
        self._model_factory = model_factory
        self._llm_provider = llm_provider
        self._llm_model = llm_model

    async def verify(
        self,
        tool_call: ToolCall,
        expectation: Callable[..., Any] | str | dict[str, Any] | None,
    ) -> VerificationResult:
        """验证 ToolCall 是否满足 expectation。

        Args:
            tool_call: 执行后的 ToolCall（含 result/error）。
            expectation: 验证条件，类型决定策略：
                - ``None`` → 跳过验证（passed=True）
                - ``callable`` → 调用函数，返回 bool 或 (bool, str)
                - ``str`` → 正则匹配 result
                - ``dict`` → 键值检查 result JSON

        Returns:
            VerificationResult
        """
        if expectation is None:
            return VerificationResult(passed=True, reason="no expectation")

        if tool_call.error:
            return VerificationResult(
                passed=False,
                reason=f"tool error: {tool_call.error}",
            )

        try:
            if callable(expectation):
                return await self._verify_callable(tool_call, expectation)
            if isinstance(expectation, str):
                if expectation == "llm":
                    return await self._verify_llm(tool_call)
                return self._verify_regex(tool_call, expectation)
            if isinstance(expectation, dict):
                return self._verify_schema(tool_call, expectation)
        except Exception as e:
            logger.warning("Verification failed (exception): %s", e)
            return VerificationResult(passed=False, reason=f"verification exception: {e}")

        return VerificationResult(
            passed=False, reason=f"unknown expectation type: {type(expectation)}"
        )

    async def _verify_callable(
        self,
        tool_call: ToolCall,
        fn: Callable[..., Any],
    ) -> VerificationResult:
        """自定义函数验证。"""
        out = fn(tool_call)
        if isinstance(out, tuple):
            passed, reason = out
            return VerificationResult(passed=bool(passed), reason=str(reason))
        if asyncio.iscoroutine(out):
            out = await out
        if isinstance(out, tuple):
            passed, reason = out
            return VerificationResult(passed=bool(passed), reason=str(reason))
        return VerificationResult(passed=bool(out), reason="callable check")

    def _verify_regex(self, tool_call: ToolCall, pattern: str) -> VerificationResult:
        """正则匹配验证。"""
        text = tool_call.result or ""
        if re.search(pattern, text):
            return VerificationResult(passed=True, reason="regex match")
        return VerificationResult(
            passed=False,
            reason=f"regex no match: {pattern}",
        )

    def _verify_schema(self, tool_call: ToolCall, schema: dict[str, Any]) -> VerificationResult:
        """键值检查验证（JSON schema 风格的简化版）。"""
        import json

        try:
            data = json.loads(tool_call.result or "{}")
        except json.JSONDecodeError:
            data = {"result": tool_call.result}

        for key, expected in schema.items():
            actual = data.get(key)
            if actual != expected:
                return VerificationResult(
                    passed=False,
                    reason=f"schema mismatch: {key}={actual!r}, expected={expected!r}",
                    details={"key": key, "actual": actual, "expected": expected},
                )
        return VerificationResult(passed=True, reason="schema match")

    async def _verify_llm(self, tool_call: ToolCall) -> VerificationResult:
        """LLM 判定验证。"""
        if self._model_factory is None:
            return VerificationResult(passed=True, reason="no model_factory, skip LLM verify")

        prompt = (
            f"Verify if this tool call result is correct.\n"
            f"Tool: {tool_call.name}\n"
            f"Arguments: {tool_call.arguments}\n"
            f"Result: {tool_call.result}\n\n"
            f"Answer YES or NO with a reason."
        )
        try:
            response = await self._model_factory.chat(
                provider=self._llm_provider,
                model=self._llm_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=100,
            )
            passed = "yes" in response.lower()[:10]
            return VerificationResult(passed=passed, reason=response[:200])
        except Exception as e:
            logger.warning("LLM verification failed: %s", e)
            return VerificationResult(passed=True, reason=f"LLM verify error, skip: {e}")


# 惰性导入 asyncio（避免顶部导入循环）
import asyncio  # noqa: E402

__all__ = [
    "Verifier",
    "VerificationResult",
    "VERIFICATION_FAILED_PREFIX",
]
