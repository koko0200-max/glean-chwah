"""Usage billing — token tracking and quota management.

Tracks LLM token consumption per user/org and enforces quotas.

Storage: ``usage_billing.db``

Usage::

    from gleanchwah.enterprise.billing import BillingManager

    bm = BillingManager()
    bm.record(user_id=1, org_id=1, provider="deepseek", model="deepseek-chat",
              prompt_tokens=1500, completion_tokens=800, duration_ms=3200)

    quota = bm.get_quota(org_id=1)  # → {"used": 2300, "limit": 1000000, "reset_at": "..."}

    if bm.check_quota(org_id=1, tokens_needed=5000):
        ...  # proceed with LLM call
    else:
        raise HTTPException(429, "Quota exceeded")
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

logger = logging.getLogger(__name__)

DEFAULT_BILLING_DB = Path("~/.gleanchwah/data/usage_billing.db")
DEFAULT_MONTHLY_QUOTA = 1_000_000  # 1M tokens/month per org


class BillingManager:
    """Token usage tracking and quota enforcement."""

    def __init__(
        self,
        db_path: str | Path = DEFAULT_BILLING_DB,
        default_quota: int = DEFAULT_MONTHLY_QUOTA,
    ) -> None:
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._default_quota = default_quota
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
        return self._conn

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ── Schema ──────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS token_usage (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id         INTEGER NOT NULL,
                org_id          INTEGER NOT NULL,
                provider        TEXT NOT NULL,
                model           TEXT NOT NULL,
                prompt_tokens   INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                duration_ms     INTEGER DEFAULT 0,
                created_at      TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS quotas (
                org_id          INTEGER PRIMARY KEY,
                monthly_limit   INTEGER NOT NULL DEFAULT 1000000,
                reset_day       INTEGER NOT NULL DEFAULT 1,
                updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_token_usage_org_date
                ON token_usage(org_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_token_usage_user
                ON token_usage(user_id, created_at);
        """)
        self.conn.commit()

    # ── Record usage ────────────────────────────────────────────────────

    def record(
        self,
        user_id: int,
        org_id: int,
        provider: str,
        model: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        duration_ms: int = 0,
    ) -> int:
        """Record a token usage event.  Returns record ID."""
        cur = self.conn.execute(
            "INSERT INTO token_usage (user_id, org_id, provider, model, "
            "prompt_tokens, completion_tokens, duration_ms) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, org_id, provider, model, prompt_tokens, completion_tokens, duration_ms),
        )
        self.conn.commit()
        return cast(int, cur.lastrowid)

    # ── Quota management ────────────────────────────────────────────────

    def set_quota(self, org_id: int, monthly_limit: int, reset_day: int = 1) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO quotas (org_id, monthly_limit, reset_day, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (org_id, monthly_limit, reset_day, datetime.now(UTC).isoformat()),
        )
        self.conn.commit()

    def get_quota(self, org_id: int) -> dict[str, Any]:
        """Return quota info: used, limit, remaining, reset_at."""
        now = datetime.now(UTC)

        # Get limit
        quota_row = self.conn.execute(
            "SELECT monthly_limit, reset_day FROM quotas WHERE org_id = ?",
            (org_id,),
        ).fetchone()

        limit = quota_row["monthly_limit"] if quota_row else self._default_quota
        reset_day = quota_row["reset_day"] if quota_row else 1

        # Current billing cycle start
        if now.day < reset_day:
            # Still in last month's billing cycle
            if now.month == 1:
                month_start = now.replace(year=now.year - 1, month=12, day=reset_day)
            else:
                month_start = now.replace(month=now.month - 1, day=reset_day)
        else:
            month_start = now.replace(day=reset_day)

        month_start_str = month_start.strftime("%Y-%m-%d %H:%M:%S")

        # Total tokens this period
        used = self.conn.execute(
            "SELECT COALESCE(SUM(prompt_tokens + completion_tokens), 0) as total "
            "FROM token_usage WHERE org_id = ? AND created_at >= ?",
            (org_id, month_start_str),
        ).fetchone()["total"]

        next_reset = (month_start + timedelta(days=32)).replace(day=reset_day)

        return {
            "used": used,
            "limit": limit,
            "remaining": max(0, limit - used),
            "percent": round(used / limit * 100, 1) if limit > 0 else 100,
            "reset_at": next_reset.isoformat()[:10],
        }

    def check_quota(self, org_id: int, tokens_needed: int = 1) -> bool:
        """Check if org has quota for *tokens_needed* more tokens."""
        quota = self.get_quota(org_id)
        return quota["remaining"] >= tokens_needed

    # ── Usage reports ───────────────────────────────────────────────────

    def monthly_summary(self, org_id: int, year: int, month: int) -> list[dict[str, Any]]:
        """Daily token usage for a month."""
        start = f"{year}-{month:02d}-01"
        end = f"{year + 1}-01-01" if month == 12 else f"{year}-{month + 1:02d}-01"

        rows = self.conn.execute(
            "SELECT DATE(created_at) as day, "
            "SUM(prompt_tokens) as prompt, SUM(completion_tokens) as completion, "
            "COUNT(*) as calls "
            "FROM token_usage WHERE org_id = ? AND created_at >= ? AND created_at < ? "
            "GROUP BY day ORDER BY day",
            (org_id, start, end),
        ).fetchall()
        return [dict(r) for r in rows]

    def top_users(self, org_id: int, limit: int = 10) -> list[dict[str, Any]]:
        """Top token consumers in the org."""
        rows = self.conn.execute(
            "SELECT user_id, SUM(prompt_tokens + completion_tokens) as total_tokens, COUNT(*) as calls "
            "FROM token_usage WHERE org_id = ? GROUP BY user_id ORDER BY total_tokens DESC LIMIT ?",
            (org_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def org_summary(self, org_id: int) -> dict[str, Any]:
        """Lifetime summary for an org."""
        row = self.conn.execute(
            "SELECT COUNT(*) as total_calls, "
            "SUM(prompt_tokens) as total_prompt, "
            "SUM(completion_tokens) as total_completion "
            "FROM token_usage WHERE org_id = ?",
            (org_id,),
        ).fetchone()
        quota = self.get_quota(org_id)
        return {
            "total_calls": row["total_calls"] or 0,
            "total_prompt_tokens": row["total_prompt"] or 0,
            "total_completion_tokens": row["total_completion"] or 0,
            "total_tokens": (row["total_prompt"] or 0) + (row["total_completion"] or 0),
            "quota_used_pct": quota["percent"],
            "quota_remaining": quota["remaining"],
        }
