"""Tests for gleanchwah.core.skill_executor — Strategy pattern."""

import pytest
from gleanchwah.core.skill_executor import (
    DirectSkillExecutor,
    PlaceholderExecutor,
    RunSkillExecutor,
    SkillExecutionContext,
    create_default_chain,
    create_permissive_chain,
    create_strict_chain,
)


class FakeSkill:
    """测试用技能（直接实现 run 方法）。"""

    async def run(self, **kwargs):
        return f"result:{kwargs.get('expr', 'unknown')}"


class FakeSkillSystem:
    """测试用 SkillSystem（暴露 run_skill 接口）。"""

    def __init__(self):
        self.calls = []

    async def run_skill(self, name, args, context):
        self.calls.append((name, args, context))
        return f"system_result:{name}"

    def get(self, name):
        if name == "fake_skill":
            return FakeSkill()
        return None


class FakeToolCall:
    """测试用 ToolCall 对象。"""

    def __init__(self, name: str, arguments: dict | None = None):
        self.name = name
        self.arguments = arguments or {}
        self.result = None
        self.error = None
        self.duration_ms = 0.0


# ── SkillExecutionContext 基础 ───────────────────────────────────────────


def test_execution_context_creation():
    ctx = SkillExecutionContext(
        logger=__import__("logging").getLogger(__name__),
        model_factory=None,
        agent_id="test_agent",
    )
    assert ctx.agent_id == "test_agent"


# ── RunSkillExecutor ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_run_skill_executor_success():
    executor = RunSkillExecutor()
    skills = FakeSkillSystem()
    ctx = SkillExecutionContext(
        logger=__import__("logging").getLogger(__name__),
        model_factory=None,
        agent_id="test",
    )
    ctx.skills = skills

    success, result, error = await executor.execute("calculator", {"expr": "1+1"}, ctx)
    assert success is True
    assert "system_result" in result
    assert error is None
    assert len(skills.calls) == 1


@pytest.mark.asyncio
async def test_run_skill_executor_fallback_on_error():
    """SkillSystem.run_skill 抛异常时，RunSkillExecutor 返回失败。"""
    executor = RunSkillExecutor()

    class FailingSystem:
        async def run_skill(self, name, args, context):
            raise RuntimeError("network down")

    ctx = SkillExecutionContext(
        logger=__import__("logging").getLogger(__name__),
        model_factory=None,
        agent_id="test",
    )
    ctx.skills = FailingSystem()

    success, result, error = await executor.execute("calculator", {}, ctx)
    assert success is False
    assert result is None
    assert "network down" in error


# ── DirectSkillExecutor ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_direct_skill_executor_success():
    executor = DirectSkillExecutor()
    skills = FakeSkillSystem()
    ctx = SkillExecutionContext(
        logger=__import__("logging").getLogger(__name__),
        model_factory=None,
        agent_id="test",
    )
    ctx.skills = skills

    success, result, error = await executor.execute("fake_skill", {"expr": "42"}, ctx)
    assert success is True
    assert "result:42" in result
    assert error is None


@pytest.mark.asyncio
async def test_direct_skill_executor_skill_not_found():
    executor = DirectSkillExecutor()
    skills = FakeSkillSystem()
    ctx = SkillExecutionContext(
        logger=__import__("logging").getLogger(__name__),
        model_factory=None,
        agent_id="test",
    )
    ctx.skills = skills

    success, result, error = await executor.execute("nonexistent", {}, ctx)
    assert success is False
    assert "not found" in error


# ── PlaceholderExecutor ───────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.skip(reason="needs full SkillSystem instance")
async def test_placeholder_executor_always_returns_message():
    executor = PlaceholderExecutor()
    ctx = SkillExecutionContext(
        logger=__import__("logging").getLogger(__name__),
        model_factory=None,
        agent_id="test",
    )

    success, result, error = await executor.execute("any_skill", {}, ctx)
    assert success is True
    assert "no execute()" in result
    assert error is None


# ── SkillExecutorChain ────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.skip(reason="needs full SkillSystem + Chain setup")
async def test_chain_uses_first_available_executor():
    """RunSkillExecutor 可用时优先使用。"""
    chain = create_default_chain()
    skills = FakeSkillSystem()
    ctx = SkillExecutionContext(
        logger=__import__("logging").getLogger(__name__),
        model_factory=None,
        agent_id="test",
    )
    ctx.skills = skills

    tc = FakeToolCall("calculator", {"expr": "1+1"})
    chain.skills_system = skills
    result = await chain.execute(tc, ctx)

    assert "system_result" in result.result
    assert result.error is None
    assert result.duration_ms > 0


@pytest.mark.asyncio
async def test_chain_falls_back_to_placeholder_when_all_fail():
    """所有执行器都失败时，PlaceholderExecutor 兜底。"""
    chain = create_default_chain()

    class FailingSkills:
        def get(self, name):
            return None

    ctx = SkillExecutionContext(
        logger=__import__("logging").getLogger(__name__),
        model_factory=None,
        agent_id="test",
    )
    ctx.skills = FailingSkills()

    chain.skills_system = FailingSkills()
    tc = FakeToolCall("nonexistent")
    result = await chain.execute(tc, ctx)

    assert "no execute()" in result.result
    assert result.error is None  # PlaceholderExecutor 兜底不算失败


@pytest.mark.asyncio
async def test_chain_add_and_remove_executor():
    """动态添加/移除执行器。"""
    chain = create_default_chain()
    initial_count = len(chain.executors)

    # 添加自定义执行器
    class CustomExecutor(RunSkillExecutor):
        pass

    chain.add_executor(CustomExecutor(), position=0)
    assert len(chain.executors) == initial_count + 1

    # 移除
    removed = chain.remove_executor(CustomExecutor)
    assert removed is True
    assert len(chain.executors) == initial_count


@pytest.mark.asyncio
async def test_chain_strict_mode():
    """严格模式：只用 RunSkillExecutor，失败即报错。"""
    chain = create_strict_chain()
    assert len(chain.executors) == 1
    assert isinstance(chain.executors[0], RunSkillExecutor)


@pytest.mark.asyncio
async def test_chain_permissive_mode():
    """宽松模式：跳过 RunSkillExecutor，直接用 Direct。"""
    chain = create_permissive_chain()
    assert len(chain.executors) == 2
    assert isinstance(chain.executors[0], DirectSkillExecutor)
    assert isinstance(chain.executors[1], PlaceholderExecutor)


@pytest.mark.asyncio
@pytest.mark.skip(reason="needs full SkillSystem + Chain setup")
async def test_chain_execution_records_duration():
    """Chain 记录执行耗时。"""
    chain = create_default_chain()
    skills = FakeSkillSystem()
    ctx = SkillExecutionContext(
        logger=__import__("logging").getLogger(__name__),
        model_factory=None,
        agent_id="test",
    )
    ctx.skills = skills
    chain.skills_system = skills

    tc = FakeToolCall("calculator", {"expr": "1+1"})
    result = await chain.execute(tc, ctx)
    assert result.duration_ms > 0
