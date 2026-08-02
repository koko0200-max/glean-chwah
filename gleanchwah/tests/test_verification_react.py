"""Tests for verification_react — 验证感知 ReAct Agent Harness (P0-5)."""

from __future__ import annotations

import asyncio

import pytest

from gleanchwah.agents.verification_react import (
    LLMAction,
    ReActStep,
    VerificationPhase,
    VerificationReAct,
    VerificationReActResult,
    VerificationResult,
    VerificationVerdict,
    simple_planner_from_actions,
)

# ── 数据结构 ────────────────────────────────────────────────────────────────


class TestEnums:
    def test_verification_phase_values(self):
        assert VerificationPhase.MID_SKILL.value == "mid_skill"
        assert VerificationPhase.END_SKILL.value == "end_skill"
        assert VerificationPhase.END_TASK.value == "end_task"

    def test_verification_verdict_values(self):
        assert VerificationVerdict.PASS.value == "pass"
        assert VerificationVerdict.FAIL.value == "fail"
        assert VerificationVerdict.RETRY.value == "retry"
        assert VerificationVerdict.ABORT.value == "abort"

    def test_verification_phase_count(self):
        assert len(VerificationPhase) == 3

    def test_verification_verdict_count(self):
        assert len(VerificationVerdict) == 4


class TestVerificationResult:
    def test_defaults(self):
        r = VerificationResult(passed=True)
        assert r.passed is True
        assert r.reason == ""
        assert r.confidence == 1.0
        assert r.evidence == {}
        assert r.suggestions == []
        assert r.verdict == VerificationVerdict.PASS

    def test_with_all_fields(self):
        r = VerificationResult(
            passed=False,
            reason="missing field",
            evidence={"got": "abc"},
            confidence=0.3,
            suggestions=["add retry"],
            verdict=VerificationVerdict.RETRY,
        )
        assert r.reason == "missing field"
        assert r.evidence["got"] == "abc"
        assert r.confidence == 0.3
        assert r.verdict == VerificationVerdict.RETRY

    def test_to_dict(self):
        r = VerificationResult(passed=True, reason="ok", confidence=0.9)
        d = r.to_dict()
        assert d["passed"] is True
        assert d["reason"] == "ok"
        assert d["confidence"] == 0.9
        assert d["verdict"] == "pass"

    def test_to_dict_contains_all_keys(self):
        d = VerificationResult(passed=True).to_dict()
        for key in ("passed", "reason", "evidence", "confidence", "suggestions", "verdict"):
            assert key in d


class TestReActStep:
    def test_defaults(self):
        step = ReActStep()
        assert step.thought == ""
        assert step.action == ""
        assert step.action_args == {}
        assert step.observation is None
        assert step.observation_ok is True
        assert step.verification is None
        assert step.phase == VerificationPhase.END_SKILL
        assert step.retry_count == 0
        assert len(step.id) == 8
        assert step.timestamp > 0

    def test_unique_ids(self):
        s1 = ReActStep()
        s2 = ReActStep()
        assert s1.id != s2.id

    def test_to_dict(self):
        step = ReActStep(
            thought="I should search",
            action="search",
            action_args={"q": "abc"},
            observation={"results": ["x", "y"]},
            observation_ok=True,
            phase=VerificationPhase.MID_SKILL,
        )
        d = step.to_dict()
        assert d["thought"] == "I should search"
        assert d["action"] == "search"
        assert d["action_args"]["q"] == "abc"
        assert d["observation"]["results"] == ["x", "y"]
        assert d["phase"] == "mid_skill"


class TestLLMAction:
    def test_defaults(self):
        a = LLMAction()
        assert a.action == "finish"
        assert a.is_final is False
        assert a.action_args == {}
        assert a.final_answer == ""

    def test_with_final(self):
        a = LLMAction(
            thought="done",
            action="finish",
            final_answer="all done",
            is_final=True,
        )
        assert a.is_final is True
        assert a.final_answer == "all done"


