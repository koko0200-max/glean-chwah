"""Nudge — user feedback loop for auto-generated skills."""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gleanchwah.types import Skill, SkillSource, SkillState

logger = logging.getLogger(__name__)

NUDGE_DB = Path(__file__).resolve().parent.parent / "data" / "nudge.db"

# Status values for skill proposals.
PENDING = "pending"
ACCEPTED = "accepted"
REJECTED = "rejected"
MODIFIED = "modified"


class Nudge:
    """Manages the user feedback loop for auto-generated (crystallized) skills.

    When the learning loop produces a new skill, the Nudge system:

    1. **Proposes** the skill to the user (persisting it as pending).
    2. Lets the user **accept**, **reject**, or **modify** it.
    3. On accept: activates the skill in the ``SkillSystem`` permanently.
    4. On reject: archives the skill.
    5. On modify: applies user-specified changes before activation.

    All proposals are stored in a SQLite table ``skill_proposals``.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        """Initialize the Nudge system.

        Args:
            db_path: Path to the SQLite database. Defaults to
                ``<package_root>/data/nudge.db``.
        """
        self._db_path = Path(db_path or NUDGE_DB)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    # ── Connection management ──────────────────────────────────────────

    @property
    def conn(self) -> sqlite3.Connection:
        """Return the active SQLite connection (lazy-open)."""
        if self._conn is None:
            self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def close(self) -> None:
        """Close the database connection."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # ── Schema ─────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        """Create the ``skill_proposals`` table if it does not exist."""
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS skill_proposals (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                skill_name  TEXT NOT NULL UNIQUE,
                description TEXT NOT NULL DEFAULT '',
                instructions TEXT NOT NULL DEFAULT '',
                category    TEXT NOT NULL DEFAULT 'general',
                version     TEXT NOT NULL DEFAULT '1.0.0',
                source      TEXT NOT NULL DEFAULT 'crystal',
                state       TEXT NOT NULL DEFAULT 'pending',
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL,
                feedback    TEXT
            )
            """,
        )
        self.conn.commit()

    # ── Propose ────────────────────────────────────────────────────────

    def propose(self, skill: Skill) -> int:
        """Record a new skill proposal and return its database ID.

        The skill is stored with state ``pending``. If a proposal with
        the same ``skill.name`` already exists, it is updated instead.

        Args:
            skill: The skill to propose.

        Returns:
            The proposal's database row ID.
        """
        now = datetime.now(UTC).isoformat()
        row = self.conn.execute(
            "SELECT id FROM skill_proposals WHERE skill_name = ?",
            (skill.name,),
        ).fetchone()

        if row:
            # Update existing proposal
            self.conn.execute(
                """
                UPDATE skill_proposals
                SET description = ?, instructions = ?, category = ?,
                    version = ?, source = ?, updated_at = ?
                WHERE skill_name = ?
                """,
                (
                    skill.description,
                    skill.instructions,
                    skill.category,
                    skill.version,
                    skill.source.value,
                    now,
                    skill.name,
                ),
            )
            proposal_id = row["id"]
            logger.debug("Updated proposal for skill '%s' (id=%d)", skill.name, proposal_id)
        else:
            # Insert new proposal
            cursor = self.conn.execute(
                """
                INSERT INTO skill_proposals
                    (skill_name, description, instructions, category,
                     version, source, state, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    skill.name,
                    skill.description,
                    skill.instructions,
                    skill.category,
                    skill.version,
                    skill.source.value,
                    PENDING,
                    now,
                    now,
                ),
            )
            proposal_id = cursor.lastrowid
            logger.debug(
                "Proposed new skill '%s' (id=%d) — awaiting user decision",
                skill.name,
                proposal_id,
            )

        self.conn.commit()
        return proposal_id

    # ── Accept ─────────────────────────────────────────────────────────

    def accept(self, skill_name: str, skill_system: Any) -> bool:
        """Accept a pending skill proposal and activate it permanently.

        The proposal state is set to ``accepted``, and the skill is
        activated in the provided ``SkillSystem``.

        Args:
            skill_name: Name of the skill to accept.
            skill_system: A ``SkillSystem`` instance to activate the skill in.

        Returns:
            ``True`` if the proposal was found and accepted.
        """
        proposal = self._get_proposal(skill_name)
        if proposal is None:
            logger.warning("No pending proposal for skill '%s'", skill_name)
            return False

        now = datetime.now(UTC).isoformat()
        self.conn.execute(
            "UPDATE skill_proposals SET state = ?, updated_at = ? WHERE skill_name = ?",
            (ACCEPTED, now, skill_name),
        )
        self.conn.commit()

        # Activate in SkillSystem if it exists there
        if hasattr(skill_system, "activate"):
            skill_system.activate(skill_name)

        logger.debug("Skill '%s' accepted by user", skill_name)
        return True

    # ── Reject ─────────────────────────────────────────────────────────

    def reject(self, skill_name: str, skill_system: Any) -> bool:
        """Reject a pending skill proposal and archive the skill.

        The proposal state is set to ``rejected``, and the skill is
        archived in the provided ``SkillSystem``.

        Args:
            skill_name: Name of the skill to reject.
            skill_system: A ``SkillSystem`` instance to archive the skill in.

        Returns:
            ``True`` if the proposal was found and rejected.
        """
        proposal = self._get_proposal(skill_name)
        if proposal is None:
            logger.warning("No pending proposal for skill '%s'", skill_name)
            return False

        now = datetime.now(UTC).isoformat()
        self.conn.execute(
            "UPDATE skill_proposals SET state = ?, updated_at = ? WHERE skill_name = ?",
            (REJECTED, now, skill_name),
        )
        self.conn.commit()

        # Archive in SkillSystem if it exists there
        if hasattr(skill_system, "archive"):
            skill_system.archive(skill_name)

        logger.debug("Skill '%s' rejected by user", skill_name)
        return True

    # ── Modify ─────────────────────────────────────────────────────────

    def modify(
        self,
        skill_name: str,
        modifications: dict[str, Any],
        skill_system: Any,
    ) -> Skill | None:
        """Apply user modifications to a pending skill proposal.

        The proposal state is set to ``modified``, and the skill is
        registered in the ``SkillSystem`` with the applied changes.

        Args:
            skill_name: Name of the skill to modify.
            modifications: Dictionary of fields to change. Supported keys:
                ``description``, ``instructions``, ``category``, ``version``.
            skill_system: A ``SkillSystem`` instance.

        Returns:
            The updated ``Skill`` object, or ``None`` if the proposal
            was not found.
        """
        proposal = self._get_proposal(skill_name)
        if proposal is None:
            logger.warning("No pending proposal for skill '%s'", skill_name)
            return None

        # Merge modifications
        description = modifications.get("description", proposal["description"])
        instructions = modifications.get("instructions", proposal["instructions"])
        category = modifications.get("category", proposal["category"])
        version = modifications.get("version", proposal["version"])

        now = datetime.now(UTC).isoformat()
        self.conn.execute(
            """
            UPDATE skill_proposals
            SET description = ?, instructions = ?, category = ?,
                version = ?, state = ?, updated_at = ?,
                feedback = ?
            WHERE skill_name = ?
            """,
            (
                description,
                instructions,
                category,
                version,
                MODIFIED,
                now,
                json.dumps(modifications, ensure_ascii=False),
                skill_name,
            ),
        )
        self.conn.commit()

        # Build and register the modified skill
        skill = Skill(
            name=skill_name,
            description=description,
            source=SkillSource.crystallized,
            state=SkillState.active,
            instructions=instructions,
            category=category,
            version=version,
        )

        if hasattr(skill_system, "add"):
            skill_system.add(skill)

        logger.debug("Skill '%s' modified and activated per user request", skill_name)
        return skill

    # ── Query ──────────────────────────────────────────────────────────

    def pending(self) -> list[dict[str, Any]]:
        """Return all proposals with state ``pending``.

        Returns:
            A list of dictionaries, each containing all columns from
            the ``skill_proposals`` table.
        """
        rows = self.conn.execute(
            "SELECT * FROM skill_proposals WHERE state = ? ORDER BY created_at DESC",
            (PENDING,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_proposal(self, skill_name: str) -> dict[str, Any] | None:
        """Retrieve a single proposal by skill name.

        Args:
            skill_name: The skill name to look up.

        Returns:
            A dictionary of the proposal, or ``None``.
        """
        return self._get_proposal(skill_name)

    # ── Internal helpers ───────────────────────────────────────────────

    def _get_proposal(self, skill_name: str) -> dict[str, Any] | None:
        """Fetch a proposal row by skill name."""
        row = self.conn.execute(
            "SELECT * FROM skill_proposals WHERE skill_name = ?",
            (skill_name,),
        ).fetchone()
        return dict(row) if row else None
