"""Example plugin: Report Scheduler

Periodic report generation — weekly shortages, monthly freight summaries.

Usage:
    Copy to plugins directory, GleanChwah auto-discovers on startup.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from gleanchwah.plugin.sdk import BasePlugin, PluginContext
from gleanchwah.types import Event

logger = logging.getLogger(__name__)


class ReportScheduler(BasePlugin):
    name = "report-scheduler"
    version = "1.0.0"
    description = "Periodic supply chain report generator"

    async def on_load(self, ctx: PluginContext) -> None:
        self.ctx = ctx
        self._task: asyncio.Task | None = None

        # Start background scheduler
        interval_hours = ctx.config.get("interval_hours", 24)
        if ctx.config.get("enabled", True):
            self._task = asyncio.create_task(self._scheduler(interval_hours))
            logger.info(
                "ReportScheduler started — generating reports every %dh",
                interval_hours,
            )

    async def _scheduler(self, interval_hours: int) -> None:
        """Background task: generate reports on schedule."""
        while True:
            await asyncio.sleep(interval_hours * 3600)

            try:
                report = self._generate_weekly_report()
                # Publish via EventBus so other plugins can consume
                if self.ctx.event_bus:
                    self.ctx.event_bus.publish(Event(
                        type="report.generated",
                        data={"title": "周报", "content": report, "timestamp": datetime.now().isoformat()},
                    ))

                # Save to disk
                report_path = f"{self.ctx.data_dir}/weekly_{datetime.now():%Y%m%d}.md"
                with open(report_path, "w", encoding="utf-8") as f:
                    f.write(report)
                logger.info("Weekly report saved: %s", report_path)

            except Exception:
                logger.exception("Report generation failed")

    def _generate_weekly_report(self) -> str:
        today = datetime.now().strftime("%Y-%m-%d")
        return f"""# 拾遗周报 — {today}

## 本周摘要
- 报告生成时间：{today}
- 数据来源：business.db

## 待补充
接入实际业务数据后自动填充缺货/运费/呆滞料分析。
"""

    async def on_unload(self, ctx: PluginContext) -> None:
        if self._task:
            self._task.cancel()
        logger.info("ReportScheduler stopped")

    async def on_event(self, event: Event) -> None:
        if event.type == "report.generated":
            logger.info("Report published: %s", event.data.get("title"))
