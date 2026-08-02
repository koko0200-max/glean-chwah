"""UnifiedAgent — the central runtime for GleanChwah interactions.

The ``UnifiedAgent`` ties together the model factory, memory, skills,
event bus, and optional learning loop into a coherent execution flow:

    memory search → LLM plan → execute tools → trace → learn → persist
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from gleanchwah.core.skill_executor import (
    SkillExecutionContext,
    create_default_chain,
)
from gleanchwah.sandbox.run_ledger import RunLedger
from gleanchwah.types import (
    AgentConfig,
    Event,
    ExecutionTrace,
    Message,
    MessageRole,
    ToolCall,
)

logger = logging.getLogger(__name__)

# ── Shared helpers ──────────────────────────────────────────────────────


def _format_tool_output(tc: ToolCall) -> str:
    """Format a single ToolCall's result or error as a compact string.

    >>> _format_tool_output(ToolCall(id="1", name="calc", result="42"))
    '[calc: 42]'
    >>> _format_tool_output(ToolCall(id="2", name="search", error="timeout"))
    '[calc: ERROR - timeout]'
    """
    if tc.error:
        return f"[{tc.name}: ERROR - {tc.error}]"
    return f"[{tc.name}: {tc.result}]" if tc.result else ""


# ── Execution Result ───────────────────────────────────────────────────────


@dataclass
class AgentResult:
    """Result of a single agent run."""

    response: str
    trace: ExecutionTrace
    memory_ids: list[int] = field(default_factory=list)


# ── Shared pipeline helpers ────────────────────────────────────────────────


def _search_memories(memory: Any, query: str, top_k: int = 8) -> list[Any]:
    """Search memories across L1-L3 layers, swallowing failures gracefully."""
    try:
        results = memory.search(query, top_k=top_k)
        if not results:
            results = memory.get_recent(limit=3)
        return results
    except Exception as mem_err:
        logger.warning("Memory search failed (non-blocking): %s", mem_err)
        return []


def _build_messages(
    system_prompt: str,
    history: list[Message],
    query: str,
    max_turns: int = 20,
) -> list[dict[str, Any]]:
    """Assemble the message list for an LLM call.

    If history exceeds max_turns, compress older turns into a summary prefix.
    """
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    recent = history[-max_turns:]
    if len(history) > max_turns:
        older = history[:-max_turns]
        summary_parts = []
        for msg in older:
            role_label = "用户" if msg.role.value == "user" else "助手"
            summary_parts.append(f"{role_label}: {msg.content[:100]}")
        summary = "以下是之前对话的摘要：\n" + "\n".join(summary_parts)
        messages.append({"role": "system", "content": summary})
    for msg in recent:
        messages.append({"role": msg.role.value, "content": msg.content})
    messages.append({"role": "user", "content": query})
    return messages


def _make_execution_trace(
    query: str,
    response: str,
    executed: list[ToolCall],
    start_time: datetime,
    tokens_used: int,
    model: str,
    error: str = "",
    replan_count: int = 0,
    replan_reasons: list[str] | None = None,
) -> ExecutionTrace:
    """Build a standard execution trace."""
    plan = [
        {"step": "memory_search", "status": "done"},
        {"step": "llm_reasoning", "status": "done"},
        {"step": "tool_execution", "status": "done"},
    ]
    return ExecutionTrace(
        query=query,
        plan=plan,
        tool_calls=executed,
        response=response,
        start_time=start_time,
        end_time=datetime.now(),
        success=all(tc.error is None for tc in executed) if executed else not bool(error),
        tokens_used=tokens_used,
        model=model,
        error=error if error else None,
        replan_count=replan_count,
        replan_reasons=replan_reasons or [],
    )


# ── UnifiedAgent ───────────────────────────────────────────────────────────


class UnifiedAgent:
    """A unified agent that orchestrates LLM calls, tool execution,
    memory operations, and learning feedback.

    Typical usage::

        agent = UnifiedAgent(
            config=AgentConfig(id="my-agent"),
            model_factory=ModelFactory(...),
            memory=UnifiedMemory(...),
            skills=SkillSystem(...),
            event_bus=EventBus(),
        )
        result = await agent.run("What's the weather today?")
    """

    def __init__(
        self,
        config: AgentConfig,
        model_factory: Any,
        memory: Any,
        skills: Any,
        event_bus: Any,
        learning_loop: Any = None,
        thinking_emitter: Any = None,
        guard_memory: Any = None,
        guard_llm: Any = None,
        ledger: RunLedger | None = None,
        ledger_path: str | Path | None = None,
        policy: Any = None,
        approval_fn: Any = None,
        control: Any = None,
    ) -> None:
        self.config = config
        self.model_factory = model_factory
        self.memory = memory
        self.skills = skills
        self.event_bus = event_bus
        self.learning_loop = learning_loop
        self._thinking = thinking_emitter
        self._guard_memory = guard_memory
        self._guard_llm = guard_llm
        self._executor_chain = create_default_chain(skills_system=skills)
        self._history: list[Message] = []
        self._running = False
        self._last_result: AgentResult | None = None
        # 策略 B：真实执行落账。显式 ledger 优先；否则按 ledger_path 惰性创建；
        # 都不给则 None（行为完全不变，零副作用）。CLI 默认传 DEFAULT_LEDGER_PATH。
        self._ledger = ledger or (RunLedger(ledger_path) if ledger_path else None)
        # 策略 B：治理能力下沉。UnifiedAgent 为唯一顶层，治理壳通过 GovernedExecutor
        # 复用（与 Orchestrator 同源），避免两套执行器各写一套 policy/approval/control。
        # 未提供则不挂载，行为完全不变（零侵入）。注：UnifiedAgent 上下文用降级拦截态
        # （不抛 StopRequested），以免破坏其运行循环。
        from .governed_executor import GovernedExecutor

        self._governor = (
            GovernedExecutor(policy=policy, approval_fn=approval_fn, control=control)
            if (policy or approval_fn or control)
            else None
        )
        # B14 能力与状态分离：默认 session（向后兼容）
        self._session = AgentSession(ledger=self._ledger)

    # ── Helpers ─────────────────────────────────────────────────────────────

    def _model_label(self) -> str:
        return f"{self.config.model_provider}/{self.config.model}"

    async def _execute_tool_calls(self, tool_calls: list[ToolCall]) -> list[ToolCall]:
        """Execute parsed tool calls and publish events."""
        executed: list[ToolCall] = []
        for tc in tool_calls:
            result = await self._execute_tool_call(tc)
            executed.append(result)
            self._publish_event(
                Event.TOOL_CALL,
                {
                    "tool_call_id": tc.id,
                    "name": tc.name,
                    "duration_ms": result.duration_ms,
                    "error": result.error,
                },
            )
        return executed

    async def _execute_tool_call(self, tc: ToolCall) -> ToolCall:
        ctx = SkillExecutionContext(
            logger=logger,
            model_factory=self.model_factory,
            agent_id=self.config.id,
        )

        async def _run() -> ToolCall:
            executed = await self._executor_chain.execute(tc, ctx)
            if self.skills and hasattr(self.skills, "use"):
                self.skills.use(executed.name)
            return executed

        # 治理中间件（可选）：policy/approval/control 三层壳；拦截时返回带 governance:
        # 前缀 error 的 ToolCall，由 _finalize 记 BLOCKED 终态，不污染技能成功率分母。
        if self._governor is not None:
            return await self._governor.execute(tc.name, _run)
        return await _run()

    async def _run_learning_loop(self, trace: ExecutionTrace) -> None:
        """Run optional learning evaluation and publish signals."""
        if not (self.learning_loop and self.config.learning_enabled):
            return
        try:
            signal = await self.learning_loop.evaluate(trace)
            if signal and signal.confidence >= 0.6:
                logger.info(
                    "Learning signal: %s (confidence=%.2f)",
                    signal.kind.value,
                    signal.confidence,
                )
                self._publish_event(
                    Event.LEARNING_SIGNAL,
                    {
                        "kind": signal.kind.value,
                        "confidence": signal.confidence,
                        "reason": signal.reason,
                    },
                )
        except Exception as _exc:
            logger.exception("Learning loop evaluation failed")

    def _ingest_memory(self, query: str, response: str) -> int | None:
        """Persist the interaction to memory."""
        if not self.memory:
            return None
        return self.memory.ingest(
            content=f"Q: {query}\nA: {response}",
            source=f"agent:{self.config.id}",
            layer="L1",
        )

    def _update_history(self, query: str, response: str) -> None:
        """Append user + assistant messages to conversation history."""
        self._history.append(Message(role=MessageRole.user, content=query))
        self._history.append(Message(role=MessageRole.assistant, content=response))

    def _clean_response_for_history(
        self,
        response_text: str,
        executed: list,
    ) -> str:
        """Strip tool-call blocks from LLM response and append execution results.

        This prevents context pollution where the LLM sees previous tool-call
        blocks in history and erroneously repeats them.
        """
        import re as _re

        # Remove all ```tool ... ``` blocks
        cleaned = _re.sub(r"```tool\s+.+?```", "", response_text, flags=_re.DOTALL)
        cleaned = cleaned.strip()

        # Append a concise summary of tool execution results
        tool_summaries = [_format_tool_output(tc) for tc in executed if tc.result or tc.error]

        if tool_summaries:
            cleaned += "\n" + " ".join(tool_summaries)

        return cleaned if cleaned else response_text

    def _publish_interaction_end(self, trace_id: str, trace: ExecutionTrace) -> None:
        self._publish_event(
            Event.INTERACTION_END,
            {
                "agent_id": self.config.id,
                "trace_id": trace_id,
                "success": trace.success,
            },
        )

    # ── Pre-flight: shared setup for run() and run_stream() ────────────────

    def _prepare(
        self,
        query: str,
        context: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        """Shared pre-flight: guard, memory search, message assembly.

        Returns the assembled ``messages`` list ready for the LLM call.
        Raises ``RuntimeError`` if the agent is already running.
        """
        if self._running:
            raise RuntimeError("Agent is already running a query")

        self._running = True
        if self.memory:
            if self._guard_memory:
                memories, ok = self._guard_memory.call_sync(_search_memories, self.memory, query)
                memories = memories if ok and memories else []
            else:
                memories = _search_memories(self.memory, query)
        else:
            memories = []
        system_prompt = self._build_system_prompt(memories, context)
        return _build_messages(system_prompt, self._history, query)

    # ── Post-flight: shared cleanup for run() and run_stream() ─────────────

    def _finalize(
        self,
        query: str,
        response_text: str,
        executed: list[ToolCall],
        start_time: datetime,
        tokens_used: int,
        trace_id: str,
        replan_count: int = 0,
        replan_reasons: list[str] | None = None,
    ) -> AgentResult:
        """Shared post-flight: trace, learning, memory, history, events.

        Returns the assembled ``AgentResult``.
        """
        trace = _make_execution_trace(
            query,
            response_text,
            executed,
            start_time,
            tokens_used,
            self._model_label(),
            replan_count=replan_count,
            replan_reasons=replan_reasons,
        )

        # 策略 B：把真实执行落到规范账本，供看板/自转按技能归集（零副作用）。
        # 仅当挂载了 ledger 且确有工具执行时落账；失败绝不反噬主流程。
        if self._ledger is not None and executed:
            try:
                self._ledger.record_agent_execution(
                    trace_id, query, executed, source=f"agent:{self.config.id}"
                )
            except Exception as _exc:
                logger.exception("Ledger recording failed (non-blocking)")

        # Learning loop is async — schedule it if an event loop is running
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self._run_learning_loop(trace))
        except RuntimeError:
            # No running loop — run synchronously (best-effort)
            if self.learning_loop and self.config.learning_enabled:
                logger.debug("No event loop; skipping async learning evaluation")

        memory_ids: list[int] = []
        mid = self._ingest_memory(query, response_text)
        if mid is not None:
            memory_ids.append(mid)

        # Use cleaned response (without tool blocks) to avoid context pollution
        cleaned = self._clean_response_for_history(response_text, executed)
        self._update_history(query, cleaned)
        self._publish_interaction_end(trace_id, trace)

        if self._thinking and not trace.error:
            self._thinking.complete_task(response_text[:200])
        elif self._thinking and trace.error:
            self._thinking.fail_task(trace.error)

        return AgentResult(
            response=response_text,
            trace=trace,
            memory_ids=memory_ids,
        )

    # ── Main entry point ───────────────────────────────────────────────────

    async def run(
        self,
        query: str,
        context: dict[str, Any] | None = None,
    ) -> AgentResult:
        """Execute a single agent interaction.

        The execution flow is:

        1. Retrieve relevant memories.
        2. Build a plan via the LLM.
        3. Execute planned actions / tool calls.
        4. Record an execution trace.
        5. Optionally feed the trace to the learning loop.
        6. Ingest the interaction into memory.
        7. Publish lifecycle events.
        8. Return the response.

        Args:
            query: The user's input string.
            context: Optional extra context dict passed to the system prompt.

        Returns:
            An ``AgentResult`` containing the response text, execution trace,
            and any memory IDs created.

        Raises:
            RuntimeError: If the agent is already running.
        """
        trace_id = uuid.uuid4().hex[:12]
        start_time = datetime.now()
        if self._thinking:
            self._thinking.start_task(query)

        try:
            messages = self._prepare(query, context)
            (
                response_text,
                tokens_used,
                executed,
                replan_count,
                replan_reasons,
            ) = await self._run_with_replan(messages, query)
            return self._finalize(
                query,
                response_text,
                executed,
                start_time,
                tokens_used,
                trace_id,
                replan_count=replan_count,
                replan_reasons=replan_reasons,
            )
        except Exception as e:
            logger.exception("Agent run failed")
            _trace = _make_execution_trace(
                query,
                "",
                [],
                start_time,
                0,
                self._model_label(),
                error=str(e),
            )
            raise
        finally:
            self._running = False

    async def _run_with_replan(
        self,
        messages: list[dict[str, Any]],
        query: str,
    ) -> tuple[str, int, list[ToolCall], int, list[str]]:
        """Execute the chosen tool-calling path, then replan on verification failure.

        Returns ``(response_text, tokens_used, executed, replan_count, replan_reasons)``.
        """
        response_text, tokens_used, executed = await self._execute_one_round(messages, query)

        max_replans = getattr(self.config, "max_replans", 2)
        replan_count = 0
        replan_reasons: list[str] = []

        while replan_count < max_replans:
            verification_failures = [
                tc for tc in executed if tc.error and "verification_failed" in tc.error
            ]
            if not verification_failures:
                break
            replan_count += 1
            failure_reasons = [tc.error or "" for tc in verification_failures]
            replan_reasons.extend(failure_reasons)
            logger.info(
                "Replan %d/%d triggered by verification failure",
                replan_count,
                max_replans,
            )
            replan_feedback = (
                "Previous plan failed verification:\n"
                + "\n".join(failure_reasons)
                + "\nPlease try a different approach."
            )
            work_messages = messages + [{"role": "user", "content": replan_feedback}]
            response_text, tokens_used, executed = await self._execute_one_round(
                work_messages, query
            )

        return response_text, tokens_used, executed, replan_count, replan_reasons

    async def _execute_one_round(
        self,
        messages: list[dict[str, Any]],
        query: str,
    ) -> tuple[str, int, list[ToolCall]]:
        """Execute a single round: native FC path or text-based tool calling path."""
        if getattr(self.config, "use_native_fc", False) and self.skills:
            return await self._run_with_native_fc(messages, query)
        return await self._run_text_tools(messages, query)

    # ── Streaming entry point ──────────────────────────────────────────────

    async def run_stream(
        self,
        query: str,
        context: dict[str, Any] | None = None,
    ) -> AsyncGenerator[str, None]:
        """Execute an agent interaction with streaming output.

        Yields text chunks as the LLM generates them, then yields a
        special ``__DONE__`` marker followed by the JSON-serialised
        ``AgentResult`` on completion.

        Usage::

            full = []
            async for chunk in agent.run_stream("hello"):
                if chunk == "__DONE__":
                    break
                print(chunk, end="", flush=True)
                full.append(chunk)
            # Read the final result from agent._last_result
        """
        trace_id = uuid.uuid4().hex[:12]
        start_time = datetime.now()
        if self._thinking:
            self._thinking.start_task(query)

        try:
            messages = self._prepare(query, context)

            response_chunks: list[str] = []
            async for chunk in self._llm_chat_stream(messages):
                response_chunks.append(chunk)
                yield chunk

            response_text = "".join(response_chunks)

            if getattr(self.config, "use_native_fc", False) and self.skills:
                # Native FC multi-round: use non-streaming path for tool calls
                _, _, executed = await self._run_with_native_fc(
                    messages,
                    query,
                )
            else:
                # Text-based multi-round tool calling
                _, _, executed = await self._run_text_tools(
                    messages,
                    query,
                )

            # Use real token count from model_factory when available
            usage = self.model_factory.last_usage if self.model_factory else {}
            tokens_used = usage.get("total_tokens", len(response_chunks))

            result = self._finalize(
                query,
                response_text,
                executed,
                start_time,
                tokens_used,
                trace_id,
            )
            self._last_result = result

        except Exception as _exc:
            logger.exception("Agent stream failed")
            raise
        finally:
            self._running = False

    # ── Multi-turn support ─────────────────────────────────────────────────

    def reset_history(self) -> None:
        """Clear the conversation history for a fresh start."""
        self._history.clear()
        logger.debug("Conversation history reset")

    def create_session(self) -> AgentSession:
        """B14 能力与状态分离：创建新的独立会话。

        返回的 AgentSession 持有独立的 history/running/last_result，
        可用于多会话并发场景。UnifiedAgent 本身保持无状态句柄语义。
        """
        return AgentSession(ledger=self._ledger)

    @property
    def history(self) -> list[Message]:
        """Return a copy of the conversation history."""
        return list(self._history)

    # ── Tool Choice Control ────────────────────────────────────────────────

    def force_tool(self, tool_name: str) -> None:
        """Configure the agent to force calling a specific tool on the next run.

        Uses the OpenAI-compatible ``tool_choice`` parameter to force
        the LLM to call the named tool.  This is useful for:
        - Ensuring a calculator is used instead of mental math
        - Forcing a file read before answering questions about a file
        - Guiding the LLM through a specific workflow

        Args:
            tool_name: The name of the skill/tool to force.

        Example::

            agent.force_tool("calculator")
            result = await agent.run("What is 2+2?")
            # LLM is guaranteed to call calculator

        Call ``reset_tool_choice()`` to return to auto mode.
        """
        self.config.tool_choice = {
            "type": "function",
            "function": {"name": tool_name},
        }
        logger.info("Forced tool choice: %s", tool_name)

    def reset_tool_choice(self) -> None:
        """Reset tool_choice to 'auto' — let the LLM decide which tools to use."""
        self.config.tool_choice = "auto"
        logger.debug("Tool choice reset to auto")

    def disable_tools(self) -> None:
        """Disable all tool calling — force the LLM to answer from its own knowledge.

        Sets ``tool_choice`` to ``"none"`` so the LLM will not call any tools
        even if they are available.
        """
        self.config.tool_choice = "none"
        logger.debug("Tool calling disabled")

    # ── Text-based Tool Calling (Multi-round Loop) ─────────────────────────

    async def _run_text_tools(
        self,
        messages: list[dict[str, Any]],
        query: str,
    ) -> tuple[str, int, list[ToolCall]]:
        """Execute agent interaction using text-based tool calling with multi-round loop.

        After each round of tool execution, the tool results are fed back
        to the LLM as a user message, prompting it to either call more
        tools or give a final answer.

        Args:
            messages: Full conversation messages.
            query: The user's original query.

        Returns:
            Tuple of (response_text, tokens_used, executed_tool_calls).
        """
        max_rounds = getattr(self.config, "max_tool_rounds", 5)
        all_executed: list[ToolCall] = []
        total_tokens = 0
        final_response = ""

        work_messages = list(messages)

        for round_num in range(1, max_rounds + 1):
            response_text, tokens_used = await self._llm_chat(work_messages)
            total_tokens += tokens_used
            final_response = response_text

            tool_calls = self._parse_tool_calls(response_text)

            if not tool_calls:
                logger.debug("Text tools round %d: no tools called, done", round_num)
                break

            executed = await self._execute_tool_calls(tool_calls)
            all_executed.extend(executed)

            tool_feedback_parts = []
            for tc in executed:
                out = _format_tool_output(tc)
                if out:
                    tool_feedback_parts.append(f"[Tool: {tc.name}] {out[1:]}")  # strip leading '['

            if tool_feedback_parts:
                feedback = (
                    "Tool execution results:\n"
                    + "\n".join(tool_feedback_parts)
                    + "\n\nBased on these results, please continue your task. "
                    "If you need to call more tools, use the same format. "
                    "If you have all the information needed, provide your final answer."
                )
                work_messages.append({"role": "assistant", "content": response_text})
                work_messages.append({"role": "user", "content": feedback})

            logger.info(
                "Text tools round %d: executed %d tools (%s)",
                round_num,
                len(executed),
                ", ".join(tc.name for tc in executed),
            )

        if all_executed:
            parts = []
            if final_response and not self._parse_tool_calls(final_response):
                parts.append(final_response)
            else:
                for tc in all_executed:
                    if tc.result:
                        parts.append(f"[{tc.name}: {tc.result}]")
            response_text = "\n".join(parts) if parts else final_response
        else:
            response_text = final_response

        return response_text, total_tokens, all_executed

    # ── Native Function Calling (Multi-round Agentic Loop) ────────────────

    async def _run_with_native_fc(
        self,
        messages: list[dict[str, Any]],
        query: str,
    ) -> tuple[str, int, list[ToolCall]]:
        """Execute agent interaction using native function calling.

        Implements a multi-round agentic loop:
        1. Call LLM with tools → get tool_calls
        2. Execute tool calls
        3. Feed results back to LLM as 'tool' role messages
        4. LLM decides: call more tools or give final answer
        5. Repeat until no more tool calls or max_tool_rounds reached

        This solves the "sequential dependency" problem where the LLM
        needs to see the first tool's result before deciding to call
        a second tool (e.g. read file → then calculate).

        Args:
            messages: Full conversation messages (system + history + query).
            query: The user's original query.

        Returns:
            Tuple of (response_text, tokens_used, executed_tool_calls).
        """
        tools = []
        if hasattr(self.skills, "to_openai_tools"):
            tools = self.skills.to_openai_tools(self.config.skills)

        if not tools:
            response_text, tokens_used = await self._llm_chat(messages)
            return response_text, tokens_used, []

        max_rounds = getattr(self.config, "max_tool_rounds", 5)
        all_executed: list[ToolCall] = []
        total_tokens = 0
        final_content = ""

        work_messages = list(messages)

        for round_num in range(1, max_rounds + 1):
            result = await self._fc_call_llm(work_messages, tools, round_num, messages)
            if isinstance(result, tuple):
                response_text, tokens_used = result
                return response_text, tokens_used, all_executed
            if result is None:
                break

            content = result.get("content", "")
            raw_tool_calls = result.get("tool_calls", [])
            total_tokens += result.get("usage", {}).get("total_tokens", 0)

            if not raw_tool_calls:
                final_content = content
                logger.debug("FC round %d: LLM gave final answer (no more tools)", round_num)
                break

            work_messages = self._fc_append_assistant_msg(work_messages, content, raw_tool_calls)
            await self._fc_execute_and_feed(work_messages, raw_tool_calls, all_executed, round_num)

        response_text = self._fc_build_final_response(final_content, all_executed)
        return response_text, total_tokens, all_executed

    async def _fc_call_llm(
        self,
        work_messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        round_num: int,
        messages: list[dict[str, Any]],
    ):
        try:
            return await self.model_factory.chat_with_tools(
                provider=self.config.model_provider,
                model=self.config.model,
                messages=work_messages,
                tools=tools,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                tool_choice=(
                    getattr(self.config, "tool_choice", "auto") if round_num == 1 else "auto"
                ),
            )
        except Exception as e:
            logger.warning("Native FC round %d failed: %s", round_num, e)
            if round_num == 1:
                return await self._llm_chat(messages)
            return None

    @staticmethod
    def _fc_append_assistant_msg(
        work_messages: list[dict[str, Any]],
        content: str,
        raw_tool_calls: list,
    ) -> list[dict[str, Any]]:
        import uuid as _uuid

        assistant_msg: dict[str, Any] = {"role": "assistant", "content": content or None}
        assistant_msg["tool_calls"] = [
            {
                "id": tc.get("id", _uuid.uuid4().hex[:8]),
                "type": "function",
                "function": {
                    "name": tc.get("name", ""),
                    "arguments": json.dumps(tc.get("arguments", {}), ensure_ascii=False),
                },
            }
            for tc in raw_tool_calls
        ]
        work_messages.append(assistant_msg)
        return work_messages

    async def _fc_execute_and_feed(
        self,
        work_messages: list[dict[str, Any]],
        raw_tool_calls: list,
        all_executed: list[ToolCall],
        round_num: int,
    ) -> list[ToolCall]:
        import uuid as _uuid

        round_tool_calls: list[ToolCall] = []
        for tc in raw_tool_calls:
            tc_obj = ToolCall(
                id=tc.get("id", _uuid.uuid4().hex[:8]),
                name=tc.get("name", "").strip(),
                arguments=tc.get("arguments", {}),
            )
            round_tool_calls.append(tc_obj)

        executed = await self._execute_tool_calls(round_tool_calls)
        all_executed.extend(executed)

        for tc, raw in zip(executed, raw_tool_calls, strict=False):
            work_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": raw.get("id") or tc.id,
                    "content": tc.result if tc.result else f"Error: {tc.error or 'unknown'}",
                }
            )

        logger.info(
            "FC round %d: executed %d tools (%s)",
            round_num,
            len(executed),
            ", ".join(tc.name for tc in executed),
        )
        return executed

    @staticmethod
    def _fc_build_final_response(final_content: str, all_executed: list[ToolCall]) -> str:
        if final_content and not all_executed:
            return final_content
        if all_executed:
            parts = [final_content] if final_content else []
            for tc in all_executed:
                out = _format_tool_output(tc)
                if out:
                    parts.append(out)
            return "\n".join(parts) if parts else final_content or "(no response)"
        return final_content or "(no response)"

    # ── Internal: system prompt ────────────────────────────────────────────

    def _build_system_prompt(
        self,
        memories: list[Any],
        context: dict[str, Any] | None = None,
    ) -> str:
        """Assemble the system prompt from config, memories, and skills."""
        parts = [self.config.system_prompt]

        # Context
        if context:
            ctx_str = "\n".join(f"{k}: {v}" for k, v in context.items())
            parts.append(f"\n## Context\n{ctx_str}")

        # Relevant memories
        if memories:
            mem_lines = [f"- [{m.layer}] {m.content[:500]}" for m in memories[:8]]
            parts.append("\n## Relevant Memories\n" + "\n".join(mem_lines))

        # Available skills
        skills_list = self.skills.list() if self.skills else []
        if skills_list:
            skill_lines = []
            for s in skills_list:
                if s.state.value == "active":
                    skill_lines.append(f"- {s.name}: {s.description}")
            if skill_lines:
                parts.append(
                    "\n## Available Tools\n" + "\n".join(skill_lines),
                )

        # When native function calling is enabled, the LLM uses the tools API
        # parameter instead of text-based tool blocks — so we only include
        # text-based instructions when native FC is OFF.
        if not getattr(self.config, "use_native_fc", False):
            parts.append(
                "\n## Response Format\n"
                "To call a tool, use: ```tool\n<name>\\n<json_args>\n```\n"
                "You may call multiple tools in a single response by placing multiple ```tool blocks.\n"
                "When the user asks for multiple things, call ALL relevant tools simultaneously.\n"
                "Do NOT answer from memory if a tool can provide the answer — always use the tool.\n"
                "Important: use the exact parameter names shown in each tool description.\n"
                "\n## Examples\n"
                "User: calculate 2+3 and translate hello to Chinese\n"
                "Response:\n"
                '```tool\ncalculator\\n{"expr": "2+3"}```\n'
                '```tool\ntranslate\\n{"text": "hello", "target": "zh"}```\n'
                "\nUser: read data.csv and compute average\n"
                "Response:\n"
                '```tool\ndata_table\\n{"action": "read", "path": "data.csv"}```\n'
                '```tool\ncalculator\\n{"expr": "(100+200+150)/3"}```\n',
            )

        return "\n".join(parts)

    # ── Internal: LLM chat ─────────────────────────────────────────────────

    async def _llm_chat(
        self,
        messages: list[dict[str, Any]],
    ) -> tuple[str, int]:
        """Send messages to the LLM and return (response_text, tokens_used).

        Falls back to a simple error message if the LLM call fails.
        """
        try:
            if self._guard_llm:
                result, ok = await self._guard_llm.call(
                    self.model_factory.chat,
                    provider=self.config.model_provider,
                    model=self.config.model,
                    messages=messages,
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                )
                if not ok or result is None:
                    raise RuntimeError("LLM subsystem degraded or down")
                response = result
            else:
                response = await self.model_factory.chat(
                    provider=self.config.model_provider,
                    model=self.config.model,
                    messages=messages,
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                )
            usage = self.model_factory.last_usage
            tokens_used = usage.get("total_tokens", 0)
            return response, tokens_used
        except Exception as e:
            logger.error("LLM call failed: %s", e)
            raise

    async def _llm_chat_stream(
        self,
        messages: list[dict[str, Any]],
    ) -> AsyncGenerator[str, None]:
        """Stream LLM response, yielding chunks as they arrive.

        Token usage is captured automatically by ModelFactory from the
        final SSE chunk and stored in ``model_factory.last_usage``.
        """
        try:
            async for chunk in self.model_factory.chat_stream(
                provider=self.config.model_provider,
                model=self.config.model,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            ):
                yield chunk
        except Exception as e:
            logger.error("LLM stream failed: %s", e)
            yield f"\n[Error: {e}]"

    # ── Internal: tool call parsing ────────────────────────────────────────

    def _parse_tool_calls(self, response_text: str) -> list[ToolCall]:
        """Parse tool call blocks from LLM response.

        Supports both multi-line and single-line tool blocks::

            ```tool
            skill_name
            {"arg1": "val1"}
            ```

            ```tool skill_name {"arg1": "val1"}```

            ```tool skill_name {"arg1": "val1"}```tool skill2 {"arg2": "val2"}```
        """
        import re as _re

        tool_calls: list[ToolCall] = []

        # Regex: match ```tool ... ``` blocks (non-greedy)
        # Captures everything between ```tool and the next ```
        pattern = _re.compile(r"```tool\s+(.+?)```", _re.DOTALL)

        for match in pattern.finditer(response_text):
            block = match.group(1).strip()
            if not block:
                continue

            # The block is either:
            # "skill_name\n{json}" (multi-line)
            # "skill_name {json}" (single-line)
            # "skill_name {json}" with extra args on next line

            lines = block.strip().split("\n")
            first_line = lines[0].strip()

            # Try to split first line into name + json
            # Look for the first { which starts the JSON args
            brace_idx = first_line.find("{")
            if brace_idx > 0:
                name = first_line[:brace_idx].strip()
                args_str = first_line[brace_idx:].strip()
                # Check if there's more JSON on subsequent lines
                if len(lines) > 1:
                    remaining = "\n".join(lines[1:]).strip()
                    if remaining:
                        args_str += "\n" + remaining
            elif brace_idx == 0:
                # Starts with { — name might be missing
                name = ""
                args_str = first_line
            else:
                # No JSON on first line — name only, args on next lines
                name = first_line
                args_str = "\n".join(lines[1:]).strip() if len(lines) > 1 else ""

            if not name:
                continue

            try:
                args = json.loads(args_str) if args_str else {}
            except json.JSONDecodeError:
                args = {"raw": args_str}

            tool_calls.append(
                ToolCall(
                    id=uuid.uuid4().hex[:8],
                    name=name,
                    arguments=args,
                ),
            )

        return tool_calls

    def _publish_event(self, event_type: str, data: dict[str, Any]) -> None:
        """Publish an event through the event bus."""
        if self.event_bus:
            try:
                self.event_bus.publish(
                    Event(type=event_type, data=data, source=f"agent:{self.config.id}"),
                )
            except Exception as _exc:
                logger.exception("Failed to publish event %s", event_type)


# ── AgentSession (B14 能力与状态分离) ──────────────────────────────────────


@dataclass
class AgentSession:
    """私有会话状态（B14 能力与状态分离）。

    借鉴 AI Agent 框架设计的 Agent/AgentSession 分离：
    Agent 是无状态推理句柄（可跨会话复用），AgentSession 持有私有状态。

    Usage::

        agent = UnifiedAgent(...)
        session = agent.create_session()
        result = await agent.run_with_session(session, "hello")
    """

    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    history: list[Message] = field(default_factory=list)
    running: bool = False
    last_result: AgentResult | None = None
    ledger: RunLedger | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def reset(self) -> None:
        """Clear session state for a fresh start."""
        self.history.clear()
        self.running = False
        self.last_result = None

    @property
    def is_running(self) -> bool:
        """返回当前会话是否正在运行。"""
        return self.running
