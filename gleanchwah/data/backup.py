"""Data Backup Manager — 自动备份 ~/.gleanchwah/ 数据（Phase B 第二批）.

支持：
  - 本地备份：压缩 ~/.gleanchwah/ 到指定目录
  - 保留策略：最近 N 个备份 + 每天 1 个 + 每周 1 个
  - 定时备份：asyncio 后台任务
  - 恢复：从备份还原数据

Usage::

    backup_mgr = BackupManager(data_dir, "D:/backups")
    await backup_mgr.backup()  # 手动备份
    backup_mgr.start_scheduler()  # 启动定时备份（每天 2AM）
    await backup_mgr.restore("backup_2026-07-28.zip")  # 恢复
"""

from __future__ import annotations

import asyncio
import json
import logging
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class BackupRecord:
    """一条备份记录。"""

    filename: str
    created_at: str
    size_bytes: int
    type: str  # "manual" | "scheduled" | "pre_update"
    data_version: int  # schema version at backup time


@dataclass
class BackupConfig:
    """备份配置。"""

    # 本地备份目录
    backup_dir: str = "~/.gleanchwah_backups"

    # 保留策略
    keep_last_n: int = 10  # 保留最近 N 个备份
    keep_daily: int = 7  # 保留最近 N 天的每日备份
    keep_weekly: int = 4  # 保留最近 N 周的每周备份

    # 定时备份
    schedule_enabled: bool = True
    schedule_hour: int = 2  # 每天 2 AM
    schedule_minute: int = 0

    # 压缩级别（0-9）
    compression: int = 6


