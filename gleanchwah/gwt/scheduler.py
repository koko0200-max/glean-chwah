"""Cyclic scheduler for the GWT cognitive loop.

One cycle ~= 100–200 ms: perception -> attention competition -> broadcast ->
specialist execution -> convergence.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from gleanchwah.gwt.models import CognitiveCycle, WorkspaceContent
from gleanchwah.gwt.specialist import Specialist


class CycleScheduler:
    """Drives cognitive cycles on a configurable cadence."""

    def __init__(
        self,
        selector: Any,
        hub: Any,
        specialists: list[Specialist] | None = None,
        cycle_period_ms: float = 150.0,
        max_cycles: int = 5,
    ) -> None:
        self.selector = selector
        self.hub = hub
        self.specialists = list(specialists or [])
        self.cycle_period_ms = max(50.0, cycle_period_ms)
        self.max_cycles = max(1, max_cycles)
        self._running = False
        self._cycles: list[CognitiveCycle] = []

    def add_specialist(self, specialist: Specialist) -> None:
        self.specialists.append(specialist)

    async def run_once(
        self,
        contents: list[WorkspaceContent],
        context: dict[str, Any] | None = None,
    ) -> CognitiveCycle:
        """Execute a single cognitive cycle."""
        started = time.perf_counter()
        cycle_id = str(uuid.uuid4())[:8]
        context = context or {}

        selected, active = self.selector.select(contents, self.specialists)
        active_ids = [s.specialist_id for s in active]
        summary = self.hub.broadcast(cycle_id, selected, active_ids)

        results = []
        if active:
            tasks = [
                asyncio.create_task(self._run_specialist(s, selected, context)) for s in active
            ]
            done, pending = await asyncio.wait(tasks, timeout=self.cycle_period_ms / 1000)
            for task in pending:
                task.cancel()
            for task in done:
                try:
                    results.append(task.result())
                except Exception as exc:  # noqa: BLE001
                    results.append(
                        {
                            "specialist_id": "unknown",
                            "specialist_name": "Unknown",
                            "confidence": 0.0,
                            "output": {"error": str(exc)},
                            "latency_ms": 0.0,
                        }
                    )

        duration_ms = (time.perf_counter() - started) * 1000
        cycle = CognitiveCycle(
            cycle_id=cycle_id,
            started_at=time.time(),
            duration_ms=duration_ms,
            selected_content=selected,
            active_specialists=active_ids,
            results=results,
            broadcast_summary=summary,
        )
        self._cycles.append(cycle)
        return cycle

    async def _run_specialist(
        self,
        specialist: Specialist,
        content: list[WorkspaceContent],
        context: dict[str, Any],
    ) -> Any:
        return await specialist.process(content, context)

    async def run(
        self,
        contents: list[WorkspaceContent],
        context: dict[str, Any] | None = None,
    ) -> list[CognitiveCycle]:
        """Run multiple cycles until max_cycles or convergence."""
        self._running = True
        context = context or {}
        outputs: list[CognitiveCycle] = []
        for _ in range(self.max_cycles):
            if not self._running:
                break
            cycle = await self.run_once(contents, context)
            outputs.append(cycle)
            if self._converged(cycle):
                break
            await asyncio.sleep(self.cycle_period_ms / 1000)
        self._running = False
        return outputs

    def stop(self) -> None:
        self._running = False

    @property
    def cycles(self) -> list[CognitiveCycle]:
        return list(self._cycles)

    def _converged(self, cycle: CognitiveCycle) -> bool:
        """Heuristic convergence: no specialists activated or very low confidence."""
        if not cycle.active_specialists:
            return True
        confidences = [r.confidence for r in cycle.results]
        return bool(confidences and max(confidences) < 0.2)

    def reset(self) -> None:
        self._cycles.clear()
        self._running = False
