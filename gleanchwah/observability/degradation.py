"""Graceful degradation — keep serving even when subsystems fail.

Every component that can fail independently is wrapped with a
``DegradationGuard`` that records its health state without
crashing the entire agent pipeline.

Usage::

    from gleanchwah.observability.degradation import DegradationGuard, HealthState

    guard = DegradationGuard("memory", timeout_s=5)
    result = await guard.call(memory.search, query="hello")
    if not guard.healthy:
        logger.warning("Memory degraded — using empty context")
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class HealthState(StrEnum):
    """Degradation state for a subsystem."""

    HEALTHY = "healthy"  # fully operational
    DEGRADED = "degraded"  # slow / intermittent failures
    DOWN = "down"  # completely unavailable
    UNKNOWN = "unknown"  # not yet probed


@dataclass
class SubsystemHealth:
    """Snapshot of a subsystem's health."""

    name: str
    state: HealthState = HealthState.UNKNOWN
    last_check: float = 0.0
    error_count: int = 0
    success_count: int = 0
    last_error: str = ""
    last_latency_ms: float = 0.0


class DegradationGuard:
    """Circuit-breaker + health probe for a named subsystem.

    Wraps async callables with:
        - Per-subsystem timeout
        - Error counting with auto-degradation threshold
        - Automatic recovery probe after cooldown
        - Structured health snapshot for /api/health

    Args:
        name: Human-readable subsystem name (e.g. "memory", "model-factory").
        timeout_s: Per-call timeout in seconds.
        max_errors: Consecutive errors before transitioning to DEGRADED.
        cooldown_s: Seconds before attempting recovery probe.
    """

    def __init__(
        self,
        name: str,
        timeout_s: float = 5.0,
        max_errors: int = 3,
        cooldown_s: float = 30.0,
    ) -> None:
        self.name = name
        self.timeout_s = timeout_s
        self.max_errors = max_errors
        self.cooldown_s = cooldown_s
        self._health = SubsystemHealth(name=name)
        self._consecutive_errors = 0
        self._last_fail_time = 0.0

    # ── Properties ──────────────────────────────────────────────────────

    @property
    def healthy(self) -> bool:
        return self._health.state in (HealthState.HEALTHY, HealthState.UNKNOWN)

    @property
    def snapshot(self) -> SubsystemHealth:
        return self._health

    # ── Core API ────────────────────────────────────────────────────────

    async def call(
        self, fn: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> tuple[T | None, bool]:
        """Wrap an async call with timeout + error tracking.

        Returns:
            ``(result, ok)`` — result is None when call fails, ok is True
            when the call succeeded within the allowed error budget.
        """
        if self._health.state == HealthState.DOWN:
            if time.time() - self._last_fail_time > self.cooldown_s:
                # Attempt recovery probe
                logger.info("Probing recovery for '%s'", self.name)
            else:
                return None, False

        start = time.time()
        try:
            result = await asyncio.wait_for(
                fn(*args, **kwargs)
                if asyncio.iscoroutinefunction(fn)
                else asyncio.get_event_loop().run_in_executor(None, fn, *args, **kwargs),
                timeout=self.timeout_s,
            )
            self._on_success(time.time() - start)
            return result, True
        except TimeoutError:
            self._on_failure("timeout", time.time() - start)
            return None, False
        except Exception as e:
            self._on_failure(str(e), time.time() - start)
            return None, False

    def call_sync(self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> tuple[T | None, bool]:
        """Synchronous wrapper for blocking calls."""
        if self._health.state == HealthState.DOWN:
            if time.time() - self._last_fail_time > self.cooldown_s:
                logger.info("Probing recovery for '%s'", self.name)
            else:
                return None, False

        start = time.time()
        try:
            result = fn(*args, **kwargs)
            self._on_success(time.time() - start)
            return result, True
        except Exception as e:
            self._on_failure(str(e), time.time() - start)
            return None, False

    # ── Internals ───────────────────────────────────────────────────────

    def _on_success(self, latency: float) -> None:
        self._consecutive_errors = 0
        self._health.state = HealthState.HEALTHY
        self._health.success_count += 1
        self._health.last_latency_ms = round(latency * 1000, 2)
        self._health.last_check = time.time()

    def _on_failure(self, error: str, latency: float) -> None:
        self._consecutive_errors += 1
        self._health.error_count += 1
        self._health.last_error = error
        self._health.last_latency_ms = round(latency * 1000, 2)
        self._health.last_check = time.time()
        self._last_fail_time = time.time()

        if self._consecutive_errors >= self.max_errors:
            self._health.state = HealthState.DOWN
            logger.warning(
                "Subsystem '%s' is DOWN after %d consecutive errors (last: %s)",
                self.name,
                self._consecutive_errors,
                error[:120],
            )
        else:
            self._health.state = HealthState.DEGRADED
            logger.info(
                "Subsystem '%s' DEGRADED (%d/%d errors: %s)",
                self.name,
                self._consecutive_errors,
                self.max_errors,
                error[:120],
            )


class DegradationManager:
    """Global registry of DegradationGuards for health aggregation.

    Used by ``/api/health`` to expose per-subsystem health status.
    """

    def __init__(self) -> None:
        self._guards: dict[str, DegradationGuard] = {}

    def register(self, guard: DegradationGuard) -> None:
        self._guards[guard.name] = guard

    def all_healthy(self) -> bool:
        return all(g.healthy for g in self._guards.values()) if self._guards else True

    def health_report(self) -> dict[str, Any]:
        """Generate a health report suitable for ``/api/health``."""
        subsystems = {}
        degraded_count = 0
        down_count = 0
        for name, guard in self._guards.items():
            snap = guard.snapshot
            subsystems[name] = {
                "state": snap.state.value,
                "last_check": snap.last_check,
                "errors": snap.error_count,
                "successes": snap.success_count,
                "last_latency_ms": snap.last_latency_ms,
            }
            if snap.state == HealthState.DEGRADED:
                degraded_count += 1
            elif snap.state == HealthState.DOWN:
                down_count += 1

        overall = "healthy"
        if down_count > 0:
            overall = "unhealthy"
        elif degraded_count > 0:
            overall = "degraded"

        return {
            "status": overall,
            "subsystems": subsystems,
            "summary": {
                "healthy": len(self._guards) - degraded_count - down_count,
                "degraded": degraded_count,
                "down": down_count,
            },
        }


# Module-level shared instance
degradation_manager = DegradationManager()