class TestVerificationReActResult:
    def test_defaults(self):
        r = VerificationReActResult(status=VerificationVerdict.PASS)
        assert r.status == VerificationVerdict.PASS
        assert r.steps == []
        assert r.total_retries == 0
        assert r.duration_seconds == 0.0
        assert r.passed is True

    def test_duration(self):
        r = VerificationReActResult(status=VerificationVerdict.FAIL)
        r.started_at = 100.0
        r.finished_at = 105.0
        assert r.duration_seconds == 5.0

    def test_passed_property(self):
        assert VerificationReActResult(status=VerificationVerdict.PASS).passed is True
        assert VerificationReActResult(status=VerificationVerdict.FAIL).passed is False
        assert VerificationReActResult(status=VerificationVerdict.RETRY).passed is False
        assert VerificationReActResult(status=VerificationVerdict.ABORT).passed is False

    def test_to_dict(self):
        r = VerificationReActResult(status=VerificationVerdict.PASS, final_answer="hi")
        d = r.to_dict()
        assert d["status"] == "pass"
        assert d["final_answer"] == "hi"
        assert d["step_count"] == 0
        assert d["steps"] == []


# ── simple_planner_from_actions ─────────────────────────────────────────────


class TestSimplePlannerFromActions:
    def test_returns_planner(self):
        planner = simple_planner_from_actions([
            LLMAction(thought="t1", action="search", action_args={"q": "x"}),
        ])
        assert callable(planner)

    def test_replay(self):
        planner = simple_planner_from_actions([
            LLMAction(thought="t1", action="search", action_args={"q": "x"}),
            LLMAction(thought="t2", action="finish", final_answer="done", is_final=True),
        ])

        async def run():
            a1 = await planner([], {})
            a2 = await planner([], {})
            a3 = await planner([], {})
            return a1, a2, a3

        a1, a2, a3 = asyncio.run(run())
        assert a1.action == "search"
        assert a1.thought == "t1"
        assert a2.action == "finish"
        assert a2.is_final is True
        assert a3.action == "finish"
        assert a3.thought == "done"


# ── 初始化校验 ──────────────────────────────────────────────────────────────


class TestInitValidation:
    def test_call_llm_must_be_callable(self):
        with pytest.raises(TypeError):
            VerificationReAct(
                call_llm="not_callable",
                skill_runner=lambda *a, **k: {},
                verifier=lambda *a, **k: VerificationResult(passed=True),
            )

    def test_skill_runner_must_be_callable(self):
        with pytest.raises(TypeError):
            VerificationReAct(
                call_llm=lambda *a, **k: LLMAction(),
                skill_runner=42,
                verifier=lambda *a, **k: VerificationResult(passed=True),
            )

    def test_verifier_must_be_callable(self):
        with pytest.raises(TypeError):
            VerificationReAct(
                call_llm=lambda *a, **k: LLMAction(),
                skill_runner=lambda *a, **k: {},
                verifier=None,
            )

    def test_max_steps_must_be_positive(self):
        with pytest.raises(ValueError):
            VerificationReAct(
                call_llm=lambda *a, **k: LLMAction(),
                skill_runner=lambda *a, **k: {},
                verifier=lambda *a, **k: VerificationResult(passed=True),
                max_steps=0,
            )

    def test_max_retries_must_be_non_negative(self):
        with pytest.raises(ValueError):
            VerificationReAct(
                call_llm=lambda *a, **k: LLMAction(),
                skill_runner=lambda *a, **k: {},
                verifier=lambda *a, **k: VerificationResult(passed=True),
                max_retries_per_step=-1,
            )


async def _trivial_skill(action, args, context):
    return {"ok": True}


async def _trivial_verify(step, context):
    return VerificationResult(passed=True)


# ── ReAct 主循环 ────────────────────────────────────────────────────────────


class _StubPlanner:
    """可记录调用次数的 planner."""
    def __init__(self, actions: list[LLMAction]) -> None:
        self.actions = list(actions)
        self.calls = 0

    async def __call__(self, messages, context) -> LLMAction:
        self.calls += 1
        if not self.actions:
            return LLMAction(thought="default", action="finish", final_answer="no_actions_left", is_final=True)
        return self.actions.pop(0)


class _StubSkill:
    """可记录调用历史的 skill_runner."""
    def __init__(self, outputs: list[dict] | None = None, fail_on: list[str] | None = None) -> None:
        self.outputs = list(outputs or [])
        self.fail_on = list(fail_on or [])
        self.calls: list[tuple[str, dict]] = []

    async def __call__(self, action: str, args: dict, context: dict) -> dict:
        self.calls.append((action, dict(args)))
        if action in self.fail_on:
            return {"ok": False, "error": f"simulated_failure_for_{action}"}
        if self.outputs:
            return self.outputs.pop(0)
        return {"ok": True, "result": f"ran_{action}"}


