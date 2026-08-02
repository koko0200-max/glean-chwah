"""Chart compiler — unified entry point for chart generation.

Selects the best available backend, infers semantic types, computes
layout, and delegates compilation to the chosen backend.

Usage::

    from gleanchwah.engine.chart import compile_chart, ChartSpec

    # Simple usage — auto-selects backend
    result = compile_chart(ChartSpec(
        data=[{"city": "Beijing", "sales": 1200}, {"city": "Shanghai", "sales": 1500}],
        chart_type="bar",
        x_field="city",
        y_field="sales",
        title="Sales by City",
    ))
    logger.info(result.html)  # <img src="data:image/png;base64,..."/> or <div data-echarts=...>

    # Force a specific backend
    result = compile_chart(ChartSpec(
        data=[...],
        chart_type="line",
        backend="flint",  # Force Flint; falls back if unavailable
    ))

Backend selection when ``backend="auto"``:
    1. Flint (if Node.js + flint-chart installed)
    2. Matplotlib (always available)
"""

from __future__ import annotations

import logging
import time
from typing import Any

from gleanchwah.engine.chart.abstractions import (
    ChartBackend,
    ChartResult,
    ChartSpec,
)
from gleanchwah.engine.chart.backends import MatplotlibBackend
from gleanchwah.engine.chart.backends.echarts import EChartsBackend
from gleanchwah.engine.chart.backends.flint import FlintBackend
from gleanchwah.engine.chart.layout_engine import AutoLayoutEngine, LayoutConstraints
from gleanchwah.engine.chart.semantic_types import SemanticTypeRegistry

logger = logging.getLogger(__name__)


