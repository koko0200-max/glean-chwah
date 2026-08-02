"""OrchestratorAgent — multi-agent orchestration engine.

Provides task routing, handoff protocol, delegation, and parallel
execution across a fleet of specialized agents.

Architecture::

    OrchestratorAgent
        ├── Task Router      — match tasks to agent capabilities
        ├── Handoff Protocol — pass context + control between agents
        ├── Delegation       — assign sub-tasks to sub-agents
        └── Parallel Runner  — execute independent sub-tasks in parallel

Typical usage::

    orch = OrchestratorAgent(
        agents=agent_manager,
        skill_registry=skill_system,
        model_factory=model_factory,
        memory=memory,
        event_bus=event_bus,
    )
    result = await orch.execute("Analyze Q2 sales and generate a report")
    # → orchestrator routes to sales-analyst agent → hands off to report-writer
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


# ── Data Models (extracted to orchestrator_types.py for clarity) ───────
from gleanchwah.core.orchestrator_types import (  # noqa: E402
    DEFAULT_CAPABILITIES,
    AgentCapability,
    HandoffReason,
    HandoffResult,
    OrchestrationResult,
    Task,
    TaskGraph,
    TaskStatus,
)

# ── OrchestratorAgent ───────────────────────────────────────────────────


class OrchestratorAgent:
    """Multi-agent orchestration engine.

    Features:

    - **Task Routing**: Routes incoming queries to the best-suited agent
      based on keyword matching and agent capability declarations.
    - **Agent Handoff**: When an agent determines it can't complete a task,
      it hands off context + control to another agent.
    - **Task Decomposition**: Breaks complex multi-step queries into
      sub-tasks that can be delegated to different agents.
    - **Parallel Execution**: Runs independent sub-tasks concurrently
      to reduce latency.
    - **Task Graph**: Builds a DAG of sub-tasks so you can trace how
      a complex result was assembled.
    """

    def __init__(
        self,
        agents: Any,  # AgentManager
        skill_registry: Any,  # SkillSystem
        model_factory: Any,  # ModelFactory
        memory: Any,  # UnifiedMemory
        event_bus: Any,  # EventBus
        capabilities: list[AgentCapability] | None = None,
        learning_loop: Any = None,
    ) -> None:
        self._agents = agents
        self._skills = skill_registry
        self._model_factory = model_factory
        self._memory = memory
        self._event_bus = event_bus
        self._learning_loop = learning_loop

        # Load capabilities from registered agents + defaults
        self._capabilities: dict[str, AgentCapability] = {}

        # Embedding cache for semantic routing
        # Maps agent_id → embedding vector (list[float])
        self._cap_embeddings: dict[str, list[float]] = {}
        self._embeddings_dirty: bool = True

        self._load_capabilities(capabilities)

    def _load_capabilities(self, overrides: list[AgentCapability] | None = None) -> None:
        """Load capabilities from agent manager + defaults + overrides."""
        # Start with defaults
        for cap in DEFAULT_CAPABILITIES.values():
            self._capabilities[cap.agent_id] = cap

        # Override with registered agents
        for agent in self._agents.list():
            self._capabilities[agent.id] = AgentCapability(
                agent_id=agent.id,
                name=agent.name,
                description=agent.system_prompt[:200],
                keywords=agent.system_prompt.lower().split()[:20],
                skills=agent.skills,
                priority=5,
            )

        # Apply explicit overrides
        if overrides:
            for cap in overrides:
                self._capabilities[cap.agent_id] = cap

        logger.debug("Loaded %d agent capabilities", len(self._capabilities))

    # ── Main entry point ──────────────────────────────────────────────

    async def execute(
        self,
        query: str,
        context: dict[str, Any] | None = None,
        from_agent_id: str | None = None,
    ) -> OrchestrationResult:
        """Execute a query through the orchestration pipeline.

        The flow is:

        1. **Route** — determine best agent for this query.
        2. **Decompose** — if complex, split into sub-tasks.
        3. **Execute** — run tasks (optionally in parallel).
        4. **Assemble** — merge results into a final response.
        5. **Return** — orchestration result with full trace.

        Args:
            query: The user's input string.
            context: Optional extra context dict.
            from_agent_id: If this is a handoff, which agent initiated it.

        Returns:
            An ``OrchestrationResult`` with the final response and
            full task trace.
        """
        start_time = time.monotonic()

        # 1. Route (try semantic routing first, fall back to keyword)
        target_agent_id = await self._route_async(query)
        logger.info("Routed query to agent '%s': %.60s…", target_agent_id, query)

        # Check if handoff happened
        handoffs: list[HandoffResult] = []
        if from_agent_id and from_agent_id != target_agent_id:
            handoffs.append(
                HandoffResult(
                    from_agent=from_agent_id,
                    to_agent=target_agent_id,
                    reason=HandoffReason.capability,
                    task_id=uuid.uuid4().hex[:8],
                    context=context or {},
                    message=f"'{from_agent_id}' handed off to '{target_agent_id}'",
                )
            )

        # 2. Decompose (check if complex)
        task_graph = await self._decompose(query, target_agent_id, context)

        if task_graph and len(task_graph.nodes) > 1:
            # Complex workflow → parallel execution
            result = await self._execute_task_graph(task_graph, handoffs)

        else:
            # Simple → single agent execution
            task = Task(
                id=uuid.uuid4().hex[:8],
                agent_id=target_agent_id,
                query=query,
                context=context or {},
            )
            result_text, error = await self._run_agent_task(task)
            task.status = TaskStatus.completed if error is None else TaskStatus.failed
            task.result = result_text
            task.error = error
            task.completed_at = datetime.now()

            result = OrchestrationResult(
                response=result_text or f"Error: {error}",
                tasks=[task],
                handoffs=handoffs,
                duration_ms=(time.monotonic() - start_time) * 1000,
                parallel_count=0,
            )

        result.duration_ms = (time.monotonic() - start_time) * 1000
        return result

    # ── Task Routing ──────────────────────────────────────────────────

    # ── Backward-compat aliases (deprecated, use route/route_async) ─────────
    def _route(self, query: str) -> str:
        """Deprecated alias for route()."""
        return self.route(query)

    async def _route_async(self, query: str) -> str:
        """Deprecated alias for route_async()."""
        return await self.route_async(query)

    async def get_agent_for_query(self, query: str) -> str:
        """Public wrapper around route() for external callers."""
        return self.route(query)

    def route(self, query: str) -> str:
        """Route a query to the best-suited agent.

        Uses a **hybrid scoring** strategy:

        1. **Keyword score** (always computed):
           - +2 per keyword match in query (case-insensitive)
           - +1 per matching skill name
        2. **Semantic score** (when embeddings are available):
           - Cosine similarity between query embedding and capability embedding
           - Scaled by 3.0 to be competitive with keyword scores
        3. **Final score** = keyword_score + semantic_score + priority

        The semantic component uses ``model_factory.embed()`` to compute
        embeddings.  If the model factory or embedding provider is
        unavailable, routing falls back to keyword-only matching.

        Returns the agent_id with the highest score.
        """
        q_lower = query.lower()

        # ── Phase 1: Keyword scoring (always runs) ──
        keyword_scores: dict[str, float] = {}
        for agent_id, cap in self._capabilities.items():
            score = float(cap.priority)
            for kw in cap.keywords:
                if kw.lower() in q_lower:
                    score += 2.0
            for sk in cap.skills:
                if sk.lower().replace("-", " ") in q_lower:
                    score += 1.0
            keyword_scores[agent_id] = score

        # ── Phase 2: Try semantic routing ──
        semantic_scores: dict[str, float] = {}
        try:
            semantic_scores = self._semantic_scores(query)
        except Exception as _exc:
            logger.debug("Semantic routing unavailable, using keyword-only")

        # ── Phase 3: Merge scores ──
        best_score = -1.0
        best_agent = "general"
        for agent_id in self._capabilities:
            total = keyword_scores.get(agent_id, 0.0) + semantic_scores.get(agent_id, 0.0)
            if total > best_score:
                best_score = total
                best_agent = agent_id

        logger.debug(
            "Route '%s' → '%s' (score=%.2f, kw=%.1f, sem=%.1f, candidates=%d)",
            q_lower[:40],
            best_agent,
            best_score,
            keyword_scores.get(best_agent, 0.0),
            semantic_scores.get(best_agent, 0.0),
            len(self._capabilities),
        )
        return best_agent

    # ── Semantic Routing Helpers ─────────────────────────────────────

    def _ensure_cap_embeddings(self) -> None:
        """Build or refresh the capability embedding cache.

        Each capability is embedded as a concatenation of its name,
        description, keywords, and skills.  The cache is invalidated
        whenever capabilities are registered or removed.
        """
        if not self._embeddings_dirty and self._cap_embeddings:
            return
        if not self._model_factory or not self._capabilities:
            return
        resolved = self._resolve_embed_provider()
        if resolved is None:
            return
        provider, embed_model = resolved
        texts, agent_ids = self._build_cap_texts()
        self._compute_embeddings(provider, embed_model, texts, agent_ids)

    def _resolve_embed_provider(self) -> tuple[str, str] | None:
        provider = getattr(self._model_factory, "_embed_provider", None) or "deepseek"
        embed_model = "text-embedding-3-small" if provider == "openai" else "text-embedding"
        if not self._model_factory.is_available(provider):
            if self._model_factory.is_available("openai"):
                provider = "openai"
                embed_model = "text-embedding-3-small"
            else:
                return None
        return provider, embed_model

    def _build_cap_texts(self) -> tuple[list[str], list[str]]:
        texts: list[str] = []
        agent_ids: list[str] = []
        for agent_id, cap in self._capabilities.items():
            text_parts = [cap.name, cap.description]
            if cap.keywords:
                text_parts.append("Keywords: " + ", ".join(cap.keywords))
            if cap.skills:
                text_parts.append("Skills: " + ", ".join(cap.skills))
            texts.append(" ".join(text_parts))
            agent_ids.append(agent_id)
        return texts, agent_ids

    def _compute_embeddings(
        self, provider: str, embed_model: str, texts: list[str], agent_ids: list[str]
    ) -> None:
        try:
            import asyncio

            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None

            if loop and loop.is_running():
                logger.debug("Cannot compute embeddings synchronously in running loop; skipping")
                return

            embeddings = asyncio.run(self._model_factory.embed(provider, embed_model, texts))
            for aid, emb in zip(agent_ids, embeddings, strict=False):
                self._cap_embeddings[aid] = emb
            self._embeddings_dirty = False
            logger.debug("Computed embeddings for %d capabilities", len(self._cap_embeddings))

        except Exception as _exc:
            logger.debug("Failed to compute capability embeddings", exc_info=True)

    def _semantic_scores(self, query: str) -> dict[str, float]:
        """Compute cosine similarity between query and each capability.

        Returns a dict mapping agent_id → similarity score (0.0–3.0 scale).
        Returns empty dict if embeddings are unavailable.
        """
        self._ensure_cap_embeddings()
        if not self._cap_embeddings:
            return {}

        # Embed the query
        provider = getattr(self._model_factory, "_embed_provider", None) or "deepseek"
        embed_model = "text-embedding-3-small" if provider == "openai" else "text-embedding"
        if not self._model_factory.is_available(provider):
            if self._model_factory.is_available("openai"):
                provider = "openai"
                embed_model = "text-embedding-3-small"
            else:
                return {}

        import asyncio

        try:
            asyncio.get_running_loop()
            # In a running loop — can't embed synchronously
            return {}
        except RuntimeError:
            pass

        try:
            query_emb = asyncio.run(self._model_factory.embed(provider, embed_model, [query]))[0]
        except Exception as _exc:
            logger.debug("Failed to embed query for semantic routing", exc_info=True)
            return {}

        scores: dict[str, float] = {}
        for agent_id, cap_emb in self._cap_embeddings.items():
            sim = _cosine_similarity(query_emb, cap_emb)
            # Scale to be competitive with keyword scores (0.0–3.0 range)
            scores[agent_id] = sim * 3.0

        return scores

    async def route_async(self, query: str) -> str:
        """Async version of route that can compute embeddings in-flight.

        When called from an async context, this method will compute
        query embeddings asynchronously for better routing accuracy.
        Falls back to the synchronous route() if embeddings are unavailable.
        """
        # First try with cached embeddings (fast path)
        best = self.route(query)

        # If we have cached embeddings but couldn't embed the query
        # (because we were in a running loop), try async embedding
        if self._cap_embeddings and self._model_factory:
            provider = getattr(self._model_factory, "_embed_provider", None) or "deepseek"
            embed_model = "text-embedding-3-small" if provider == "openai" else "text-embedding"
            if self._model_factory.is_available(provider):
                try:
                    query_emb = await self._model_factory.embed(provider, embed_model, [query])
                    semantic_scores: dict[str, float] = {}
                    for agent_id, cap_emb in self._cap_embeddings.items():
                        sim = _cosine_similarity(query_emb[0], cap_emb)
                        semantic_scores[agent_id] = sim * 3.0

                    # Re-score with fresh semantic data
                    q_lower = query.lower()
                    best_score = -1.0
                    for agent_id, cap in self._capabilities.items():
                        kw = float(cap.priority)
                        for k in cap.keywords:
                            if k.lower() in q_lower:
                                kw += 2.0
                        for sk in cap.skills:
                            if sk.lower().replace("-", " ") in q_lower:
                                kw += 1.0
                        total = kw + semantic_scores.get(agent_id, 0.0)
                        if total > best_score:
                            best_score = total
                            best = agent_id

                    logger.debug(
                        "Async route '%s' → '%s' (sem scores: %s)",
                        q_lower[:40],
                        best,
                        {k: round(v, 2) for k, v in semantic_scores.items()},
                    )
                except Exception as _exc:
                    logger.debug("Async embedding failed, keeping keyword-based route")

        return best

    def register_capability(self, cap: AgentCapability) -> None:
        """Register a new agent capability for routing."""
        self._capabilities[cap.agent_id] = cap
        self._embeddings_dirty = True  # invalidate embedding cache
        logger.debug("Registered capability for agent '%s'", cap.agent_id)

    def remove_capability(self, agent_id: str) -> None:
        """Remove a registered capability."""
        self._capabilities.pop(agent_id, None)
        self._cap_embeddings.pop(agent_id, None)
        logger.debug("Removed capability for agent '%s'", agent_id)

    # ── Task Decomposition ────────────────────────────────────────────

    async def _decompose(
        self,
        query: str,
        primary_agent: str,
        context: dict[str, Any] | None = None,
    ) -> TaskGraph:
        """Decide whether to decompose a query into sub-tasks.

        Uses LLM to analyze the query. If it's a multi-step workflow,
        returns a TaskGraph. Otherwise returns a single-node graph.

        The decomposition prompt considers:
        - Number of distinct actions needed
        - Whether different expertise areas are required
        - Dependencies between steps
        """
        # Simple queries (short, single intent) — skip decomposition
        word_count = len(query.split())
        if word_count < 8:
            graph = TaskGraph(root_id=uuid.uuid4().hex[:8])
            task = Task(
                id=graph.root_id,
                agent_id=primary_agent,
                query=query,
                context=context or {},
            )
            graph.add_task(task)
            return graph

        # For longer queries, try LLM decomposition
        # (fall back to single-agent if LLM not available or parse fails)
        try:
            return await self._llm_decompose(query, primary_agent, context)
        except Exception as _exc:
            logger.exception("LLM decomposition failed, using single agent")
            graph = TaskGraph(root_id=uuid.uuid4().hex[:8])
            task = Task(
                id=graph.root_id,
                agent_id=primary_agent,
                query=query,
                context=context or {},
            )
            graph.add_task(task)
            return graph

    def _build_decomposition_prompt(self, query: str, primary_agent: str) -> str:
        """Build the LLM prompt for task decomposition."""
        agent_list = "\n".join(
            f"  - {aid}: {cap.description[:100]}" for aid, cap in self._capabilities.items()
        )
        return f"""Analyze this user query and decompose it into sub-tasks.
