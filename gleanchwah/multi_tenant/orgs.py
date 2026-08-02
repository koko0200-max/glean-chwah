"""Multi-tenant organization management.

Provides:
    - Org create/update/delete
    - Member invite (by email) / join / leave
    - Role assignment (admin / member / viewer)
    - Default org auto-created on first startup
"""

from __future__ import annotations

import logging
import secrets
import sqlite3
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

logger = logging.getLogger(__name__)

DEFAULT_DB = Path("~/.gleanchwah/data/gleanchwah_users.db").expanduser()

# In-memory invite store (dev mode; in prod, store in DB)
_invite_store: dict[str, dict[str, Any]] = {}
INVITE_EXPIRY_S = 86400 * 7  # 7 days


@dataclass
class Organization:
    id: int
    name: str
    slug: str
    created_at: str = ""
    member_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "created_at": self.created_at,
            "member_count": self.member_count,
        }


class OrgManager:
    """Manages organizations and memberships."""

    def __init__(self, db_path: str | Path = DEFAULT_DB) -> None:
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

    # ── Schema ───────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS orgs (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                name       TEXT    NOT NULL,
                slug       TEXT    NOT NULL UNIQUE,
                created_at TEXT    NOT NULL DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS org_members (
                org_id     INTEGER NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
                user_id    INTEGER NOT NULL,
                role       TEXT    NOT NULL DEFAULT 'member',
                joined_at  TEXT    NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (org_id, user_id)
            );
        """)
        self.conn.commit()

        # Create default org if empty
        if self.conn.execute("SELECT COUNT(*) FROM orgs").fetchone()[0] == 0:
            self.conn.execute(
                "INSERT INTO orgs (name, slug) VALUES (?, ?)",
                ("默认组织", "default"),
            )
            self.conn.commit()
            logger.debug("Default org created (id=1, slug=default)")

    # ── CRUD ─────────────────────────────────────────────────────────────

    def create(self, name: str, slug: str | None = None) -> Organization:
        slug = slug or _slugify(name)
        now = datetime.now(UTC).isoformat()
        cur = self.conn.execute(
            "INSERT INTO orgs (name, slug, created_at) VALUES (?, ?, ?)",
            (name, slug, now),
        )
        self.conn.commit()
        org_id = cast(int, cur.lastrowid)
        logger.debug("Org created: id=%d name=%s slug=%s", org_id, name, slug)
        return Organization(id=org_id, name=name, slug=slug, created_at=now)

    def get(self, org_id: int) -> Organization | None:
        row = self.conn.execute(
            "SELECT o.*, COUNT(om.user_id) as member_count "
            "FROM orgs o LEFT JOIN org_members om ON o.id = om.org_id "
            "WHERE o.id = ? GROUP BY o.id",
            (org_id,),
        ).fetchone()
        if row is None:
            return None
        return Organization(
            id=row["id"],
            name=row["name"],
            slug=row["slug"],
            created_at=row["created_at"],
            member_count=row["member_count"],
        )

    def get_by_slug(self, slug: str) -> Organization | None:
        row = self.conn.execute("SELECT * FROM orgs WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            return None
        return Organization(
            id=row["id"], name=row["name"], slug=row["slug"], created_at=row["created_at"]
        )

    def list_all(self) -> list[Organization]:
        rows = self.conn.execute(
            "SELECT o.*, COUNT(om.user_id) as member_count FROM orgs o "
            "LEFT JOIN org_members om ON o.id = om.org_id GROUP BY o.id",
        ).fetchall()
        return [
            Organization(
                id=r["id"],
                name=r["name"],
                slug=r["slug"],
                created_at=r["created_at"],
                member_count=r["member_count"],
            )
            for r in rows
        ]

    # ── Members ──────────────────────────────────────────────────────────

    def add_member(self, org_id: int, user_id: int, role: str = "member") -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO org_members (org_id, user_id, role, joined_at) "
            "VALUES (?, ?, ?, ?)",
            (org_id, user_id, role, datetime.now(UTC).isoformat()),
        )
        self.conn.commit()
        logger.debug("User %d added to org %d as %s", user_id, org_id, role)

    def remove_member(self, org_id: int, user_id: int) -> None:
        self.conn.execute(
            "DELETE FROM org_members WHERE org_id = ? AND user_id = ?",
            (org_id, user_id),
        )
        self.conn.commit()

    def get_members(self, org_id: int) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT user_id, role, joined_at FROM org_members WHERE org_id = ? ORDER BY joined_at",
            (org_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_user_role(self, org_id: int, user_id: int) -> str | None:
        row = self.conn.execute(
            "SELECT role FROM org_members WHERE org_id = ? AND user_id = ?",
            (org_id, user_id),
        ).fetchone()
        return row["role"] if row else None

    def is_member(self, org_id: int, user_id: int) -> bool:
        return self.get_user_role(org_id, user_id) is not None

    # ── Invites ──────────────────────────────────────────────────────────

    def create_invite(self, org_id: int, email: str, role: str = "member") -> str:
        """Generate an invite token for a new member."""
        token = secrets.token_urlsafe(24)
        _invite_store[token] = {
            "org_id": org_id,
            "email": email.strip().lower(),
            "role": role,
            "expires_at": int(time.time()) + INVITE_EXPIRY_S,
        }
        logger.debug("Invite created: org=%d email=%s role=%s", org_id, email, role)
        return token

    def accept_invite(self, token: str, user_id: int) -> bool:
        """Accept an invite and add the user to the org."""
        entry = _invite_store.pop(token, None)
        if entry is None or time.time() > entry["expires_at"]:
            return False

        self.add_member(entry["org_id"], user_id, entry["role"])
        return True


def _slugify(name: str) -> str:
    """Convert Chinese/English name to a URL-friendly slug."""
    import re

    slug = name.lower().strip()
    # Simple: keep alphanumeric + hyphens, replace spaces with hyphens
    slug = re.sub(r"[^\w\-]", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug.strip("-") or f"org-{secrets.token_hex(4)}"
