"""SkillSystem — skill registry with lifecycle management.

Skills are the fundamental unit of capability in GleanChwah.  This module
provides registration, discovery, state transitions (active → stale → archived),
and SQLite-backed persistence.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from gleanchwah.types import Skill, SkillSource, SkillState

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────

STALE_DAYS = 30
ARCHIVE_DAYS = 90

_KNOWN_TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "calculator": {
        "type": "object",
        "properties": {
            "expr": {
                "type": "string",
                "description": "Math expression to evaluate, e.g. sqrt(144) + 2*pi",
            },
            "expression": {"type": "string", "description": "Alias for expr"},
        },
        "required": ["expr"],
    },
    "translate": {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "Text to translate"},
            "source": {"type": "string", "description": "Source language code (e.g. zh, en)"},
            "target": {"type": "string", "description": "Target language code (e.g. en, zh)"},
        },
        "required": ["text", "target"],
    },
    "weather": {
        "type": "object",
        "properties": {
            "location": {"type": "string", "description": "City name for weather query"},
        },
        "required": ["location"],
    },
    "data_table": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "read, sort, aggregate, or export"},
            "path": {"type": "string", "description": "File path to the data file"},
            "sort_by": {"type": "string", "description": "Column to sort by (for sort action)"},
            "sort_order": {"type": "string", "description": "asc or desc"},
        },
        "required": ["action"],
    },
    "file_operations": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "write, read, delete, list, or search"},
            "path": {"type": "string", "description": "File path"},
            "content": {"type": "string", "description": "Content to write (for write action)"},
        },
        "required": ["action"],
    },
    "json_yaml_editor": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "read, modify, or validate"},
            "path": {"type": "string", "description": "JSON/YAML file path"},
            "query": {"type": "string", "description": "JQ-like query expression"},
        },
        "required": ["action", "path"],
    },
    "notes": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "create, search, list, or delete"},
            "title": {"type": "string", "description": "Note title (for create)"},
            "content": {"type": "string", "description": "Note content (for create)"},
        },
        "required": ["action"],
    },
    "chart_gen": {
        "type": "object",
        "properties": {
            "type": {"type": "string", "description": "Chart type: bar, line, or pie"},
            "data": {"type": "string", "description": "Chart data as JSON string"},
            "title": {"type": "string", "description": "Chart title"},
        },
        "required": ["type", "data"],
    },
    "web_search": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query"},
            "max_results": {"type": "integer", "description": "Max results to return"},
        },
        "required": ["query"],
    },
    "code_execution": {
        "type": "object",
        "properties": {
            "language": {"type": "string", "description": "python, javascript, or shell"},
            "code": {"type": "string", "description": "Code to execute"},
        },
        "required": ["language", "code"],
    },
}

_GENERIC_TOOL_SCHEMA = {
    "type": "object",
    "properties": {
        "input": {"type": "string", "description": "Input for the skill"},
    },
    "required": [],
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS skills (
    name            TEXT PRIMARY KEY,
    description     TEXT    NOT NULL DEFAULT '',
    source          TEXT    NOT NULL DEFAULT 'manual',
    state           TEXT    NOT NULL DEFAULT 'active',
    instructions    TEXT    NOT NULL DEFAULT '',
    category        TEXT    NOT NULL DEFAULT 'general',
    version         TEXT    NOT NULL DEFAULT '1.0.0',
    related_skills  TEXT    NOT NULL DEFAULT '[]',
    use_count       INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    last_used_at    TEXT,
    created_by      TEXT,
    file_path       TEXT,
    pinned          INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_skills_state ON skills(state);
CREATE INDEX IF NOT EXISTS idx_skills_category ON skills(category);
"""


# ── SkillSystem ────────────────────────────────────────────────────────────


