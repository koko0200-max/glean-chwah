"""Collaboration dashboard — team activity stats across an org.

Aggregates from multiple data sources:
  - UserManager: member count
  - SkillMarket: skills published / installed / rated
  - SharedMemory: entries contributed per user
  - AgentTemplateManager: templates cloned per user
  - AuditLogger: recent API activity

Provides a unified ``get_dashboard(org_id)`` that returns everything
needed for the UI collaboration page.

Usage::

    from gleanchwah.multi_tenant.collab_dashboard import CollaborationDashboard
    cd = CollaborationDashboard(org_id=1)
    data = cd.get_dashboard()
    # { members: [...], top_skills: [...], top_contributors: [...], activity: [...] }
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class CollaborationDashboard:
    """Aggregated team activity dashboard for an org."""

    def __init__(
        self,
        org_id: int,
        users: Any = None,  # UserManager
        skill_market: Any = None,  # SkillMarket
        shared_memory: Any = None,  # SharedMemory
        agent_templates: Any = None,  # AgentTemplateManager
        audit_logger: Any = None,  # AuditLogger
    ) -> None:
        self.org_id = org_id
        self._users = users
        self._skill_market = skill_market
        self._shared_memory = shared_memory
        self._agent_templates = agent_templates
        self._audit = audit_logger

    def get_dashboard(self) -> dict[str, Any]:
        return {
            "org_id": self.org_id,
            "members": self._get_members(),
            "top_skills": self._get_top_skills(),
            "top_contributors": self._get_top_contributors(),
            "activity_summary": self._get_activity_summary(),
            "stats": self._get_stats(),
        }

    # ── Private aggregators ─────────────────────────────────────────────

    def _get_members(self) -> list[dict[str, Any]]:
        if self._users is None:
            return []
        try:
            return [
                u.to_dict() if hasattr(u, "to_dict") else dict(u)
                for u in self._users.list_by_org(self.org_id)
            ]
        except Exception as _exc:
            return []

    def _get_top_skills(self) -> list[dict[str, Any]]:
        if self._skill_market is None:
            return []
        try:
            return self._skill_market.search(sort_by="installs", limit=10)
        except Exception as _exc:
            return []

    def _get_top_contributors(self) -> list[dict[str, Any]]:
        contributors: dict[int, dict[str, Any]] = {}

        # From shared memory
        if self._shared_memory:
            try:
                for s in self._shared_memory.author_stats:
                    uid = s["author_id"]
                    if uid not in contributors:
                        contributors[uid] = {
                            "user_id": uid,
                            "name": s["author_name"],
                            "entries": 0,
                            "skills_published": 0,
                            "total": 0,
                        }
                    contributors[uid]["entries"] = s["entries"]
                    contributors[uid]["total"] += s["entries"]
            except Exception as _exc:
                logger.debug("Non-critical error in collab_dashboard", exc_info=True)

        # From skill market
        if self._skill_market:
            try:
                for s in self._skill_market.list_all_orgs():
                    pid = s.get("publisher_id")
                    if pid and pid in contributors:
                        contributors[pid]["skills_published"] = (
                            contributors[pid].get("skills_published", 0) + 1
                        )
                        contributors[pid]["total"] += 1
            except Exception as _exc:
                logger.debug("Non-critical error in collab_dashboard", exc_info=True)

        return sorted(contributors.values(), key=lambda x: x["total"], reverse=True)[:10]

    def _get_activity_summary(self) -> dict[str, Any]:
        count = 0
        recent: list[dict[str, Any]] = []

        if self._shared_memory:
            try:
                recent = self._shared_memory.recent(limit=5)
                count = self._shared_memory.count
            except Exception as _exc:
                logger.debug("Non-critical error in collab_dashboard", exc_info=True)

        return {"total_entries": count, "recent": recent}

    def _get_stats(self) -> dict[str, Any]:
        return {
            "member_count": len(self._get_members()),
            "skills_count": (self._skill_market.stats["total_skills"] if self._skill_market else 0),
            "memory_entries": self._shared_memory.count if self._shared_memory else 0,
            "templates_installed": (
                self._agent_templates.stats["total_installs"] if self._agent_templates else 0
            ),
        }
