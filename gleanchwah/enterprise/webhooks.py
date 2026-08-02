"""Webhook notification — push alerts to 企业微信/钉钉/飞书/Slack.

Supports multiple webhook destinations per org.  Each destination has
a URL and a list of event types it subscribes to.

Event types:
    - anomaly.detected  —  supply chain anomaly alert
    - quota.warning     —  billing quota at 80%+
    - quota.exceeded    —  billing quota exceeded
    - skill.published   —  new skill in org marketplace
    - user.joined       —  new member joined org
    - backup.completed  —  backup successful (or failed)

Outbound payloads are signed with an HMAC-SHA256 signature when a
``signing_secret`` is configured, so receivers can verify authenticity.

Usage::

    from gleanchwah.enterprise.webhooks import WebhookManager
    wh = WebhookManager(org_id=1, signing_secret=os.environ["GLEANCHWAH_WEBHOOK_SECRET"])

    # Register a webhook
    wh.register("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx",
                events=["anomaly.detected", "quota.warning"])

    # Send notification
    await wh.notify("anomaly.detected", {
        "base": "广东", "severity": "high", "shortage_rate": 32.5,
    })
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

logger = logging.getLogger(__name__)

DEFAULT_WEBHOOK_DB = Path("~/.gleanchwah/data/webhooks.db")


def sign_payload(secret: str, payload: str) -> str:
    """Return a ``sha256=<hmac>`` signature for a webhook payload."""
    digest = hmac.new(
        secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


def verify_signature(secret: str, payload: str, header_value: str | None) -> bool:
    """Constant-time verification of a ``sha256=...`` signature header.

    Returns ``False`` for a missing header so callers fail closed.
    """
    if not header_value:
        return False
    expected = sign_payload(secret, payload)
    return hmac.compare_digest(expected, header_value)


class WebhookManager:
    """Webhook registration and delivery for org notifications."""

    def __init__(
        self,
        org_id: int,
        db_path: str | Path = DEFAULT_WEBHOOK_DB,
        signing_secret: str | None = None,
    ) -> None:
        self.org_id = org_id
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._signing_secret = signing_secret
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

    @classmethod
    def verify_inbound(cls, secret: str, raw_body: str, signature_header: str | None) -> bool:
        """Verify the signature of an *incoming* webhook (external system → us)."""
        return verify_signature(secret, raw_body, signature_header)

    # ── Schema ──────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS webhooks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                org_id      INTEGER NOT NULL,
                url         TEXT NOT NULL,
                events_json TEXT NOT NULL DEFAULT '[]',
                enabled     INTEGER NOT NULL DEFAULT 1,
                description TEXT DEFAULT '',
                created_at  TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS webhook_deliveries (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                webhook_id  INTEGER NOT NULL,
                event       TEXT NOT NULL,
                payload     TEXT NOT NULL,
                status      TEXT NOT NULL DEFAULT 'pending',
                response    TEXT DEFAULT '',
                delivered_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
        """)
        self.conn.commit()

    # ── Register / list ─────────────────────────────────────────────────

    def register(
        self, url: str, events: list[str], description: str = "", enabled: bool = True
    ) -> int:
        """Add a webhook.  Returns webhook ID."""
        cur = self.conn.execute(
            "INSERT INTO webhooks (org_id, url, events_json, enabled, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (self.org_id, url, json.dumps(events), int(enabled), description),
        )
        self.conn.commit()
        whid = cast(int, cur.lastrowid)
        logger.debug("Webhook %d registered for org %d: %s events", whid, self.org_id, events)
        return whid

    def list_all(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM webhooks WHERE org_id = ?",
            (self.org_id,),
        ).fetchall()
        results = []
        for r in rows:
            d = dict(r)
            d["events"] = json.loads(d["events_json"])
            del d["events_json"]
            results.append(d)
        return results

    def delete(self, webhook_id: int) -> bool:
        self.conn.execute(
            "DELETE FROM webhooks WHERE id = ? AND org_id = ?",
            (webhook_id, self.org_id),
        )
        self.conn.commit()
        return self.conn.total_changes > 0

    def toggle(self, webhook_id: int, enabled: bool) -> None:
        self.conn.execute(
            "UPDATE webhooks SET enabled = ? WHERE id = ? AND org_id = ?",
            (int(enabled), webhook_id, self.org_id),
        )
        self.conn.commit()

    # ── Notify ──────────────────────────────────────────────────────────

    async def notify(self, event: str, data: dict[str, Any]) -> int:
        """Send *event* to all webhooks subscribed to it.  Returns count sent.

        Delivery is non-blocking per destination but parallel across all.
        """
        rows = self.conn.execute(
            "SELECT id, url, events_json FROM webhooks WHERE org_id = ? AND enabled = 1",
            (self.org_id,),
        ).fetchall()

        targets = []
        for r in rows:
            events = json.loads(r["events_json"])
            if event in events or "*" in events:
                targets.append((r["id"], r["url"]))

        if not targets:
            return 0

        payload = {
            "event": event,
            "org_id": self.org_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "data": data,
        }

        tasks = [self._deliver(whid, url, event, payload) for whid, url in targets]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        sent = sum(1 for r in results if r is True)
        errors = sum(1 for r in results if isinstance(r, Exception))
        if errors:
            logger.warning("Webhook delivery: %d sent, %d errors", sent, errors)
        return sent

    async def _deliver(self, whid: int, url: str, event: str, payload: dict) -> bool:
        """Deliver to a single webhook URL.

        Returns ``True`` ONLY on a real successful delivery (HTTP 2xx).
        Import errors (dev mode) and real network/HTTP failures are
        reported as failures and never masked as success.  When a
        ``signing_secret`` is configured the payload is HMAC-signed via the
        ``X-Glean-Signature`` header.
        """
        payload_json = json.dumps(payload, ensure_ascii=False, default=str)
        status = "failed"
        response = ""

        try:
            import httpx
        except ImportError:
            # Dev fallback: httpx not installed → record as skipped, not success.
            logger.debug("httpx not installed; skipping real delivery for webhook %d", whid)
            status = "skipped"
            response = "httpx not installed (dev mode)"
            self.conn.execute(
                "INSERT INTO webhook_deliveries (webhook_id, event, payload, status, response) "
                "VALUES (?, ?, ?, ?, ?)",
                (whid, event, payload_json, status, response),
            )
            self.conn.commit()
            return False

        headers = {"Content-Type": "application/json"}
        if self._signing_secret:
            headers["X-Glean-Signature"] = sign_payload(self._signing_secret, payload_json)

        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.post(url, content=payload_json, headers=headers)
                status = "success" if 200 <= resp.status_code < 300 else "failed"
                response = f"{resp.status_code}: {resp.text[:200]}"
        except Exception as exc:  # DNS / connection / timeout are real failures
            logger.warning("Webhook %d delivery error: %s", whid, exc)
            status = "failed"
            response = f"error: {exc}"

        self.conn.execute(
            "INSERT INTO webhook_deliveries (webhook_id, event, payload, status, response) "
            "VALUES (?, ?, ?, ?, ?)",
            (whid, event, payload_json, status, response),
        )
        self.conn.commit()

        if status == "success":
            return True
        logger.warning("Webhook %d delivery failed: %s", whid, response[:80])
        return False

    def recent_deliveries(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM webhook_deliveries WHERE webhook_id IN "
            "(SELECT id FROM webhooks WHERE org_id = ?) "
            "ORDER BY delivered_at DESC LIMIT ?",
            (self.org_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
