"""SkillExecutor — 策略模式重构 agent.py 的三级降级逻辑（修正版）.

修正点（v1 → v2）：
  1. 移除错误的 `_get_skills` fallback 到 model_factory（model_factory 是 LLM factory，不是 skills system）
  2. PlaceholderExecutor 不再返回 success=True（避免被 Chain 当作"成功执行"）
  3. SkillExecutionContext 显式持有 skills 引用（不再用私有约定 `_skills_system`）
  4. Chain 单独处理 placeholder（最后一级，不算失败）
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class SkillExecutionContext:
    """技能执行上下文（跨执行器共享）。"""

    logger: logging.Logger
    model_factory: Any
    agent_id: str
    skills: Any = None  # 显式持有 skills 引用（修正 v1 的私有约定）


class SkillExecutor(ABC):
    """技能执行器抽象基类。"""

    @abstractmethod
    async def execute(
        self,
        name: str,
        args: dict[str, Any],
        context: SkillExecutionContext,
    ) -> tuple[bool, str | None, str | None]:
        """执行技能。返回 (success, result, error_reason)。"""

    @abstractmethod
    def can_handle(self, name: str, skills: Any) -> bool:
        """是否能处理指定技能。"""


# ── 实现 1: 标准 skills.run_skill 调用 ─────────────────────────────────────


class RunSkillExecutor(SkillExecutor):
    """优先执行器：调用 skills.run_skill()。"""

    async def execute(
        self,
        name: str,
        args: dict[str, Any],
        context: SkillExecutionContext,
    ) -> tuple[bool, str | None, str | None]:
        skills = context.skills
        if skills is None:
            return False, None, "skills system not available"
        if not hasattr(skills, "run_skill") or not callable(skills.run_skill):
            return False, None, "skills.run_skill not available"
        try:
            result = await skills.run_skill(
                name,
                args,
                {
                    "logger": context.logger,
                    "model_factory": context.model_factory,
                    "agent_id": context.agent_id,
                },
            )
            return True, str(result), None
        except Exception as e:
            return False, None, str(e)

    def can_handle(self, name: str, skills: Any) -> bool:
        return skills is not None and hasattr(skills, "run_skill") and callable(skills.run_skill)


# ── 实现 2: 直接调用 skill.run() ───────────────────────────────────────────


class DirectSkillExecutor(SkillExecutor):
    """次级执行器：直接调用 skill.run(**args)。"""

    async def execute(
        self,
        name: str,
        args: dict[str, Any],
        context: SkillExecutionContext,
    ) -> tuple[bool, str | None, str | None]:
        skills = context.skills
        if skills is None:
            return False, None, "skills system not available"
        skill = skills.get(name) if hasattr(skills, "get") else None
        if not skill:
            return False, None, f"Skill '{name}' not found"
        if not hasattr(skill, "run") or not callable(skill.run):
            return False, None, f"Skill '{name}' has no run() method"
        try:
            result = await skill.run(**args)
            return True, str(result), None
        except Exception as e:
            return False, None, str(e)

    def can_handle(self, name: str, skills: Any) -> bool:
        if skills is None or not hasattr(skills, "get"):
            return False
        skill = skills.get(name)
        return skill is not None and hasattr(skill, "run") and callable(skill.run)


# ── 实现 3: 占位提示（修正版：success=False，避免掩盖真实失败） ─────────────


class PlaceholderExecutor(SkillExecutor):
    """兜底执行器：返回友好提示，但标记 success=False。

    修正 v1 的问题：v1 返回 success=True，导致 Chain 把 placeholder 当作"成功执行"，
    掩盖了前面执行器的真实失败。v2 返回 success=False，Chain 单独处理 placeholder。
    """

    async def execute(
        self,
        name: str,
        args: dict[str, Any],
        context: SkillExecutionContext,
    ) -> tuple[bool, str | None, str | None]:
        placeholder_msg = (
            f"[{name}] Skill registered but no execute() function available. "
            f"Ensure SkillSystem.run_skill() or Skill.run() is implemented."
        )
        # 修正：success=False，让 Chain 知道这是 placeholder 而非真实执行
        return False, placeholder_msg, None

    def can_handle(self, name: str, skills: Any) -> bool:
        return True  # 总是能兜底


# ── SkillExecutorChain ─────────────────────────────────────────────────────


class SkillExecutorChain:
    """技能执行器链：按优先级尝试，直到成功。"""

    def __init__(
        self,
        skills_system: Any = None,
        executors: list[SkillExecutor] | None = None,
    ):
        self.skills_system = skills_system
        self.executors = executors or [
            RunSkillExecutor(),
            DirectSkillExecutor(),
            PlaceholderExecutor(),
        ]

    async def execute(
        self,
        tool_call: Any,
        context: SkillExecutionContext,
    ) -> Any:
        """执行 tool_call，返回执行后的 tool_call。"""
        name = tool_call.name
        args = tool_call.arguments or {}
        start = time.monotonic()

        # 修正：显式传递 skills 引用
        context.skills = self.skills_system

        last_error: str | None = None
        for i, executor in enumerate(self.executors):
            if not executor.can_handle(name, self.skills_system):
                continue
            success, result, error = await executor.execute(name, args, context)

            # 修正：PlaceholderExecutor 的 success=False 不算失败，是兜底提示。
            # 但若前面的真实执行器（RunSkill/Direct）已实际执行并失败（last_error 非空），
            # 则保留 FAILED，不被占位提示覆盖——否则真实执行失败会被静默吞成"成功"，
            # 导致账本永远无 FAILED、看板失败率恒为 0、GEP 进化方向被污染。
            if isinstance(executor, PlaceholderExecutor):
                if last_error:
                    tool_call.error = last_error
                    tool_call.duration_ms = (time.monotonic() - start) * 1000
                    return tool_call
                tool_call.result = result  # 友好提示
                tool_call.duration_ms = (time.monotonic() - start) * 1000
                logger.debug("Skill '%s' executed via placeholder (no real executor)", name)
                return tool_call

            if success and result is not None:
                tool_call.result = result
                tool_call.duration_ms = (time.monotonic() - start) * 1000
                logger.debug("Skill '%s' executed via %s", name, type(executor).__name__)
                return tool_call

            last_error = error
            if i < len(self.executors) - 1:
                logger.debug(
                    "Executor %s failed for '%s': %s, trying next",
                    type(executor).__name__,
                    name,
                    error,
                )

        # 所有执行器都失败
        tool_call.error = last_error or "No executor could handle this tool call"
        tool_call.duration_ms = (time.monotonic() - start) * 1000
        return tool_call

    def add_executor(self, executor: SkillExecutor, position: int | None = None) -> None:
        """动态添加执行器。"""
        if position is None:
            self.executors.append(executor)
        else:
            self.executors.insert(position, executor)

    def remove_executor(self, executor_class: type) -> bool:
        """按类型移除执行器。"""
        for i, ex in enumerate(self.executors):
            if isinstance(ex, executor_class):
                del self.executors[i]
                return True
        return False


# ── 工厂函数 ─────────────────────────────────────────────────────────────


def create_default_chain(skills_system: Any = None) -> SkillExecutorChain:
    """创建默认执行器链。"""
    return SkillExecutorChain(skills_system=skills_system)


def create_strict_chain(skills_system: Any = None) -> SkillExecutorChain:
    """严格模式：只用 RunSkillExecutor。"""
    return SkillExecutorChain(
        skills_system=skills_system,
        executors=[RunSkillExecutor()],
    )


def create_permissive_chain(skills_system: Any = None) -> SkillExecutorChain:
    """宽松模式：跳过 RunSkillExecutor，直接到 Direct。"""
    return SkillExecutorChain(
        skills_system=skills_system,
        executors=[DirectSkillExecutor(), PlaceholderExecutor()],
    )
