"""Tests for A1 Verifier (验证门控)."""

from __future__ import annotations

import asyncio

import pytest

from gleanchwah.core.verifier import VerificationResult, Verifier
from gleanchwah.types import ToolCall


@pytest.fixture
def verifier():
    return Verifier()


@pytest.fixture
def ok_tool_call():
    return ToolCall(id="1", name="calc", arguments={"expr": "2+2"}, result="4")


@pytest.fixture
def err_tool_call():
    return ToolCall(id="2", name="calc", arguments={"expr": "1/0"}, error="division by zero")


class TestVerifier:
    """Verifier unit tests."""

    def test_no_expectation_passes(self, verifier, ok_tool_call):
        result = asyncio.run(verifier.verify(ok_tool_call, None))
        assert result.passed is True
        assert "no expectation" in result.reason

    def test_error_tool_fails(self, verifier, err_tool_call):
        result = asyncio.run(verifier.verify(err_tool_call, lambda tc: True))
        assert result.passed is False
        assert "tool error" in result.reason

    def test_callable_pass(self, verifier, ok_tool_call):
        result = asyncio.run(verifier.verify(ok_tool_call, lambda tc: tc.result == "4"))
        assert result.passed is True

    def test_callable_fail(self, verifier, ok_tool_call):
        result = asyncio.run(verifier.verify(ok_tool_call, lambda tc: tc.result == "5"))
        assert result.passed is False

    def test_callable_tuple_return(self, verifier, ok_tool_call):
        def check(tc):
            return (tc.result == "4", "result matches")

        result = asyncio.run(verifier.verify(ok_tool_call, check))
        assert result.passed is True
        assert "result matches" in result.reason

    def test_regex_pass(self, verifier, ok_tool_call):
        result = asyncio.run(verifier.verify(ok_tool_call, r"\d+"))
        assert result.passed is True

    def test_regex_fail(self, verifier, ok_tool_call):
        result = asyncio.run(verifier.verify(ok_tool_call, r"[a-z]+"))
        assert result.passed is False

    def test_schema_pass(self, verifier):
        import json

        tc = ToolCall(
            id="3", name="search", arguments={}, result=json.dumps({"count": 5, "status": "ok"})
        )
        result = asyncio.run(verifier.verify(tc, {"count": 5}))
        assert result.passed is True

    def test_schema_fail(self, verifier):
        import json

        tc = ToolCall(id="4", name="search", arguments={}, result=json.dumps({"count": 3}))
        result = asyncio.run(verifier.verify(tc, {"count": 5}))
        assert result.passed is False
        assert "schema mismatch" in result.reason

    def test_unknown_expectation_type(self, verifier, ok_tool_call):
        result = asyncio.run(verifier.verify(ok_tool_call, 12345))
        assert result.passed is False

    def test_callable_exception_handled(self, verifier, ok_tool_call):
        def bad_check(tc):
            raise ValueError("bad")

        result = asyncio.run(verifier.verify(ok_tool_call, bad_check))
        assert result.passed is False
        assert "verification exception" in result.reason

    def test_verification_result_to_dict(self):
        vr = VerificationResult(passed=True, reason="ok", details={"a": 1})
        d = vr.to_dict()
        assert d == {"passed": True, "reason": "ok", "details": {"a": 1}}

    def test_llm_verify_no_model_factory(self, ok_tool_call):
        v = Verifier()
        result = asyncio.run(v.verify(ok_tool_call, "llm"))
        assert result.passed is True
        assert "no model_factory" in result.reason
