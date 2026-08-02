"""Global Workspace facade: wires selector, hub, scheduler, specialists and memory."""

from __future__ import annotations

import time
import uuid
from typing import Any

from gleanchwah.gwt.attention import AttentionSelector
from gleanchwah.gwt.hub import GlobalBroadcastHub
from gleanchwah.gwt.models import (
    CognitiveCycle,
    ContentType,
    GlobalWorkspaceState,
    SpecialistResult,
    WorkspaceContent,
)
from gleanchwah.gwt.scheduler import CycleScheduler
from gleanchwah.gwt.specialist import (
    CodeSpecialist,
    DocSpecialist,
    PlannerSpecialist,
    ReviewSpecialist,
    Specialist,
)


class GlobalWorkspace:
    """Conscious-like reasoning loop for GleanChwah."""

    def __init__(
        self,
        workspace_id: str | None = None,
        memory: Any | None = None,
        codegraph_queries: Any | None = None,
        cycle_period_ms: float = 150.0,
        max_cycles: int = 5,
    ) -> None:
        self.workspace_id = workspace_id or str(uuid.uuid4())[:8]
        self.memory = memory
        self.codegraph_queries = codegraph_queries
        self.selector = AttentionSelector()
        self.hub = GlobalBroadcastHub(memory=memory)
        self.scheduler = CycleScheduler(
            selector=self.selector,
            hub=self.hub,
            specialists=self._default_specialists(),
            cycle_period_ms=cycle_period_ms,
            max_cycles=max_cycles,
        )
        self.state = GlobalWorkspaceState(
            workspace_id=self.workspace_id,
            created_at=time.time(),
            updated_at=time.time(),
        )

    def _default_specialists(self) -> list[Specialist]:
        return [
            CodeSpecialist(codegraph_queries=self.codegraph_queries),
            DocSpecialist(),
            PlannerSpecialist(),
            ReviewSpecialist(),
        ]

    async def think(
        self,
        query: str,
        context: dict[str, Any] | None = None,
    ) -> list[CognitiveCycle]:
        """Run the global workspace on a user query and return all cycles."""
        content = WorkspaceContent(
            content_type=ContentType.USER_QUERY,
            source="user",
            payload={"query": query, "text": query},
            salience=0.9,
        )
        self.state.contents.append(content)
        self.selector.boost(self.state.contents, query)

        cycles = await self.scheduler.run([content], context=context)
        self.state.cycles.extend(cycles)
        self.state.updated_at = time.time()
        self._persist_state()
        return cycles

    async def run_cycle(
        self,
        contents: list[WorkspaceContent],
        context: dict[str, Any] | None = None,
    ) -> CognitiveCycle:
        """Run a single explicit cycle."""
        cycle = await self.scheduler.run_once(contents, context=context)
        self.state.cycles.append(cycle)
        self.state.updated_at = time.time()
        self._persist_state()
        return cycle

    def add_content(self, content: WorkspaceContent) -> None:
        self.state.contents.append(content)
        self.state.updated_at = time.time()

    def snapshot(self) -> GlobalWorkspaceState:
        return self.state

    def last_result(self) -> SpecialistResult | None:
        if not self.state.cycles:
            return None
        last_cycle = self.state.cycles[-1]
        if not last_cycle.results:
            return None
        return max(last_cycle.results, key=lambda r: r.confidence)

    def reset(self) -> None:
        self.scheduler.reset()
        self.hub.clear()
        self.state = GlobalWorkspaceState(
            workspace_id=self.workspace_id,
            created_at=time.time(),
            updated_at=time.time(),
        )

    def _persist_state(self) -> None:
        if self.memory is None:
            return
        try:
            store = getattr(self.memory, "store", None)
            if callable(store):
                store(
                    layer="l1",
                    key=f"gwt_state:{self.workspace_id}",
                    value=self.state.to_dict(),
                )
        except Exception as _exc:  # noqa: BLE001
            pass

    @classmethod
    def from_state(
        cls,
        state: GlobalWorkspaceState,
        memory: Any | None = None,
        codegraph_queries: Any | None = None,
    ) -> GlobalWorkspace:
        instance = cls(
            workspace_id=state.workspace_id,
            memory=memory,
            codegraph_queries=codegraph_queries,
        )
        instance.state = state
        return instance
