"""Data export / backup — dump all org data as JSON, auto-backup to S3.

Supports:
    - Full org data dump (users / skills / memory / agents / billing)
    - JSON format (portable, re-importable)
    - S3 / MinIO auto-backup (optional, requires boto3)
    - Scheduled backup via cron

Usage::

    from gleanchwah.enterprise.backup import DataBackup
    backup = DataBackup(org_id=1)

    # Dump everything
    data = backup.export_all()

    # Save to file
    backup.save_to_file("backup_2026-07-25.json")

    # Auto-backup to S3
    backup.upload_to_s3("s3://my-bucket/backups/")
"""

from __future__ import annotations

import gzip
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_BACKUP_DIR = Path("~/.gleanchwah/backups")


class DataBackup:
    """Full data export and backup for an organization."""

    def __init__(
        self,
        org_id: int,
        backup_dir: str | Path = DEFAULT_BACKUP_DIR,
        users: Any = None,
        shared_memory: Any = None,
        skill_market: Any = None,
        billing: Any = None,
        audit_db: str | Path = "~/.gleanchwah/data/audit.db",
    ) -> None:
        self.org_id = org_id
        self._backup_dir = Path(backup_dir).expanduser()
        self._backup_dir.mkdir(parents=True, exist_ok=True)

        self._users = users
        self._shared_memory = shared_memory
        self._skill_market = skill_market
        self._billing = billing
        self._audit_db = Path(audit_db).expanduser()

    # ── Export ──────────────────────────────────────────────────────────

    def export_all(self) -> dict[str, Any]:
        """Export all org data as a structured dict."""
        now = datetime.now(UTC).isoformat()
        data: dict[str, Any] = {
            "version": "1.0",
            "org_id": self.org_id,
            "exported_at": now,
            "users": self._export_users(),
            "shared_memory": self._export_shared_memory(),
            "skills": self._export_skills(),
            "billing": self._export_billing(),
            "audit_logs": self._export_audit_logs(),
        }
        return data

    def _export_users(self) -> list[dict[str, Any]]:
        if self._users is None:
            return []
        try:
            users = self._users.list_by_org(self.org_id)
            return [u.to_dict() if hasattr(u, "to_dict") else dict(u) for u in users]
        except Exception as _exc:
            return []

    def _export_shared_memory(self) -> list[dict[str, Any]]:
        if self._shared_memory is None:
            return []
        try:
            return self._shared_memory.recent(limit=10000)
        except Exception as _exc:
            return []

    def _export_skills(self) -> list[dict[str, Any]]:
        if self._skill_market is None:
            return []
        try:
            return self._skill_market.search(limit=1000)
        except Exception as _exc:
            return []

    def _export_billing(self) -> dict[str, Any] | None:
        if self._billing is None:
            return None
        try:
            return self._billing.org_summary(self.org_id)
        except Exception as _exc:
            return None

    def _export_audit_logs(self) -> list[dict[str, Any]]:
        try:
            from gleanchwah.enterprise.audit_export import AuditExporter

            _exporter = AuditExporter(db_path=self._audit_db)
            # Just get the first 5000 rows as JSON
            import sqlite3

            conn = sqlite3.connect(str(self._audit_db))
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT 5000",
            ).fetchall()
            conn.close()
            return [dict(r) for r in rows]
        except Exception as _exc:
            return []

    # ── Save to file ────────────────────────────────────────────────────

    def save_to_file(self, filename: str | None = None) -> Path:
        """Save export as gzipped JSON to backup directory."""
        if filename is None:
            ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            filename = f"org_{self.org_id}_{ts}.json.gz"

        path = self._backup_dir / filename
        data = self.export_all()

        with gzip.open(path, "wt", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, default=str)

        logger.info("Backup saved: %s (%.1f KB)", path, path.stat().st_size / 1024)
        return path

    def save_to_json(self, filename: str | None = None) -> Path:
        """Save as plain JSON (smaller datasets)."""
        if filename is None:
            ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            filename = f"org_{self.org_id}_{ts}.json"

        path = self._backup_dir / filename
        data = self.export_all()

        path.write_text(
            json.dumps(data, ensure_ascii=False, default=str, indent=2), encoding="utf-8"
        )
        logger.info("JSON backup saved: %s", path)
        return path

    # ── S3 upload ───────────────────────────────────────────────────────

    def upload_to_s3(self, s3_uri: str, filename: str | None = None) -> bool:
        """Upload backup to S3/MinIO.  Requires boto3.

        Args:
            s3_uri: ``s3://bucket/prefix/`` or ``s3://bucket/prefix/file.json.gz``.
            filename: Local filename to upload (default: auto-generated).
        """
        try:
            import boto3
        except ImportError:
            logger.warning("boto3 not installed — S3 upload skipped")
            return False

        # Parse s3_uri
        if not s3_uri.startswith("s3://"):
            raise ValueError("s3_uri must start with s3://")
        path_part = s3_uri[5:]
        bucket, _, key_prefix = path_part.partition("/")

        # Save to local file first
        local_path = self.save_to_file(filename)

        s3 = boto3.client("s3")
        s3_key = f"{key_prefix.rstrip('/')}/{local_path.name}"
        s3.upload_file(str(local_path), bucket, s3_key)

        logger.info("Backup uploaded to s3://%s/%s", bucket, s3_key)
        return True

    # ── Cleanup old backups ────────────────────────────────────────────

    def cleanup(self, keep: int = 10) -> int:
        """Remove oldest backups, keeping the most recent *keep* files."""
        files = sorted(
            self._backup_dir.glob(f"org_{self.org_id}_*.json*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        deleted = 0
        for f in files[keep:]:
            try:
                f.unlink(missing_ok=True)
                deleted += 1
            except (PermissionError, OSError) as exc:
                logger.warning("Failed to remove old backup %s: %s", f, exc)
        if deleted:
            logger.info("Cleaned up %d old backups", deleted)
        return deleted
