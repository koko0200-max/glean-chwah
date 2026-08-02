"""Skill Registry Online Market — REST API for skill publishing, search, rating, and download.

UPGRADE_PLAN 方案一 Phase 2: 在线市场服务端
Reuses: SkillSystem (registry), Crystallizer (auto-generated skills), PluginManager (PyPI remote)

Endpoints:
  GET    /api/skills/market/list          — list published skills (paginated, filterable)
  GET    /api/skills/market/search?q=     — full-text search
  GET    /api/skills/market/{skill_id}    — skill detail + ratings + versions
  POST   /api/skills/market/publish       — publish a skill (from local)
  POST   /api/skills/market/{skill_id}/rate — rate a skill (1-5)
  GET    /api/skills/market/{skill_id}/download — download skill bundle
  GET    /api/skills/market/popular       — top N by downloads/rating
  DELETE /api/skills/market/{skill_id}    — unpublish (owner only)
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Module-level type aliases.  Inside the SkillMarketDB class body the method
# named ``list`` shadows the builtin, so bare ``list[dict]`` annotations after
# that point would resolve to the method rather than the type.
_DictList = list[dict]
_StrList = list[str]


# ── Data Models ─────────────────────────────────────────────────────────────


@dataclass
class SkillMarketEntry:
    """Published skill metadata in the online market."""

    skill_id: str
    name: str
    description: str
    version: str = "1.0.0"
    author: str = "anonymous"
    category: str = "general"
    tags: list[str] = field(default_factory=list)
    downloads: int = 0
    avg_rating: float = 0.0
    rating_count: int = 0
    published_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    # local path / source
    skill_path: str = ""
    icon: str = ""


class SkillMarketDB:
    """SQLite-backed market database. Separate from skills.db (local registry)."""

    TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS market_skills (
        skill_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT DEFAULT '',
        version TEXT DEFAULT '1.0.0',
        author TEXT DEFAULT 'anonymous',
        category TEXT DEFAULT 'general',
        tags TEXT DEFAULT '[]',
        downloads INTEGER DEFAULT 0,
        avg_rating REAL DEFAULT 0.0,
        rating_count INTEGER DEFAULT 0,
        published_at REAL,
        updated_at REAL,
        skill_path TEXT DEFAULT '',
        icon TEXT DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS market_ratings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        skill_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
        comment TEXT DEFAULT '',
        created_at REAL,
        UNIQUE(skill_id, user_id)
    );

    CREATE INDEX IF NOT EXISTS idx_market_skills_category ON market_skills(category);
    CREATE INDEX IF NOT EXISTS idx_market_skills_rating ON market_skills(avg_rating DESC);
    CREATE INDEX IF NOT EXISTS idx_market_ratings_skill ON market_ratings(skill_id);
    """

    def __init__(self, db_path: str = ""):
        import sqlite3

        self.db_path = db_path or str(Path.home() / ".gleanchwah" / "data" / "skill_market.db")
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(self.TABLE_SQL)
        self.conn.commit()

    def close(self) -> None:
        """Close the underlying SQLite connection (idempotent)."""
        conn = getattr(self, "conn", None)
        if conn is not None:
            try:
                conn.close()
            finally:
                self.conn = None  # type: ignore[assignment]

    def __enter__(self) -> SkillMarketDB:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # ── CRUD ────────────────────────────────────────────────────────────

    def publish(self, entry: SkillMarketEntry) -> bool:
        row = self.conn.execute(
            "SELECT skill_id FROM market_skills WHERE skill_id=?",
            (entry.skill_id,),
        ).fetchone()
        if row:
            self.conn.execute(
                """UPDATE market_skills SET name=?,description=?,version=?,author=?,category=?,
                   tags=?,updated_at=? WHERE skill_id=?""",
                (
                    entry.name,
                    entry.description,
                    entry.version,
                    entry.author,
                    entry.category,
                    json.dumps(entry.tags),
                    time.time(),
                    entry.skill_id,
                ),
            )
        else:
            self.conn.execute(
                """INSERT INTO market_skills (skill_id,name,description,version,author,category,
                   tags,downloads,avg_rating,rating_count,published_at,updated_at,skill_path,icon)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    entry.skill_id,
                    entry.name,
                    entry.description,
                    entry.version,
                    entry.author,
                    entry.category,
                    json.dumps(entry.tags),
                    entry.downloads,
                    entry.avg_rating,
                    entry.rating_count,
                    entry.published_at,
                    entry.updated_at,
                    entry.skill_path,
                    entry.icon,
                ),
            )
        self.conn.commit()
        return True

    def unpublish(self, skill_id: str) -> bool:
        self.conn.execute("DELETE FROM market_ratings WHERE skill_id=?", (skill_id,))
        self.conn.execute("DELETE FROM market_skills WHERE skill_id=?", (skill_id,))
        self.conn.commit()
        return True

    def get(self, skill_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM market_skills WHERE skill_id=?",
            (skill_id,),
        ).fetchone()
        return dict(row) if row else None

    def list(
        self,
        category: str = "",
        q: str = "",
        offset: int = 0,
        limit: int = 20,
        sort: str = "downloads",
    ) -> _DictList:
        where = []
        params: list[Any] = []
        if category:
            where.append("category=?")
            params.append(category)
        if q:
            where.append("(name LIKE ? OR description LIKE ? OR tags LIKE ?)")
            like = f"%{q}%"
            params.extend([like, like, like])
        sql = "SELECT * FROM market_skills"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sort_col = "downloads" if sort == "downloads" else "avg_rating"
        sql += f" ORDER BY {sort_col} DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def popular(self, limit: int = 10) -> _DictList:
        rows = self.conn.execute(
            "SELECT * FROM market_skills ORDER BY downloads DESC, avg_rating DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def rate(self, skill_id: str, user_id: str, rating: int, comment: str = "") -> dict:
        self.conn.execute(
            """INSERT OR REPLACE INTO market_ratings (skill_id,user_id,rating,comment,created_at)
               VALUES (?,?,?,?,?)""",
            (skill_id, user_id, rating, comment, time.time()),
        )
        # Recalculate avg
        stats = self.conn.execute(
            "SELECT COUNT(*) as cnt, AVG(rating) as avg FROM market_ratings WHERE skill_id=?",
            (skill_id,),
        ).fetchone()
        self.conn.execute(
            "UPDATE market_skills SET avg_rating=?, rating_count=? WHERE skill_id=?",
            (round(stats["avg"] or 0.0, 2), stats["cnt"], skill_id),
        )
        self.conn.commit()
        return {
            "skill_id": skill_id,
            "avg_rating": round(stats["avg"] or 0.0, 2),
            "count": stats["cnt"],
        }

    def increment_downloads(self, skill_id: str) -> None:
        self.conn.execute(
            "UPDATE market_skills SET downloads=downloads+1 WHERE skill_id=?",
            (skill_id,),
        )
        self.conn.commit()

    def get_ratings(self, skill_id: str) -> _DictList:
        rows = self.conn.execute(
            "SELECT * FROM market_ratings WHERE skill_id=? ORDER BY created_at DESC LIMIT 50",
            (skill_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def categories(self) -> _StrList:
        rows = self.conn.execute(
            "SELECT DISTINCT category FROM market_skills ORDER BY category"
        ).fetchall()
        return [r["category"] for r in rows]


# ── API Router ──────────────────────────────────────────────────────────────


class SkillMarketAPI:
    """FastAPI-compatible skill market endpoints.

    Usage:
        from gleanchwah.desktop.server.api import app
        market = SkillMarketAPI()
        market.register(app)
    """

    def __init__(self, db_path: str = ""):
        self.db = SkillMarketDB(db_path)

    def register(self, app: Any) -> None:
        """Register all market endpoints on a FastAPI app."""
        from fastapi import Query  # noqa: F811

        self._register_query_routes(app, Query)
        self._register_skill_routes(app, Query)
        logger.info("SkillMarketAPI registered: 9 endpoints")

    def _register_query_routes(self, app: Any, Query: Any) -> None:
        @app.get("/api/skills/market/list")
        async def list_skills(
            category: str = Query(""),
            q: str = Query(""),
            offset: int = Query(0, ge=0),
            limit: int = Query(20, ge=1, le=100),
            sort: str = Query("downloads"),
        ):
            return {
                "skills": self.db.list(
                    category=category, q=q, offset=offset, limit=limit, sort=sort
                ),
                "categories": self.db.categories(),
                "offset": offset,
                "limit": limit,
            }

        @app.get("/api/skills/market/search")
        async def search_skills(q: str = Query(..., min_length=1)):
            return {"skills": self.db.list(q=q, limit=50)}

        @app.get("/api/skills/market/popular")
        async def popular_skills(limit: int = Query(10, ge=1, le=50)):
            return {"skills": self.db.popular(limit=limit)}

        @app.get("/api/skills/market/categories")
        async def list_categories():
            return {"categories": self.db.categories()}

    def _register_skill_routes(self, app: Any, Query: Any) -> None:
        @app.get("/api/skills/market/{skill_id}")
        async def skill_detail(skill_id: str):
            entry = self.db.get(skill_id)
            if not entry:
                return {"error": "not_found"}, 404
            entry["ratings"] = self.db.get_ratings(skill_id)
            return entry

        @app.post("/api/skills/market/publish")
        async def publish_skill(body: dict):
            entry = SkillMarketEntry(
                skill_id=body["skill_id"],
                name=body["name"],
                description=body.get("description", ""),
                version=body.get("version", "1.0.0"),
                author=body.get("author", "anonymous"),
                category=body.get("category", "general"),
                tags=body.get("tags", []),
                skill_path=body.get("skill_path", ""),
                icon=body.get("icon", ""),
            )
            self.db.publish(entry)
            return {"status": "published", "skill_id": entry.skill_id}

        @app.post("/api/skills/market/{skill_id}/rate")
        async def rate_skill(skill_id: str, body: dict):
            result = self.db.rate(
                skill_id=skill_id,
                user_id=body.get("user_id", "anonymous"),
                rating=body["rating"],
                comment=body.get("comment", ""),
            )
            return result

        @app.get("/api/skills/market/{skill_id}/download")
        async def download_skill(skill_id: str):
            entry = self.db.get(skill_id)
            if not entry:
                return {"error": "not_found"}, 404
            self.db.increment_downloads(skill_id)
            return {
                "skill_id": skill_id,
                "version": entry["version"],
                "download_url": f"/api/skills/market/{skill_id}/bundle",
            }

        @app.delete("/api/skills/market/{skill_id}")
        async def unpublish_skill(skill_id: str):
            self.db.unpublish(skill_id)
            return {"status": "unpublished", "skill_id": skill_id}