class SkillSystem:
    """Thread-safe skill registry with state auto-transition.

    Typical usage::

        ss = SkillSystem()
        ss.register(Skill(name="web_search", description="Search the web", ...))
        ss.load_all()
        skill = ss.get("web_search")
        ss.activate("web_search")
        ss.use("web_search")  # increments use_count
        ss.save_all()
    """

    def __init__(self, db_path: str | Path = "~/.gleanchwah/data/skills.db") -> None:
        self._lock = threading.Lock()
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._skills: dict[str, Skill] = {}
        self._execute_funcs: dict[str, Any] = {}  # skill_name -> async execute func
        self._conn: sqlite3.Connection | None = None
        self._connect()

    # ── Lifecycle ──────────────────────────────────────────────────────────

    def _connect(self) -> None:
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        """Close the database connection."""
        with self._lock:
            if self._conn:
                self._conn.close()
                self._conn = None

    # ── Registration ───────────────────────────────────────────────────────

    def register(self, skill: Skill) -> None:
        """Register a new skill or re-register an archived one.

        If a skill with the same name already exists and is not archived
        the call is a no-op (use ``update()`` instead).
        """
        with self._lock:
            existing = self._skills.get(skill.name)
            if existing and existing.state != SkillState.archived:
                logger.warning("Skill %r already exists (state=%s)", skill.name, existing.state)
                return
            self._skills[skill.name] = skill
            logger.debug("Registered skill: %s (v%s)", skill.name, skill.version)

    async def run_skill(
        self, name: str, args: dict[str, Any], context: dict[str, Any] | None = None
    ) -> str:
        """Execute a skill's ``execute()`` function by name.

        Args:
            name: Skill name.
            args: Arguments dict passed to ``execute(args, context)``.
            context: Optional context dict (logger, model_factory, etc.).

        Returns:
            The string result from the skill's ``execute()`` function.

        Raises:
            KeyError: If the skill is not found.
            RuntimeError: If the skill has no executable ``execute()`` function.
        """
        name = (name or "").strip()  # F5: tolerate whitespace/newlines emitted by the LLM
        if name not in self._execute_funcs:
            # Try lazy-load from file_path
            skill = self._skills.get(name)
            if skill and skill.file_path:
                import importlib.util

                spec = importlib.util.spec_from_file_location(name, skill.file_path)
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    if hasattr(mod, "execute") and callable(mod.execute):
                        self._execute_funcs[name] = mod.execute
                    else:
                        raise RuntimeError(f"Skill '{name}' has no execute() function")
                else:
                    raise RuntimeError(f"Cannot load skill module for '{name}'")
            else:
                raise KeyError(f"Skill '{name}' not found")

        func = self._execute_funcs[name]
        ctx = context or {}
        return await func(args, ctx)

    def get(self, name: str) -> Skill | None:
        """Retrieve a skill by name.

        Returns:
            The ``Skill`` instance, or ``None`` if not found.
        """
        return self._skills.get(name)

    def to_openai_tools(self, skill_names: list[str] | None = None) -> list[dict[str, Any]]:
        """Convert registered skills to OpenAI function-calling tool schema.

        Args:
            skill_names: Optional filter — only include these skills.
                         If None, all active skills are included.

        Returns:
            List of OpenAI-format tool definitions::

                [{"type": "function", "function": {
                    "name": "calculator",
                    "description": "Evaluate math expressions",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "expr": {"type": "string", "description": "..."}
                        },
                        "required": ["expr"]
                    }
                }}]
        """
        all_skills = self.list()
        if skill_names:
            all_skills = [s for s in all_skills if s.name in skill_names]

        tools: list[dict[str, Any]] = []
        for s in all_skills:
            if s.state.value != "active":
                continue
            params = _KNOWN_TOOL_SCHEMAS.get(s.name, _GENERIC_TOOL_SCHEMA)
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": s.name,
                        "description": s.description,
                        "parameters": params,
                    },
                }
            )

        return tools

    def list(
        self,
        category: str | None = None,
        source: SkillSource | None = None,
    ) -> list[Skill]:
        """List skills, optionally filtered by category and/or source.

        Args:
            category: Only return skills in this category.
            source: Only return skills from this source.

        Returns:
            A list of matching ``Skill`` instances.
        """
        result = list(self._skills.values())
        if category:
            result = [s for s in result if s.category == category]
        if source:
            result = [s for s in result if s.source == source]
        return result

    def find(self, query: str) -> list[Skill]:
        """Search skills by name and description (case-insensitive substring).

        Args:
            query: Search term.

        Returns:
            Matching skills sorted by relevance (name match first).
        """
        q = query.lower()
        matches = [
            s for s in self._skills.values() if q in s.name.lower() or q in s.description.lower()
        ]
        matches.sort(key=lambda s: (0 if q in s.name.lower() else 1, s.name))
        return matches

    # ── State management ──────────────────────────────────────────────────

    def activate(self, name: str) -> bool:
        """Set a skill's state to *active*.

        Args:
            name: Skill name.

        Returns:
            ``True`` if the skill was found and updated.
        """
        return self._set_state(name, SkillState.active)

    def deactivate(self, name: str) -> bool:
        """Set a skill's state to *stale*.

        Args:
            name: Skill name.

        Returns:
            ``True`` if the skill was found and updated.
        """
        return self._set_state(name, SkillState.stale)

    def archive(self, name: str) -> bool:
        """Set a skill's state to *archived*.

        Args:
            name: Skill name.

        Returns:
            ``True`` if the skill was found and updated.
        """
        return self._set_state(name, SkillState.archived)

    def _set_state(self, name: str, state: SkillState) -> bool:
        with self._lock:
            skill = self._skills.get(name)
            if not skill:
                logger.warning("Skill %r not found for state transition", name)
                return False
            skill.state = state
            logger.info("Skill %s → %s", name, state.value)
            return True

    # ── Usage ──────────────────────────────────────────────────────────────

    def use(self, name: str) -> Skill | None:
        """Mark a skill as used, incrementing its usage counter.

        Also updates ``last_used_at`` and transitions stale → active.

        Args:
            name: Skill name.

        Returns:
            The skill, or ``None`` if not found.
        """
        with self._lock:
            name = name.strip() if isinstance(name, str) else name
            skill = self._skills.get(name)
            if not skill:
                logger.warning("Skill %r not found for use()", name)
                return None
            skill.use_count += 1
            skill.last_used_at = datetime.now()
            if skill.state == SkillState.stale:
                skill.state = SkillState.active
            return skill

    # ── Persistence ───────────────────────────────────────────────────────

    def scan_directory(self, dir_path: str | Path) -> int:
        """Scan a directory for .py skill files and register them.

        Each file should define a `skill_meta` dict and an `execute`
        async function.  Also accepts a SKILL.md descriptor.

        Returns:
            Number of skills discovered and registered.
        """

        base = Path(dir_path).expanduser().resolve()
        if not base.is_dir():
            logger.warning("Skill directory not found: %s", base)
            return 0

        count = 0
        for f in sorted(base.iterdir()):
            if f.suffix == ".py" and f.stem != "__init__":
                skill = self._import_skill_from_file(f)
                if skill:
                    self.register(skill)
                    count += 1
            elif f.suffix == ".md":
                # Accept any markdown descriptor carrying a `name` frontmatter,
                # not only SKILL.md. This closes the long-standing
                # *crystallize → reuse* gap: Crystallizer persists skills as
                # ``<skill_name>.md`` (see crystallizer.save_skill), so the file
                # produced by the inner loop — and by L1 of the outer loop —
                # must be reloadable here. Descriptors without a `name`
                # frontmatter (plain docs/READMEs) yield None and are skipped.
                skill = self._parse_skill_md(f)
                if skill:
                    self.register(skill)
                    count += 1

        self.save_all()
        logger.debug("Scanned %s — registered %d skills", base, count)
        return count

    def _import_skill_from_file(self, path: Path) -> Skill | None:
        """Import a single .py skill file and extract its metadata."""
        try:
            import importlib.util

            spec = importlib.util.spec_from_file_location(path.stem, str(path))
            if spec is None or spec.loader is None:
                return None
            mod = importlib.util.module_from_spec(spec)
            # Don't add to sys.modules to avoid conflicts
            spec.loader.exec_module(mod)
            meta = getattr(mod, "skill_meta", {})
            if not meta or not meta.get("name"):
                return None
            # Cache the execute function for runtime invocation
            execute_fn = getattr(mod, "execute", None)
            if execute_fn and callable(execute_fn):
                # Store in a temp attribute; will be picked up by register()
                pass  # actual caching happens below after Skill creation
            skill = Skill(
                name=meta["name"],
                description=meta.get("description", ""),
                category=meta.get("category", "general"),
                version=meta.get("version", "1.0.0"),
                source=SkillSource.builtin,
                state=SkillState.active,
                file_path=str(path),
                instructions=f"""
                async def execute(args: dict, context: dict) -> str:
                    ...  # defined in {path.name}
                """.strip(),
            )
            if execute_fn and callable(execute_fn):
                # Pre-cache the execute function
                self._execute_funcs[skill.name] = execute_fn
            return skill
        except Exception as e:
            logger.debug("Could not import skill %s: %s", path.name, e)
            return None

    def _parse_skill_md(self, path: Path) -> Skill | None:
        """Parse a SKILL.md descriptor file."""
        try:
            text = path.read_text("utf-8")
            import re

            m = re.search(r"---\s*\n(.*?)\n---", text, re.DOTALL)
            if not m:
                return None
            import yaml

            meta = yaml.safe_load(m.group(1))
            if not meta or not meta.get("name"):
                return None
            # Extract description from markdown body
            body = text[m.end() :].strip()[:200]
            return Skill(
                name=meta["name"],
                description=meta.get("description", body[:100]),
                category=meta.get("category", "general"),
                version=meta.get("version", "1.0.0"),
                source=SkillSource.builtin,
                state=SkillState.active,
                file_path=str(path),
                instructions=body,
            )
        except Exception as e:
            logger.debug("Could not parse SKILL.md %s: %s", path.name, e)
            return None

    def load_all(self) -> int:
        """Load all skills from the database into memory.

        Returns:
            Number of skills loaded.
        """
        with self._lock:
            self._skills.clear()
            rows = self._conn.execute("SELECT * FROM skills").fetchall()

        count = 0
        for row in rows:
            skill = self._row_to_skill(row)
            self._skills[skill.name] = skill
            count += 1

        logger.info("Loaded %d skills from database", count)
        return count

    def save_all(self) -> int:
        """Persist all in-memory skills to the database.

        This also runs the auto-transition logic: skills unused for
        *STALE_DAYS* become stale, unused for *ARCHIVE_DAYS* become
        archived.

        Returns:
            Number of skills saved.
        """
        self._apply_auto_transitions()

        with self._lock:
            self._conn.execute("DELETE FROM skills")
            for skill in self._skills.values():
                self._conn.execute(
                    """INSERT INTO skills
                    (name, description, source, state, instructions, category,
                     version, related_skills, use_count, created_at, last_used_at,
                     created_by, file_path, pinned)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        skill.name,
                        skill.description,
                        skill.source.value
                        if isinstance(skill.source, SkillSource)
                        else skill.source,
                        skill.state.value if isinstance(skill.state, SkillState) else skill.state,
                        skill.instructions,
                        skill.category,
                        skill.version,
                        json.dumps(skill.related_skills),
                        skill.use_count,
                        skill.created_at.isoformat(),
                        skill.last_used_at.isoformat() if skill.last_used_at else None,
                        skill.created_by,
                        skill.file_path,
                        1 if skill.pinned else 0,
                    ),
                )
            self._conn.commit()
            logger.info("Saved %d skills to database", len(self._skills))
            return len(self._skills)

    def _apply_auto_transitions(self) -> None:
        """Automatic state transitions based on last_used_at."""
        now = datetime.now()
        for skill in list(self._skills.values()):
            if skill.pinned:
                continue
            if skill.last_used_at is None:
                continue
            days_since_use = (now - skill.last_used_at).days

            if days_since_use >= ARCHIVE_DAYS and skill.state != SkillState.archived:
                self._set_state(skill.name, SkillState.archived)
            elif days_since_use >= STALE_DAYS and skill.state not in (
                SkillState.archived,
                SkillState.stale,
            ):
                self._set_state(skill.name, SkillState.stale)

    # ── Helpers ────────────────────────────────────────────────────────────

    def _row_to_skill(self, row: sqlite3.Row) -> Skill:
        related: list[str] = []
        try:
            related = json.loads(row["related_skills"] or "[]")
        except Exception as _exc:
            logger.debug("Non-critical error in skills", exc_info=True)

        created_at = datetime.fromisoformat(row["created_at"])
        last_used: datetime | None = None
        if row["last_used_at"]:
            try:
                last_used = datetime.fromisoformat(row["last_used_at"])
            except Exception as _exc:
                logger.debug("Non-critical error in skills", exc_info=True)

        return Skill(
            name=row["name"],
            description=row["description"],
            source=SkillSource(row["source"]) if row["source"] else SkillSource.manual,
            state=SkillState(row["state"]) if row["state"] else SkillState.active,
            instructions=row["instructions"],
            category=row["category"],
            version=row["version"],
            related_skills=related,
            use_count=row["use_count"],
            created_at=created_at,
            last_used_at=last_used,
            created_by=row["created_by"],
            file_path=row["file_path"],
            pinned=bool(row["pinned"]),
        )


# ── Skill Market: ratings + comments ─────────────────────────────────────

SKILL_RATINGS_SCHEMA = """
CREATE TABLE IF NOT EXISTS skill_ratings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_name  TEXT NOT NULL,
    user_id     TEXT NOT NULL,           -- 用户/组织标识（避免 hard FK）
    rating      INTEGER NOT NULL,        -- 1..5
    comment     TEXT DEFAULT '',
    helpful     INTEGER DEFAULT 0,       -- 被点赞次数
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),
    updated_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now')),
    UNIQUE(skill_name, user_id)          -- 一人一评
);
CREATE INDEX IF NOT EXISTS idx_skill_ratings_name ON skill_ratings(skill_name);

