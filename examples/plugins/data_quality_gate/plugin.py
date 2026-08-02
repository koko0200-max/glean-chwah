"""Example plugin: Data Quality Gate

Pre-ingestion validation — checks data completeness, accuracy, consistency
before it enters the business database.

Usage:
    Copy to plugins directory. Configures automatically on load.
"""

from __future__ import annotations

import logging

import pandas as pd
from gleanchwah.plugin.sdk import BasePlugin, PluginContext
from gleanchwah.types import Event, Skill

logger = logging.getLogger(__name__)


class DataQualityGate(BasePlugin):
    name = "data-quality-gate"
    version = "1.0.0"
    description = "Pre-ingestion data quality validation — blocks bad data"

    async def on_load(self, ctx: PluginContext) -> None:
        self.ctx = ctx
        self._rules = ctx.config.get("rules", [
            {"name": "no_nulls_required", "columns": ["base", "shortage_rate"]},
            {"name": "rate_range", "column": "shortage_rate", "min": 0, "max": 100},
        ])

        # Register validation skill
        if ctx.skill_system:
            ctx.skill_system.register(Skill(
                name="validate-data",
                description="Validate incoming data before ingestion",
                category="data_quality",
                instructions="Apply data quality rules to a DataFrame and return pass/fail.",
            ))

        logger.info("DataQualityGate v%s loaded with %d rules", self.version, len(self._rules))

    async def on_event(self, event: Event) -> None:
        if event.type == "data.ingest":
            data = event.data or {}
            df = pd.DataFrame(data.get("rows", []))
            if df.empty:
                return

            issues = self.validate(df)
            if issues:
                logger.warning(
                    "[QualityGate] REJECTED: %d issues in %d rows — %s",
                    len(issues), len(df),
                    ", ".join(issues[:3]),
                )
                # Publish rejection event
                if self.ctx.event_bus:
                    self.ctx.event_bus.publish(Event(
                        type="data.quality.rejected",
                        data={"issues": issues, "row_count": len(df)},
                    ))

    def validate(self, df: pd.DataFrame) -> list[str]:
        """Apply quality rules and return list of issues."""
        issues = []

        for rule in self._rules:
            name = rule.get("name", "")

            if name == "no_nulls_required":
                for col in rule.get("columns", []):
                    if col in df.columns and df[col].isnull().any():
                        null_count = int(df[col].isnull().sum())
                        issues.append(f"Column '{col}' has {null_count} nulls")
                    elif col not in df.columns:
                        issues.append(f"Required column '{col}' missing")

            elif name == "rate_range":
                col = rule["column"]
                if col in df.columns:
                    lo = rule.get("min", 0)
                    hi = rule.get("max", 100)
                    out_of_range = df[(df[col] < lo) | (df[col] > hi)]
                    if len(out_of_range) > 0:
                        issues.append(
                            f"Column '{col}': {len(out_of_range)} values outside [{lo}, {hi}]"
                        )

        return issues

    async def on_unload(self, ctx: PluginContext) -> None:
        logger.info("DataQualityGate unloaded")