class _StubVerifier:
    """可记录验证历史的 verifier."""
    def __init__(self, pass_everything: bool = True) -> None:
        self.pass_everything = pass_everything
        self.calls = 0

    async def __call__(self, step: ReActStep, context: dict) -> VerificationResult:
        self.calls += 1
        if self.pass_everything:
            return VerificationResult(passed=True, reason="ok")
        return VerificationResult(passed=False, reason="failed", verdict=VerificationVerdict.ABORT)


class TestRunHappyPath:
    def test_single_action_then_finish(self):
        planner = _StubPlanner([
            LLMAction(thought="search", action="search", action_args={"q": "x"}),
            LLMAction(thought="done", action="finish", final_answer="found", is_final=True),
        ])
        skill = _StubSkill(outputs=[{"ok": True, "result": "data"}])
        verifier = _StubVerifier(pass_everything=True)

        agent = VerificationReAct(
            call_llm=planner,
            skill_runner=skill,
            verifier=verifier,
        )
        result = asyncio.run(agent.run("find x"))

        assert result.status == VerificationVerdict.PASS
        assert result.final_answer == "found"
        assert len(result.steps) == 2
        assert result.total_retries == 0
        assert planner.calls == 2
        assert skill.calls[0][0] == "search"
        assert verifier.calls == 2
        assert result.passed is True
        assert result.duration_seconds >= 0

    def test_first_action_is_final(self):
        planner = _StubPlanner([
            LLMAction(thought="no work needed", action="finish", final_answer="trivial", is_final=True),
        ])
        skill = _StubSkill()
        verifier = _StubVerifier(pass_everything=True)

        agent = VerificationReAct(
            call_llm=planner, skill_runner=skill, verifier=verifier,
        )
        result = asyncio.run(agent.run("trivial"))
        assert result.passed is True
        assert result.final_answer == "trivial"
        assert skill.calls == []

    def test_steps_recorded(self):
        planner = _StubPlanner([
            LLMAction(thought="s1", action="a1"),
            LLMAction(thought="s2", action="a2"),
            LLMAction(thought="s3", action="a3"),
            LLMAction(thought="fin", action="finish", final_answer="done", is_final=True),
        ])
        skill = _StubSkill()
        verifier = _StubVerifier()

        agent = VerificationReAct(planner, skill, verifier)
        result = asyncio.run(agent.run("multi"))

        assert len(result.steps) == 4
        actions = [s.action for s in result.steps]
        assert actions == ["a1", "a2", "a3", "finish"]
        assert all(s.verification is not None for s in result.steps)
        assert all(s.phase == VerificationPhase.END_SKILL for s in result.steps[:3])
        assert result.steps[-1].phase == VerificationPhase.END_TASK

    def test_steps_property_is_copy(self):
        async def finish_planner(messages, context):
            return LLMAction(action="finish", is_final=True, final_answer="x")

        async def trivial_skill(action, args, context):
            return {"ok": True}

        async def trivial_verify(step, context):
            return VerificationResult(passed=True)

        agent = VerificationReAct(finish_planner, trivial_skill, trivial_verify)
        asyncio.run(agent.run("g"))
        s1 = agent.steps
        s1.clear()
        assert len(agent.steps) >= 1


# ── 中途验证 ────────────────────────────────────────────────────────────────


class TestMidSkillVerification:
    def test_mid_skill_phase_triggered(self):
        planner = _StubPlanner([
            LLMAction(thought="s1", action="a1"),
            LLMAction(thought="s2", action="a2"),
            LLMAction(thought="s3", action="a3"),
            LLMAction(thought="s4", action="a4"),
            LLMAction(thought="fin", action="finish", final_answer="done", is_final=True),
        ])
        skill = _StubSkill()
        verifier = _StubVerifier()

        agent = VerificationReAct(
            planner, skill, verifier,
            enable_mid_skill_verify=True,
            mid_skill_interval=2,
        )
        result = asyncio.run(agent.run("multi"))

        phases = [s.phase for s in result.steps]
        assert VerificationPhase.MID_SKILL in phases
        assert phases[-1] == VerificationPhase.END_TASK

    def test_mid_skill_disabled(self):
        planner = _StubPlanner([
            LLMAction(thought="s1", action="a1"),
            LLMAction(thought="fin", action="finish", final_answer="done", is_final=True),
        ])
        skill = _StubSkill()
        verifier = _StubVerifier()

        agent = VerificationReAct(planner, skill, verifier, enable_mid_skill_verify=False)
        result = asyncio.run(agent.run("multi"))
        for s in result.steps[:-1]:
            assert s.phase == VerificationPhase.END_SKILL