Each sub-task should be handled by the most suitable agent.

Available agents:
{agent_list}

Query: {query}

Return a JSON array of sub-tasks:
[
  {{
    "step": 1,
    "agent_id": "agent-id",
    "query": "specific query for this step",
    "depends_on": []  # step numbers this step depends on
  }}
]

If the query is simple enough for a single agent, return:
[{{"step": 1, "agent_id": "{primary_agent}", "query": "{query}", "depends_on": []}}]
"""

    def _build_task_graph(
        self,
        tasks_data: list[dict[str, Any]],
        primary_agent: str,
        query: str,
        context: dict[str, Any] | None,
    ) -> TaskGraph:
        """Build a TaskGraph from parsed decomposition data."""
        step_map: dict[int, str] = {}
        graph = TaskGraph(root_id=uuid.uuid4().hex[:8])
        for item in tasks_data:
            task_id = uuid.uuid4().hex[:8]
            step = item.get("step", 1)
            step_map[step] = task_id
            parent_id = None
            for dep in item.get("depends_on", []):
                parent_id = step_map.get(dep)
            task = Task(
                id=task_id,
                agent_id=item.get("agent_id", primary_agent),
                query=item.get("query", query),
                context=context or {},
            )
            graph.add_task(task, parent_id=parent_id)
        return graph

    async def _llm_decompose(
        self,
        query: str,
        primary_agent: str,
        context: dict[str, Any] | None = None,
    ) -> TaskGraph:
        """Use LLM to decompose a multi-step query into sub-tasks."""
        prompt = self._build_decomposition_prompt(query, primary_agent)

        try:
            from gleanchwah.config import _env_get, load_config

            _cfg = load_config()
            _model = _cfg.get("llm", {}).get("model") or _env_get(
                "GLEANCHWAH_LLM_MODEL", "deepseek-chat"
            )
            response = await self._model_factory.chat(
                provider="deepseek",
                model=_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a task decomposition engine. Return ONLY valid JSON.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=2048,
            )
            tasks_data = self._parse_task_json(response)
            if not tasks_data:
                raise ValueError("Empty task list")
            graph = self._build_task_graph(tasks_data, primary_agent, query, context)
            logger.debug("Decomposed into %d sub-tasks", len(graph.nodes))
            return graph

        except Exception as _exc:
            logger.exception("LLM decomposition failed")
            raise

    @staticmethod
    def _parse_task_json(raw: str) -> list[dict[str, Any]]:
        """Parse JSON array from LLM response, handling markdown fences."""
        text = raw.strip()
        if text.startswith("```"):
            start = text.find("\n") + 1
            end = text.rfind("```")
            if end > start:
                text = text[start:end].strip()
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return data
            return []
        except (json.JSONDecodeError, TypeError):
            return []

    # ── Task Graph Execution ──────────────────────────────────────────

    async def _execute_task_graph(
        self,
        graph: TaskGraph,
        handoffs: list[HandoffResult],
    ) -> OrchestrationResult:
        """Execute a task graph with dependency-aware parallel scheduling.

        Walks the DAG level by level: tasks with all dependencies met
        are executed in parallel.
        """
        start_time = time.monotonic()
        completed: set[str] = set()
        total_tokens = 0

        # Build dependency map
        dependents: dict[str, list[str]] = {nid: [] for nid in graph.nodes}
        for parent, child in graph.edges:
            if child in dependents:
                dependents[child].append(parent)

        # Execute while there are pending tasks
        remaining = set(graph.nodes.keys())

        while remaining:
            # Find tasks whose dependencies are all met
            ready = [nid for nid in remaining if all(dep in completed for dep in dependents[nid])]

            if not ready:
                logger.error("Deadlock in task graph — remaining: %s", remaining)
                break

            # Execute ready tasks in parallel
            tasks_to_run = [graph.nodes[nid] for nid in ready]
            logger.debug("Executing %d tasks in parallel", len(tasks_to_run))

            results = await asyncio.gather(
                *[self._run_agent_task(t) for t in tasks_to_run],
                return_exceptions=True,
            )

            for task, result in zip(tasks_to_run, results, strict=False):
                if isinstance(result, Exception):
                    task.status = TaskStatus.failed
                    task.error = str(result)
                    logger.error("Task %s failed: %s", task.id, result)
                else:
                    result_text, error = result
                    task.result = result_text
                    task.status = TaskStatus.completed if error is None else TaskStatus.failed
                    task.error = error
                    task.completed_at = datetime.now()
                    total_tokens += task.tokens_used

                completed.add(task.id)
                remaining.discard(task.id)

        # Assemble final response
        final_tasks = [graph.nodes[nid] for nid in graph.nodes]
        response = self._assemble_response(final_tasks)

        parallel_count = sum(1 for t in final_tasks if t.status == TaskStatus.completed)

        return OrchestrationResult(
            response=response,
            tasks=final_tasks,
            task_graph=graph,
            handoffs=handoffs,
            total_tokens=total_tokens,
            duration_ms=(time.monotonic() - start_time) * 1000,
            parallel_count=parallel_count,
        )

    # ── Single Agent Task Execution ───────────────────────────────────

    async def _run_agent_task(
        self,
        task: Task,
    ) -> tuple[str | None, str | None]:
        """Run a single task against its designated agent.

        Returns (result_text, error).
        """
        task.status = TaskStatus.running

        try:
            agent_config = self._agents.get(task.agent_id)
            if not agent_config:
                error_msg = f"Agent '{task.agent_id}' not found"
                logger.error(error_msg)
                return None, error_msg

            # Build context from task context + parent chain
            sys_context = {
                "task_id": task.id,
                "parent_task": task.parent_task_id,
                "handoff_chain": task.handoff_chain,
                **task.context,
            }

            # Execute via the agent
            result = await self._run_agent(agent_config, task.query, sys_context)

            task.tokens_used = getattr(result, "tokens_used", 0) or 0
            return result.response if hasattr(result, "response") else str(result), None

        except Exception as e:
            logger.exception("Task %s failed", task.id)
            return None, str(e)

    async def _run_agent(self, agent_config: Any, query: str, context: dict[str, Any]) -> Any:
        """Execute with the UnifiedAgent, importing lazily to avoid cycles."""
        from gleanchwah.core.agent import UnifiedAgent

        agent = UnifiedAgent(
            config=agent_config,
            model_factory=self._model_factory,
            memory=self._memory,
            skills=self._skills,
            event_bus=self._event_bus,
            learning_loop=self._learning_loop,
        )

        return await agent.run(query, context=context)

    # ── Response Assembly ─────────────────────────────────────────────

    def _assemble_response(self, tasks: list[Task]) -> str:
        """Merge multiple task results into a coherent response."""
        completed_tasks = [t for t in tasks if t.status == TaskStatus.completed]
        failed_tasks = [t for t in tasks if t.status == TaskStatus.failed]

        if not completed_tasks:
            if failed_tasks:
                errors = "; ".join(t.error or "unknown" for t in failed_tasks)
                return f"All sub-tasks failed: {errors}"
            return "No tasks were executed."

        if len(completed_tasks) == 1:
            return completed_tasks[0].result or "(empty result)"

        # Multi-task assembly
        parts = []
        for i, task in enumerate(completed_tasks, 1):
            agent_name = task.agent_id
            result_text = (task.result or "").strip()
            parts.append(f"## 步骤 {i} ({agent_name})\n{result_text}")

        if failed_tasks:
            parts.append("## 失败的步骤")
            for t in failed_tasks:
                parts.append(f"- {t.agent_id}: {t.error}")

        return "\n\n---\n\n".join(parts)

    # ── Handoff API ──────────────────────────────────────────────────

    async def handoff(
        self,
        from_agent: str,
        to_agent: str,
        query: str,
        context: dict[str, Any] | None = None,
        reason: HandoffReason = HandoffReason.capability,
    ) -> HandoffResult:
        """Programmatic handoff from one agent to another.

        The orchestrator routes the query to *to_agent* and records
        the handoff in the result trace.
        """
        result = await self.execute(
            query=query,
            context=context,
            from_agent_id=from_agent,
        )

        handoff = HandoffResult(
            from_agent=from_agent,
            to_agent=to_agent,
            reason=reason,
            task_id=uuid.uuid4().hex[:8],
            context=context or {},
            success=all(t.status == TaskStatus.completed for t in result.tasks),
            message=result.response[:200],
        )

        logger.info(
            "Handoff %s → %s: %s",
            from_agent,
            to_agent,
            "success" if handoff.success else "failed",
        )
        return handoff


# ── Helpers ────────────────────────────────────────────────────────────


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two vectors.

    Returns a value in [0.0, 1.0] for non-negative embedding spaces,
    or [-1.0, 1.0] in general.  Clamped to [0.0, 1.0] for routing.
    """
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    sim = dot / (norm_a * norm_b)
    return max(0.0, min(1.0, sim))


# ── Shared blackboard for multi-agent communication ─────────────────────


class _SharedBlackboard:
    """Lightweight shared state store for inter-agent communication."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    def put(self, key: str, value: Any) -> None:
        """写入一个键值对到共享黑板。"""
        self._data[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """从共享黑板读取键值，不存在时返回默认值。"""
        return self._data.get(key, default)

    def has(self, key: str) -> bool:
        """判断共享黑板中是否存在指定键。"""
        return key in self._data

    def clear(self) -> None:
        """清空共享黑板中的所有数据。"""
        self._data.clear()


_shared_blackboard = _SharedBlackboard()