CREATE TABLE IF NOT EXISTS skill_comments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_name  TEXT NOT NULL,
    user_id     TEXT NOT NULL,
    body        TEXT NOT NULL,
    helpful     INTEGER DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_skill_comments_name ON skill_comments(skill_name);
"""


class SkillMarket:
    """Skill market — user ratings, comments, helpful votes.

    Usage::

        market = SkillMarket()
        market.rate(skill_name="web_search", user_id="u1", rating=5,
                    comment="非常好用，速度快！")
        stats = market.get_stats("web_search")
        # → {"avg_rating": 4.5, "rating_count": 10, "5": 6, "4": 2, ...}

        market.add_comment("web_search", "u2", "已稳定使用半年")
        market.vote_helpful("web_search", comment_id=3)
    """

    def __init__(self, db_path: str | Path = "~/.gleanchwah/data/skill_ratings.db") -> None:
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SKILL_RATINGS_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            if self._conn:
                self._conn.close()
                self._conn = None

    # ── Ratings (one per user per skill) ──────────────────────────────────

    def rate(self, skill_name: str, user_id: str, rating: int, comment: str = "") -> int:
        """Submit or update a rating for a skill.

        Args:
            skill_name: Target skill.
            user_id: User identifier (email/org id/etc).
            rating: 1..5.
            comment: Optional comment text.

        Returns:
            The rating record id.
        """
        if not 1 <= rating <= 5:
            raise ValueError(f"rating must be 1..5, got {rating}")
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO skill_ratings (skill_name, user_id, rating, comment, updated_at)
                   VALUES (?, ?, ?, ?, strftime('%Y-%m-%d %H:%M:%f', 'now'))
                   ON CONFLICT(skill_name, user_id) DO UPDATE SET
                     rating=excluded.rating,
                     comment=excluded.comment,
                     updated_at=strftime('%Y-%m-%d %H:%M:%f', 'now')""",
                (skill_name, user_id, rating, comment),
            )
            self._conn.commit()
            return cur.lastrowid

    def get_rating(self, skill_name: str, user_id: str) -> dict[str, Any] | None:
        """Get a specific user's rating for a skill."""
        row = self._conn.execute(
            "SELECT * FROM skill_ratings WHERE skill_name=? AND user_id=?",
            (skill_name, user_id),
        ).fetchone()
        return dict(row) if row else None

    def get_stats(self, skill_name: str) -> dict[str, Any]:
        """Get aggregated stats for a skill."""
        rows = self._conn.execute(
            "SELECT rating, COUNT(*) as cnt FROM skill_ratings WHERE skill_name=? GROUP BY rating",
            (skill_name,),
        ).fetchall()
        if not rows:
            return {
                "skill_name": skill_name,
                "avg_rating": 0.0,
                "rating_count": 0,
                "distribution": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0},
            }
        distribution = {str(r): 0 for r in range(1, 6)}
        total = 0
        weighted_sum = 0
        for row in rows:
            cnt = row["cnt"]
            rating = row["rating"]
            distribution[str(rating)] = cnt
            total += cnt
            weighted_sum += rating * cnt
        return {
            "skill_name": skill_name,
            "avg_rating": round(weighted_sum / total, 2) if total else 0.0,
            "rating_count": total,
            "distribution": distribution,
        }

    def list_ratings(
        self, skill_name: str, limit: int = 20, min_rating: int = 0
    ) -> list[dict[str, Any]]:
        """List individual ratings (newest first)."""
        rows = self._conn.execute(
            "SELECT * FROM skill_ratings WHERE skill_name=? AND rating >= ? "
            "ORDER BY updated_at DESC LIMIT ?",
            (skill_name, min_rating, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Comments ──────────────────────────────────────────────────────────

    def add_comment(self, skill_name: str, user_id: str, body: str) -> int:
        """Add a free-text comment (does not require rating)."""
        if not body or not body.strip():
            raise ValueError("comment body cannot be empty")
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO skill_comments (skill_name, user_id, body) VALUES (?, ?, ?)",
                (skill_name, user_id, body.strip()),
            )
            self._conn.commit()
            return cur.lastrowid

    def list_comments(
        self, skill_name: str, limit: int = 50, order_by: str = "newest"
    ) -> list[dict[str, Any]]:
        """List comments for a skill.

        Args:
            order_by: "newest" | "oldest" | "helpful"
        """
        order_clauses = {
            "newest": "created_at DESC",
            "oldest": "created_at ASC",
            "helpful": "helpful DESC, created_at DESC",
        }
        order = order_clauses.get(order_by, "created_at DESC")
        rows = self._conn.execute(
            f"SELECT * FROM skill_comments WHERE skill_name=? ORDER BY {order} LIMIT ?",
            (skill_name, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def vote_helpful(self, skill_name: str, comment_id: int) -> bool:
        """Increment the 'helpful' counter on a comment."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE skill_comments SET helpful = helpful + 1 WHERE id=? AND skill_name=?",
                (comment_id, skill_name),
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ── Cross-skill analytics ────────────────────────────────────────────

    def top_skills(self, limit: int = 10, min_ratings: int = 3) -> list[dict[str, Any]]:
        """Top-rated skills across the market.

        Returns:
            [{skill_name, avg_rating, rating_count}, ...]
        """
        rows = self._conn.execute(
            """SELECT skill_name,
                      ROUND(AVG(rating*1.0), 2) as avg_rating,
                      COUNT(*) as rating_count
               FROM skill_ratings
               GROUP BY skill_name
               HAVING COUNT(*) >= ?
               ORDER BY avg_rating DESC, rating_count DESC
               LIMIT ?""",
            (min_ratings, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def full_report(self, skill_name: str) -> dict[str, Any]:
        """Combined report: stats + ratings + comments."""
        stats = self.get_stats(skill_name)
        ratings = self.list_ratings(skill_name, limit=5)
        comments = self.list_comments(skill_name, limit=10)
        return {
            "stats": stats,
            "recent_ratings": ratings,
            "recent_comments": comments,
        }


# ── Exports ────────────────────────────────────────────────────────────────
# SkillMarket complements SkillSystem: registry vs. community feedback.
__all__ = ["SkillSystem", "SkillMarket"]  # noqa: F822