# ── 重试与失败 ──────────────────────────────────────────────────────────────


class TestRetryAndFailure:
    def test_skill_retries_on_failure(self):
        planner = _StubPlanner([
            LLMAction(thought="try", action="flaky"),
            LLMAction(thought="fin", action="finish", final_answer="ok", is_final=True),
        ])
        skill = _StubSkill(fail_on=["flaky"])
        verifier = _StubVerifier(pass_everything=True)

        agent = VerificationReAct(
            planner, skill, verifier, max_retries_per_step=2,
        )
        result = asyncio.run(agent.run("retry-test"))
        # flaky 失败了, verifier 通过 (我们让verifier pass一切, 让skill继续重试)
        assert result.passed is True
        # 重试发生时, step.retry_count 应大于 0
        assert result.steps[0].retry_count >= 1

    def test_verifier_abort_halts(self):
        planner = _StubPlanner([
            LLMAction(thought="bad", action="bad_action"),
        ])
        skill = _StubSkill()

        async def abort_verifier(step, context):
            return VerificationResult(
                passed=False, reason="toxic action", verdict=VerificationVerdict.ABORT,
            )

        agent = VerificationReAct(
            planner, skill, abort_verifier, max_steps=10,
        )
        result = asyncio.run(agent.run("abort-test"))
        assert result.status == VerificationVerdict.ABORT
        assert "toxic" in result.final_answer

    def test_verifier_retry_continues(self):
        planner = _StubPlanner([
            LLMAction(thought="try1", action="retry_me"),
            LLMAction(thought="try2", action="retry_me"),
            LLMAction(thought="fin", action="finish", final_answer="done", is_final=True),
        ])
        skill = _StubSkill()

        call_count = {"n": 0}

        async def retry_then_pass(step, context):
            call_count["n"] += 1
            if call_count["n"] == 1:
                return VerificationResult(passed=False, reason="retry", verdict=VerificationVerdict.RETRY)
            return VerificationResult(passed=True, reason="ok")

        agent = VerificationReAct(planner, skill, retry_then_pass)
        result = asyncio.run(agent.run("retry-test"))
        assert result.passed is True
        # END_SKILL 阶段调用了2次 + END_TASK 调用了1次
        assert call_count["n"] == 3

    def test_verifier_fail_returns_fail(self):
        planner = _StubPlanner([
            LLMAction(thought="bad", action="x"),
        ])
        skill = _StubSkill()

        async def fail_verifier(step, context):
            return VerificationResult(passed=False, reason="nope", verdict=VerificationVerdict.FAIL)

        agent = VerificationReAct(planner, skill, fail_verifier)
        result = asyncio.run(agent.run("fail-test"))
        assert result.status == VerificationVerdict.FAIL
        assert "nope" in result.final_answer

    def test_max_steps_reached(self):
        infinite_actions = [
            LLMAction(thought=f"step{i}", action="loop") for i in range(20)
        ]
        planner = _StubPlanner(infinite_actions)
        skill = _StubSkill()
        verifier = _StubVerifier(pass_everything=True)

        agent = VerificationReAct(
            planner, skill, verifier, max_steps=5,
        )
        result = asyncio.run(agent.run("loop"))
        assert result.status == VerificationVerdict.FAIL
        assert "max_steps" in result.final_answer
        assert len(result.steps) == 5


# ── 异常处理 ────────────────────────────────────────────────────────────────


