"""Flint Node.js backend — subprocess bridge to flint-chart npm package.

Communicates with Microsoft Flint (github.com/microsoft/flint-chart) via
a Node.js bridge script.  Flint compiles semantic-type-annotated data
into ECharts / Vega-Lite / Chart.js JSON specifications with automatic
layout, type inference, and 30+ chart types.

This backend is **optional**: it requires Node.js 18+ and the
``flint-chart`` npm package.  When unavailable, the compiler
automatically falls back to the matplotlib backend.

Optimizations over the original:
    - ``os.environ`` is fully preserved (PATH etc.) instead of stripped
    - Subprocess timeout is configurable via constructor
    - Node.js executable path is configurable (not hardcoded to "node")
    - Probe result is cached and can be reset via ``reset_probe()``

When ``flint-py`` (Python port of Flint) is released, this module can
be replaced by a pure-Python backend that does ``from flint_chart import
assembleECharts`` — the :class:`FlintBackend` interface will remain
the same.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from gleanchwah.engine.chart.abstractions import ChartBackend, ChartResult, ChartSpec
from gleanchwah.engine.chart.layout_engine import LayoutResult

logger = logging.getLogger(__name__)

# ── Bridge script location ──────────────────────────────────────────────────


def _find_bridge_script() -> Path:
    """Locate ``flint_bridge.js`` across dev / installed / packaged envs.

    Search order:
        1. Relative to this file (development)
        2. ``sys._MEIPASS`` (PyInstaller)
        3. ``GLEANCHWAH_RESOURCES`` env (Electron extraResources)
    """
    candidates = [
        # Development: gleanchwah/engine/chart/backends/flint.py → scripts/
        Path(__file__).resolve().parents[4] / "scripts" / "flint_bridge.js",
        # PyInstaller frozen environment
        Path(getattr(sys, "_MEIPASS", "")) / "scripts" / "flint_bridge.js",
        # Electron extraResources
        Path(os.environ.get("GLEANCHWAH_RESOURCES", "")) / "scripts" / "flint_bridge.js",
    ]
    for p in candidates:
        if p.exists():
            return p
    # Return the first candidate (dev path) so the error message is meaningful
    return candidates[0]


def _find_node_modules() -> str:
    """Find the ``node_modules`` directory containing ``flint-chart``.

    Search order:
        1. Project root ``node_modules``
        2. ``desktop/ui/node_modules``
        3. Global install paths (``/usr/lib``, ``/usr/local/lib``)
    """
    project_root = Path(__file__).resolve().parents[4]
    candidates = [
        project_root / "node_modules",
        project_root / "desktop" / "ui" / "node_modules",
        Path("/usr/lib/node_modules"),
        Path("/usr/local/lib/node_modules"),
    ]
    for p in candidates:
        if (p / "flint-chart").exists():
            return str(p)
    return str(candidates[0])


# ── Backend ─────────────────────────────────────────────────────────────────


class FlintBackend(ChartBackend):
    """Flint chart backend via Node.js subprocess bridge.

    Args:
        timeout: Subprocess timeout in seconds.  Defaults to 15.
        node_executable: Path to the Node.js executable.  Defaults to
            ``"node"`` (resolved via PATH).
        bridge_path: Explicit path to ``flint_bridge.js``.  If omitted,
            auto-detected via :func:`_find_bridge_script`.
        node_modules: Explicit path to ``node_modules`` directory.
            If omitted, auto-detected via :func:`_find_node_modules`.

    Requires:
        - Node.js 18+ on PATH (or via *node_executable*)
        - ``flint-chart`` npm package installed
    """

    def __init__(
        self,
        timeout: int = 15,
        node_executable: str = "node",
        bridge_path: str | Path | None = None,
        node_modules: str | None = None,
    ) -> None:
        self._available: bool | None = None
        self._timeout = timeout
        self._node_executable = node_executable
        self._bridge_path = Path(bridge_path) if bridge_path else _find_bridge_script()
        self._node_modules = node_modules or _find_node_modules()
        self._env: dict[str, str] | None = None  # built lazily

    @property
    def name(self) -> str:
        return "flint"

    @property
    def available(self) -> bool:
        """Check whether Node.js and flint-chart are installed."""
        if self._available is not None:
            return self._available
        self._available = self._probe()
        if self._available:
            logger.info(
                "Flint backend available (bridge=%s, node_modules=%s)",
                self._bridge_path,
                self._node_modules,
            )
        else:
            logger.debug(
                "Flint backend not available — will fall back to matplotlib",
            )
        return self._available

    def reset_probe(self) -> None:
        """Clear the cached availability probe.

        Call this after installing or removing flint-chart so the next
        ``available`` check re-probes the environment.
        """
        self._available = None
        self._env = None

    def _build_env(self) -> dict[str, str]:
        """Build subprocess environment, preserving PATH and adding NODE_PATH."""
        if self._env is not None:
            return self._env
        # Start from the current process environment so PATH is preserved
        env = dict(os.environ)
        env["NODE_PATH"] = self._node_modules
        self._env = env
        return env

    def _probe(self) -> bool:
        """Probe whether Node.js and flint-chart are usable."""
        # 1. Check bridge script exists
        if not self._bridge_path.exists():
            logger.debug("Flint bridge script not found: %s", self._bridge_path)
            return False

        # 2. Check Node.js on PATH (or custom path)
        try:
            proc = subprocess.run(
                [self._node_executable, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode != 0:
                return False
            version = proc.stdout.strip().lstrip("v")
            major = int(version.split(".")[0]) if version else 0
            if major < 18:
                logger.debug("Node.js %s < 18, Flint requires 18+", version)
                return False
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False

        # 3. Check flint-chart package
        flint_dir = Path(self._node_modules) / "flint-chart"
        if not flint_dir.exists():
            logger.debug("flint-chart not found in %s", self._node_modules)
            return False

        return True

    def compile(self, spec: ChartSpec, layout: LayoutResult) -> ChartResult:
        """Compile *spec* via the Flint Node.js bridge.

        Returns a :class:`ChartResult` with:
            - ``spec``: The compiled ECharts/Vega-Lite/Chart.js option dict.
            - ``html``: An HTML ``<div>`` with the spec embedded as JSON
              for client-side rendering.
        """
        if not self.available:
            raise RuntimeError("Flint backend is not available")

        flint_input = spec.to_flint_input()

        # Merge auto-layout information into the spec
        flint_input["chart_spec"]["layout"] = {
            "x_label_rotate": layout.x_label_rotate,
            "show_legend": layout.show_legend,
            "legend_position": layout.legend_position,
            "cardinality": layout.cardinality,
        }

        try:
            proc = subprocess.run(
                [self._node_executable, str(self._bridge_path)],
                input=json.dumps(flint_input) + "\n",
                capture_output=True,
                text=True,
                timeout=self._timeout,
                env=self._build_env(),
            )

            if proc.returncode != 0:
                err = proc.stderr.strip()[:500]
                logger.warning("Flint compilation failed: %s", err)
                return ChartResult(
                    html=f"<p>Flint error: {err}</p>",
                    backend=self.name,
                )

            # Parse the compiled spec
            try:
                compiled = json.loads(proc.stdout.strip())
            except json.JSONDecodeError:
                compiled = {"raw": proc.stdout.strip()}

            html = self._echarts_to_html(compiled, spec.width, spec.height)

            return ChartResult(
                html=html,
                spec=compiled,
                backend=self.name,
                metadata={"flint_version": "0.4.x"},
            )

        except subprocess.TimeoutExpired:
            logger.warning("Flint compilation timed out (%ds)", self._timeout)
            return ChartResult(
                html=f"<p>Flint compilation timed out ({self._timeout}s)</p>",
                backend=self.name,
            )
        except FileNotFoundError:
            logger.warning("Node.js not found at: %s", self._node_executable)
            return ChartResult(
                html=(
                    f"<p>Node.js not found ({self._node_executable}). "
                    "Install Node.js 18+ to use Flint.</p>"
                ),
                backend=self.name,
            )

    @staticmethod
    def _echarts_to_html(option: dict[str, Any], width: int = 600, height: int = 400) -> str:
        """Wrap an ECharts option dict in an HTML div."""
        opt_json = json.dumps(option, ensure_ascii=False, default=str)
        return f"<div style=\"width:{width}px;height:{height}px\" data-echarts='{opt_json}'></div>"