class ChartCompiler:
    """Unified chart compiler with multi-backend support.

    The compiler caches backend instances and probes availability once.
    It provides a single ``compile()`` method that handles semantic type
    inference, layout computation, and backend delegation.

    Args:
        force_backend: When set (``"matplotlib"`` or ``"flint"``), skip
            auto-detection and use the specified backend.  If the forced
            backend is unavailable, falls back to matplotlib.
        flint_timeout: Timeout in seconds for the Flint Node.js subprocess.
            Defaults to 15.  Only effective when Flint backend is used.
    """

    def __init__(self, force_backend: str = "auto", flint_timeout: int = 15) -> None:
        self._force_backend = force_backend
        self._layout_engine = AutoLayoutEngine()
        self._flint_timeout = flint_timeout
        self._backends: dict[str, ChartBackend] = {
            "flint": FlintBackend(timeout=flint_timeout),
            "echarts": EChartsBackend(),
            "matplotlib": MatplotlibBackend(),
        }
        # Degradation chain: flint → echarts → matplotlib
        self._degradation_order = ["flint", "echarts", "matplotlib"]

    def compile(self, spec: ChartSpec) -> ChartResult:
        """Compile a :class:`ChartSpec` into a :class:`ChartResult`.

        Steps:
            1. Infer semantic types (if not provided)
            2. Compute auto layout
            3. Select backend (forced or auto)
            4. Delegate compilation
            5. On failure, fall back to matplotlib

        .. note::
            When ``spec.semantic_types`` is empty, the compiler populates
            it in-place with inferred types so that backends can access
            them via ``spec.semantic_types``.  Pass a pre-populated dict
            to avoid mutation.
        """
        t0 = time.monotonic()

        if not spec.data:
            return ChartResult(html="<p>No data provided</p>", backend="none")

        # ── 1. Semantic type inference ─────────────────────────────────
        if not spec.semantic_types:
            inferred = SemanticTypeRegistry.infer_for_data(spec.data)
            spec.semantic_types = inferred
            logger.debug("Inferred semantic types: %s", inferred)

        # ── 2. Auto layout ─────────────────────────────────────────────
        constraints = LayoutConstraints(width=spec.width, height=spec.height)
        layout = self._layout_engine.compute(
            data=spec.data,
            x_field=spec.x_field,
            y_field=spec.y_field,
            color_field=spec.color_field,
            chart_type=spec.chart_type,
            semantic_types=spec.semantic_types,
            constraints=constraints,
        )

        # ── 3. Backend selection ───────────────────────────────────────
        backend = self._select_backend(spec.backend)

        # ── 4. Compile (unified try → fallback) ────────────────────────
        result = self._try_compile(backend, spec, layout)
        if result is not None:
            return self._finalize(result, t0, backend.name)

        # ── 5. Fallback to matplotlib ──────────────────────────────────
        if backend.name != "matplotlib":
            mpl = self._backends["matplotlib"]
            if mpl.available:
                result = self._try_compile(mpl, spec, layout)
                if result is not None:
                    return self._finalize(result, t0, "matplotlib")

        return ChartResult(
            html="<p>Chart compilation failed</p>",
            backend="none",
            metadata={"compile_time_ms": round((time.monotonic() - t0) * 1000, 2)},
        )

    def _try_compile(
        self,
        backend: ChartBackend,
        spec: ChartSpec,
        layout: Any,
    ) -> ChartResult | None:
        """Attempt compilation with *backend*.

        Returns a :class:`ChartResult` on success (non-empty ``html``),
        or ``None`` if the backend fails or returns empty output.
        """
        try:
            result = backend.compile(spec, layout)
            if result.html:
                return result
            logger.warning(
                "Backend %s returned empty result, will fall back",
                backend.name,
            )
        except Exception as e:
            logger.warning(
                "Backend %s failed (%s), will fall back",
                backend.name,
                e,
            )
        return None

    def _finalize(
        self,
        result: ChartResult,
        t0: float,
        backend_name: str,
    ) -> ChartResult:
        """Attach timing metadata and return."""
        result.metadata["compile_time_ms"] = round(
            (time.monotonic() - t0) * 1000,
            2,
        )
        result.metadata.setdefault("backend_used", backend_name)
        return result

    def _select_backend(self, requested: str) -> ChartBackend:
        """Select the best available backend following degradation chain.

        Priority (auto mode): flint → echarts → matplotlib
        When a specific backend is requested: use it, fall back through chain.
        """
        if requested and requested != "auto":
            backend = self._backends.get(requested)
            if backend and backend.available:
                return backend
            logger.debug(
                "Requested backend '%s' unavailable, falling back through degradation chain",
                requested,
            )

        # Degradation chain: try each backend in order
        for name in self._degradation_order:
            backend = self._backends.get(name)
            if backend and backend.available:
                return backend
        # Guaranteed: matplotlib is always available
        return self._backends["matplotlib"]

    def switch_backend(self, name: str) -> bool:
        """Runtime hot-switch: force a specific backend for subsequent compiles.

        Returns True if the backend is available, False otherwise.
        Use ``reset_compiler()`` to restore auto mode.
        """
        backend = self._backends.get(name)
        if backend and backend.available:
            self._force_backend = name
            logger.info("Chart backend switched to: %s", name)
            return True
        logger.warning("Chart backend '%s' not available", name)
        return False

    def list_backends(self) -> list[dict[str, str | bool]]:
        """List all registered backends with availability status."""
        return [{"name": name, "available": be.available} for name, be in self._backends.items()]

    @property
    def available_backends(self) -> list[str]:
        """List of available backend names."""
        return [name for name, be in self._backends.items() if be.available]


# ── Module-level singleton ──────────────────────────────────────────────────

_default_compiler: ChartCompiler | None = None


def compile_chart(spec: ChartSpec) -> ChartResult:
    """Compile a chart using the default :class:`ChartCompiler`.

    This is the main entry point for chart generation.  Creates a
    singleton compiler on first call.
    """
    global _default_compiler
    if _default_compiler is None:
        _default_compiler = ChartCompiler()
    return _default_compiler.compile(spec)


def reset_compiler() -> None:
    """Reset the default singleton compiler.

    Useful when backend availability has changed (e.g. after installing
    or removing flint-chart) and the cached compiler needs to re-probe.
    """
    global _default_compiler
    _default_compiler = None