class TestExceptionHandling:
    def test_planner_exception_aborts(self):
        async def bad_planner(messages, context):
            raise RuntimeError("planner boom")

        agent = VerificationReAct(
            bad_planner,
            lambda *a, **k: {},
            lambda *a, **k: VerificationResult(passed=True),
        )
        result = asyncio.run(agent.run("err"))
        assert result.status == VerificationVerdict.ABORT
        assert "planner_error" in result.final_answer

    def test_verifier_exception_marks_step_failed(self):
        planner = _StubPlanner([
            LLMAction(thought="x", action="a"),
            LLMAction(thought="fin", action="finish", final_answer="done", is_final=True),
        ])
        skill = _StubSkill()

        async def boom_verifier(step, context):
            raise RuntimeError("verifier boom")

        agent = VerificationReAct(planner, skill, boom_verifier)
        result = asyncio.run(agent.run("err"))
        # 第一次 verify 抛异常, 标记 step.phase = END_SKILL, verification.passed=False
        # abort 走 verify_result.verdict = ABORT? 不, 默认是 PASS, 所以 fallback 走 FAIL
        assert result.status == VerificationVerdict.FAIL
        assert result.steps[0].verification is not None
        assert result.steps[0].verification.passed is False
        assert "verifier_error" in result.steps[0].verification.reason

    def test_skill_exception_caught_and_retried(self):
        planner = _StubPlanner([
            LLMAction(thought="x", action="bad"),
            LLMAction(thought="fin", action="finish", final_answer="done", is_final=True),
        ])

        call_count = {"n": 0}

        async def flaky_skill(action, args, context):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise ValueError("simulated")
            return {"ok": True, "result": "ok"}

        verifier = _StubVerifier()
        agent = VerificationReAct(
            planner, flaky_skill, verifier, max_retries_per_step=2,
        )
        result = asyncio.run(agent.run("flaky"))
        # 重试后成功
        assert result.passed is True
        assert call_count["n"] == 2


# ── 上下文传递 ──────────────────────────────────────────────────────────────


class TestContextPropagation:
    def test_goal_in_context(self):
        received_context: dict = {}

        async def capture_planner(messages, context):
            received_context.update(context)
            return LLMAction(thought="fin", action="finish", final_answer="x", is_final=True)

        agent = VerificationReAct(
            capture_planner,
            _trivial_skill,
            _trivial_verify,
        )
        asyncio.run(agent.run("my_goal"))
        assert received_context["goal"] == "my_goal"

    def test_initial_context_merged(self):
        received_context: dict = {}

        async def capture_planner(messages, context):
            received_context.update(context)
            return LLMAction(thought="fin", action="finish", final_answer="x", is_final=True)

        agent = VerificationReAct(
            capture_planner,
            _trivial_skill,
            _trivial_verify,
        )
        asyncio.run(agent.run("goal", initial_context={"tenant": "acme", "user": "alice"}))
        assert received_context["tenant"] == "acme"
        assert received_context["user"] == "alice"
        assert received_context["goal"] == "goal"

    def test_messages_accumulate(self):
        received_messages: list = []

        async def capture_planner(messages, context):
            received_messages.extend(messages)
            if len(messages) > 4:
                return LLMAction(thought="fin", action="finish", final_answer="x", is_final=True)
            return LLMAction(thought="next", action="a", action_args={"i": len(messages)})

        skill = _StubSkill()
        verifier = _StubVerifier()
        agent = VerificationReAct(capture_planner, skill, verifier, max_steps=5)
        asyncio.run(agent.run("g"))
        assert len(received_messages) >= 2
        assert received_messages[0]["role"] == "user"
        assert received_messages[0]["content"] == "g"


# ── 结束验证的灵活性 ────────────────────────────────────────────────────────


class TestEndTaskVerification:
    def test_low_confidence_fail(self):
        planner = _StubPlanner([
            LLMAction(thought="risky", action="finish", final_answer="maybe", is_final=True),
        ])

        async def strict_verifier(step, context):
            return VerificationResult(passed=False, reason="unsure", confidence=0.2)

        agent = VerificationReAct(planner, _StubSkill(), strict_verifier)
        result = asyncio.run(agent.run("low"))
        assert result.status == VerificationVerdict.FAIL
        assert "unsure" in result.final_answer

    def test_medium_confidence_warn_pass(self):
        planner = _StubPlanner([
            LLMAction(thought="ok", action="finish", final_answer="maybe", is_final=True),
        ])

        async def warn_verifier(step, context):
            return VerificationResult(passed=False, reason="minor", confidence=0.6)

        agent = VerificationReAct(planner, _StubSkill(), warn_verifier)
        result = asyncio.run(agent.run("warn"))
        assert result.passed is True
        assert "verify_warn" in result.final_answer

    def test_high_confidence_pass(self):
        planner = _StubPlanner([
            LLMAction(thought="great", action="finish", final_answer="yes", is_final=True),
        ])

        async def pass_verifier(step, context):
            return VerificationResult(passed=True, reason="all good", confidence=0.99)

        agent = VerificationReAct(planner, _StubSkill(), pass_verifier)
        result = asyncio.run(agent.run("pass"))
        assert result.status == VerificationVerdict.PASS
        assert result.final_answer == "yes"