class BackupManager:
    """数据备份管理器。"""

    def __init__(
        self,
        data_dir: str | Path,
        config: BackupConfig | None = None,
    ):
        self.data_dir = Path(data_dir).expanduser()
        self.config = config or BackupConfig()
        self.backup_dir = Path(self.config.backup_dir).expanduser()
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._metadata_file = self.backup_dir / "backup_metadata.json"
        self._task: asyncio.Task | None = None
        self._running = False

    # ── 备份 ──────────────────────────────────────────────────────────────

    async def backup(
        self,
        backup_type: str = "manual",
        data_version: int | None = None,
    ) -> BackupRecord:
        """执行一次完整备份。

        Args:
            backup_type: "manual" | "scheduled" | "pre_update"
            data_version: schema version（None = 从 schema_migrations 读取）

        Returns:
            BackupRecord
        """
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S_%f")
        filename = f"gleanchwah_backup_{timestamp}.zip"
        zip_path = self.backup_dir / filename

        logger.info("Starting backup: %s (type=%s)", filename, backup_type)

        # 压缩 ~/.gleanchwah/
        with zipfile.ZipFile(
            zip_path,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=self.config.compression,
        ) as zf:
            for file_path in self.data_dir.rglob("*"):
                if file_path.is_file():
                    # 跳过备份目录自身
                    if str(self.backup_dir) in str(file_path):
                        continue
                    # 跳过庞大的模型缓存
                    if any(p in file_path.parts for p in ["__pycache__", ".cache", "node_modules"]):
                        continue
                    arcname = file_path.relative_to(self.data_dir)
                    zf.write(file_path, arcname)

        size_bytes = zip_path.stat().st_size
        record = BackupRecord(
            filename=filename,
            created_at=datetime.now().isoformat(),
            size_bytes=size_bytes,
            type=backup_type,
            data_version=data_version or self._get_data_version(),
        )

        # 保存 metadata
        self._save_metadata(record)
        logger.info("Backup complete: %s (%.1f MB)", filename, size_bytes / 1024 / 1024)

        # 清理旧备份
        await self._cleanup_old_backups()

        return record

    # ── 恢复 ──────────────────────────────────────────────────────────────

    async def restore(self, filename: str, target_dir: str | Path | None = None) -> bool:
        """从备份恢复数据。

        Args:
            filename: 备份文件名（如 "gleanchwah_backup_2026-07-28.zip"）
            target_dir: 恢复目标目录（None = 使用默认 data_dir）

        Returns:
            True if successful
        """
        zip_path = self.backup_dir / filename
        if not zip_path.exists():
            logger.error("Backup not found: %s", zip_path)
            return False

        target = Path(target_dir).expanduser() if target_dir else self.data_dir
        target.mkdir(parents=True, exist_ok=True)

        logger.info("Restoring from: %s → %s", filename, target)

        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(target)
            logger.info("Restore complete: %s", filename)
            return True
        except Exception as e:
            logger.exception("Restore failed: %s", e)
            return False

    # ── 定时备份 ──────────────────────────────────────────────────────────

    def start_scheduler(self) -> None:
        """启动定时备份后台任务。"""
        if not self.config.schedule_enabled:
            logger.info("Scheduled backup disabled")
            return
        if self._running:
            logger.warning("Backup scheduler already running")
            return
        self._running = True
        self._task = asyncio.create_task(self._scheduler_loop())
        logger.info(
            "Backup scheduler started (daily at %02d:%02d)",
            self.config.schedule_hour,
            self.config.schedule_minute,
        )

    async def stop_scheduler(self) -> None:
        """停止定时备份。"""
        if not self._running:
            return
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Backup scheduler stopped")

    async def _scheduler_loop(self) -> None:
        """后台循环：每天在指定时间备份。"""
        while self._running:
            now = datetime.now()
            target = now.replace(
                hour=self.config.schedule_hour,
                minute=self.config.schedule_minute,
                second=0,
                microsecond=0,
            )
            if target <= now:
                target += timedelta(days=1)
            wait = (target - now).total_seconds()
            logger.debug("Next scheduled backup: %s (in %.1f min)", target, wait / 60)

            try:
                await asyncio.sleep(wait)
                if self._running:
                    await self.backup(backup_type="scheduled")
            except asyncio.CancelledError:
                break

    # ── 清理 ──────────────────────────────────────────────────────────────

    async def _cleanup_old_backups(self) -> None:
        """清理过期备份（保留最近 N 个 + 每天 1 个 + 每周 1 个）。"""
        records = self.list_backups()
        if len(records) <= self.config.keep_last_n:
            return

        # 按创建时间排序
        records.sort(key=lambda r: r.created_at, reverse=True)

        # 保留最近 N 个
        keep = set(r.filename for r in records[: self.config.keep_last_n])

        # 保留每天 1 个
        daily_seen: set[str] = set()
        for r in records:
            day = r.created_at[:10]  # YYYY-MM-DD
            if day not in daily_seen and len(daily_seen) < self.config.keep_daily:
                daily_seen.add(day)
                keep.add(r.filename)

        # 保留每周 1 个
        weekly_seen: set[str] = set()
        for r in records:
            dt = datetime.fromisoformat(r.created_at)
            week = dt.strftime("%Y-W%W")
            if week not in weekly_seen and len(weekly_seen) < self.config.keep_weekly:
                weekly_seen.add(week)
                keep.add(r.filename)

        # 删除不在 keep 集合中的
        deleted = 0
        for r in records:
            if r.filename not in keep:
                zip_path = self.backup_dir / r.filename
                try:
                    zip_path.unlink()
                    deleted += 1
                except OSError:
                    pass

        if deleted > 0:
            logger.info("Cleaned up %d old backups (kept %d)", deleted, len(keep))
            self._rewrite_metadata(keep)

    # ── Metadata ─────────────────────────────────────────────────────────

    def _get_data_version(self) -> int:
        """读取数据版本号。"""
        try:
            from gleanchwah.data.migrations import MigrationManager

            mgr = MigrationManager(str(self.data_dir / "data" / "framework.db"))
            return mgr.current_version()
        except Exception as _exc:
            return 0

    def _save_metadata(self, record: BackupRecord) -> None:
        """持久化备份记录。"""
        records = self._load_metadata()
        # 去重
        records = [r for r in records if r.filename != record.filename]
        records.append(record)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._metadata_file.write_text(
            json.dumps(
                [self._record_to_dict(r) for r in records],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def _load_metadata(self) -> list[BackupRecord]:
        """加载备份记录。"""
        if not self._metadata_file.exists():
            return []
        try:
            data = json.loads(self._metadata_file.read_text(encoding="utf-8"))
            return [self._record_from_dict(d) for d in data]
        except Exception as _exc:
            return []

    def _rewrite_metadata(self, keep: set[str]) -> None:
        """重写 metadata（清理后）。"""
        records = [r for r in self._load_metadata() if r.filename in keep]
        self._metadata_file.write_text(
            json.dumps(
                [self._record_to_dict(r) for r in records],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def list_backups(self) -> list[BackupRecord]:
        """列出所有备份记录。"""
        return self._load_metadata()

    def get_latest_backup(self) -> BackupRecord | None:
        """获取最新的备份记录。"""
        records = self.list_backups()
        if not records:
            return None
        return max(records, key=lambda r: r.created_at)

    def get_backup_stats(self) -> dict[str, Any]:
        """获取备份统计信息。"""
        records = self.list_backups()
        total_size = sum(r.size_bytes for r in records)
        return {
            "total_backups": len(records),
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / 1024 / 1024, 2),
            "latest": records[-1].filename if records else None,
            "oldest": records[0].filename if records else None,
            "schedule_enabled": self.config.schedule_enabled,
            "backup_dir": str(self.backup_dir),
        }

    @staticmethod
    def _record_to_dict(r: BackupRecord) -> dict:
        return {
            "filename": r.filename,
            "created_at": r.created_at,
            "size_bytes": r.size_bytes,
            "type": r.type,
            "data_version": r.data_version,
        }

    @staticmethod
    def _record_from_dict(d: dict) -> BackupRecord:
        return BackupRecord(
            filename=d["filename"],
            created_at=d["created_at"],
            size_bytes=d["size_bytes"],
            type=d["type"],
            data_version=d["data_version"],
        )
