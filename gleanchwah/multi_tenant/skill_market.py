"""Org-scoped skill marketplace — publish, discover, install, rate.

Skills shared within an organization.  Each skill has:
  - publisher (user_id)
  - org_id (scoped)
  - install count + rating (1-5 stars)
  - version history (simple list)

Storage: ``skills_market.db`` (SQLite, per-org isolation).

Usage::

    from gleanchwah.multi_tenant.skill_market import SkillMarket
    market = SkillMarket(org_id=1)

    # Publish
    market.publish(skill, publisher_id=user.id)

    # Browse
    for skill in market.search("supply"):
        logger.info(skill["name"], skill["installs"])

    # Install
    market.install("supply-alert", user_id=user.id, target_skill_system=ss)

    # Rate
    market.rate("supply-alert", user_id=user.id, stars=4)
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_MARKET_DB = Path("~/.gleanchwah/data/skills_market.db")


class SkillMarket:
    """Org-scoped skill marketplace with install tracking and ratings."""

    def __init__(self, org_id: int, db_path: str | Path = DEFAULT_MARKET_DB) -> None:
        self.org_id = org_id
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
        return self._conn

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ── Schema ──────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS market_skills (
                name        TEXT    NOT NULL,
                version     TEXT    NOT NULL DEFAULT '1.0.0',
                org_id      INTEGER NOT NULL,
                publisher_id INTEGER NOT NULL,
                description TEXT    NOT NULL DEFAULT '',
                instructions TEXT   NOT NULL DEFAULT '',
                category    TEXT    NOT NULL DEFAULT 'general',
                tags        TEXT    NOT NULL DEFAULT '[]',
                installs    INTEGER NOT NULL DEFAULT 0,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at  TEXT    NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (name, org_id)
            );
            CREATE TABLE IF NOT EXISTS market_installations (
                skill_name  TEXT NOT NULL,
                org_id      INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                installed_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (skill_name, org_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS market_ratings (
                skill_name  TEXT NOT NULL,
                org_id      INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                stars       INTEGER NOT NULL CHECK(stars >= 1 AND stars <= 5),
                comment     TEXT DEFAULT '',
                rated_at    TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (skill_name, org_id, user_id)
            );
        """)
        self.conn.commit()

    # ── Publish ─────────────────────────────────────────────────────────

    def publish(self, skill: Any, publisher_id: int, tags: list[str] | None = None) -> None:
        """Publish a skill to the org marketplace."""
        import json

        now = datetime.now(UTC).isoformat()
        self.conn.execute(
            """INSERT OR REPLACE INTO market_skills
               (name, version, org_id, publisher_id, description, instructions, category, tags, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                getattr(skill, "name", ""),
                getattr(skill, "version", "1.0.0"),
                self.org_id,
                publisher_id,
                getattr(skill, "description", ""),
                getattr(skill, "instructions", ""),
                getattr(skill, "category", "general"),
                json.dumps(tags or [], ensure_ascii=False),
                now,
                now,
            ),
        )
        self.conn.commit()
        logger.info(
            "Published skill '%s' to org %d by user %d",
            getattr(skill, "name", "?"),
            self.org_id,
            publisher_id,
        )

    # ── Discover ────────────────────────────────────────────────────────

    def search(
        self, query: str = "", category: str = "", sort_by: str = "installs", limit: int = 20
    ) -> list[dict[str, Any]]:
        """Search marketplace skills, ranked by installs or rating."""
        where = ["org_id = ?"]
        params: list[Any] = [self.org_id]

        if query:
            where.append("(name LIKE ? OR description LIKE ? OR category LIKE ?)")
            like = f"%{query}%"
            params.extend([like, like, like])
        if category:
            where.append("category = ?")
            params.append(category)

        sort_map = {"installs": "installs DESC", "newest": "created_at DESC", "name": "name ASC"}
        order = sort_map.get(sort_by, "installs DESC")

        rows = self.conn.execute(
            f"SELECT * FROM market_skills WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ?",  # nosec B608 (where parameterized, order from whitelist)
            tuple(params) + (limit,),
        ).fetchall()

        results = []
        for r in rows:
            d = dict(r)
            # Attach avg rating
            avg_row = self.conn.execute(
                "SELECT AVG(stars) as avg, COUNT(*) as cnt FROM market_ratings "
                "WHERE skill_name = ? AND org_id = ?",
                (d["name"], self.org_id),
            ).fetchone()
            d["avg_rating"] = round(avg_row["avg"], 1) if avg_row and avg_row["avg"] else 0
            d["rating_count"] = avg_row["cnt"] if avg_row else 0
            results.append(d)

        return results

    def list_by_publisher(self, publisher_id: int) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM market_skills WHERE org_id = ? AND publisher_id = ?",
            (self.org_id, publisher_id),
        ).fetchall()
        return [dict(r) for r in rows]

    def list_all_orgs(self) -> list[dict[str, Any]]:
        """List all published skills across all orgs (admin view)."""
        rows = self.conn.execute(
            "SELECT * FROM market_skills ORDER BY installs DESC",
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Install ─────────────────────────────────────────────────────────

    def install(self, skill_name: str, user_id: int, skill_system: Any = None) -> bool:
        """Install a skill.  Increments install count.  Returns True on success."""
        row = self.conn.execute(
            "SELECT * FROM market_skills WHERE name = ? AND org_id = ?",
            (skill_name, self.org_id),
        ).fetchone()
        if row is None:
            return False

        # Register installation
        self.conn.execute(
            "INSERT OR IGNORE INTO market_installations (skill_name, org_id, user_id) VALUES (?, ?, ?)",
            (skill_name, self.org_id, user_id),
        )
        self.conn.execute(
            "UPDATE market_skills SET installs = installs + 1 WHERE name = ? AND org_id = ?",
            (skill_name, self.org_id),
        )
        self.conn.commit()

        # Activate in skill system
        if skill_system:
            from gleanchwah.types import Skill

            try:
                skill_system.register(
                    Skill(
                        name=row["name"],
                        description=row["description"],
                        instructions=row["instructions"],
                        category=row["category"],
                        version=row["version"],
                    )
                )
            except Exception as _exc:
                logger.debug("Skill '%s' already registered locally", skill_name)

        logger.info("User %d installed skill '%s' in org %d", user_id, skill_name, self.org_id)
        return True

    def get_installed(self, user_id: int) -> list[str]:
        rows = self.conn.execute(
            "SELECT skill_name FROM market_installations WHERE org_id = ? AND user_id = ?",
            (self.org_id, user_id),
        ).fetchall()
        return [r["skill_name"] for r in rows]

    # ── Rating ──────────────────────────────────────────────────────────

    def rate(self, skill_name: str, user_id: int, stars: int, comment: str = "") -> bool:
        """Rate a skill 1-5 stars."""
        if not (1 <= stars <= 5):
            return False
        self.conn.execute(
            "INSERT OR REPLACE INTO market_ratings (skill_name, org_id, user_id, stars, comment) "
            "VALUES (?, ?, ?, ?, ?)",
            (skill_name, self.org_id, user_id, stars, comment),
        )
        self.conn.commit()
        return True

    def get_rating(self, skill_name: str) -> dict[str, Any]:
        row = self.conn.execute(
            "SELECT AVG(stars) as avg, COUNT(*) as cnt FROM market_ratings "
            "WHERE skill_name = ? AND org_id = ?",
            (skill_name, self.org_id),
        ).fetchone()
        return {
            "avg": round(row["avg"], 1) if row and row["avg"] else 0,
            "count": row["cnt"] if row else 0,
        }

    # ── Stats ───────────────────────────────────────────────────────────

    @property
    def stats(self) -> dict[str, Any]:
        total = self.conn.execute(
            "SELECT COUNT(*) FROM market_skills WHERE org_id = ?",
            (self.org_id,),
        ).fetchone()[0]
        total_installs = (
            self.conn.execute(
                "SELECT SUM(installs) FROM market_skills WHERE org_id = ?",
                (self.org_id,),
            ).fetchone()[0]
            or 0
        )
        total_ratings = self.conn.execute(
            "SELECT COUNT(*) FROM market_ratings WHERE org_id = ?",
            (self.org_id,),
        ).fetchone()[0]
        return {
            "total_skills": total,
            "total_installs": total_installs,
            "total_ratings": total_ratings,
            "org_id": self.org_id,
        }
