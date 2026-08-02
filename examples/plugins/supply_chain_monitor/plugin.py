"""Example plugin: Supply Chain Monitor

Monitors shortages and freight costs, publishes alerts via EventBus.

Usage:
    Copy this file to your plugins directory as ``supply_chain_monitor/plugin.py``,
    alongside a ``plugin.yaml`` manifest.
"""

from __future__ import annotations

import logging

from gleanchwah.plugin.sdk import BasePlugin, PluginContext
from gleanchwah.types import Event

logger = logging.getLogger(__name__)


class SupplyChainMonitor(BasePlugin):
    name = "supply-chain-monitor"
    version = "1.0.0"
    description = "Monitors supply chain metrics — shortages, freight costs, alerts on anomalies"

    async def on_load(self, ctx: PluginContext) -> None:
        self.ctx = ctx

        # Subscribe to anomaly events
        if ctx.event_bus:
            # Register custom event listener
            self._setup_listeners(ctx)

        # Register a skill
        if ctx.skill_system:
            from gleanchwah.types import Skill
            skill = Skill(
                name="supply-alert",
                description="Alert on supply chain anomalies",
                category="supply_chain",
                instructions="When activated, check recent shortage and freight anomalies.",
            )
            ctx.skill_system.register(skill)

        logger.info("SupplyChainMonitor v%s ready", self.version)

    def _setup_listeners(self, ctx: PluginContext) -> None:
        """Subscribe to relevant events."""
        bus = ctx.event_bus

        def on_anomaly(event: Event):
            data = event.data or {}
            severity = data.get("severity", "medium")
            if severity in ("critical", "high"):
                logger.warning(
                    "[SupplyChain] ALERT: %s anomaly detected — %s",
                    severity, data.get("detail", "no detail"),
                )

        bus.subscribe("anomaly.detected", on_anomaly)

    async def on_unload(self, ctx: PluginContext) -> None:
        logger.info("SupplyChainMonitor unloaded")

    async def on_event(self, event: Event) -> None:
        if event.type == "anomaly.detected":
            data = event.data or {}
            logger.info(
                "[SupplyChain] Anomaly: severity=%s, metric=%s",
                data.get("severity"), data.get("metric"),
            )
