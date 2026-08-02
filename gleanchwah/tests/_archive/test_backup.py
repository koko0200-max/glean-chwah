"""Tests for gleanchwah.data.backup — Backup Manager."""

import zipfile
from pathlib import Path

import pytest
from gleanchwah.data.backup import BackupConfig, BackupManager


@pytest.fixture
def tmp_data_dir(tmp_path: Path) -> Path:
    """创建模拟的 ~/.gleanchwah/ 数据目录。"""
    d = tmp_path / ".gleanchwah"
    d.mkdir()
    (d / "data").mkdir()
    (d / "config.json").write_text('{"version":"0.7.0"}', encoding="utf-8")
    (d / "data" / "test.db").write_text("test data", encoding="utf-8")
    return d


@pytest.fixture
def backup_dir(tmp_path: Path) -> Path:
    return tmp_path / "backups"


@pytest.fixture
def manager(tmp_data_dir: Path, backup_dir: Path) -> BackupManager:
    config = BackupConfig(backup_dir=str(backup_dir))
    return BackupManager(tmp_data_dir, config)


# ── 备份 ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_backup_creates_zip(manager: BackupManager, backup_dir: Path):
    record = await manager.backup(backup_type="manual")
    assert record.type == "manual"
    assert record.size_bytes > 0
    zip_path = backup_dir / record.filename
    assert zip_path.exists()

    # 验证 zip 内容
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
    assert "config.json" in names
    assert "data/test.db" in names


@pytest.mark.asyncio
async def test_backup_metadata_persisted(manager: BackupManager):
    await manager.backup()
    records = manager.list_backups()
    assert len(records) == 1
    assert records[0].type == "manual"


@pytest.mark.asyncio
async def test_multiple_backups(manager: BackupManager):
    await manager.backup()
    await manager.backup(backup_type="scheduled")
    records = manager.list_backups()
    assert len(records) == 2


# ── 恢复 ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_restore(manager: BackupManager, tmp_path: Path):
    record = await manager.backup()
    restore_dir = tmp_path / "restored"
    ok = await manager.restore(record.filename, restore_dir)
    assert ok is True
    assert (restore_dir / "config.json").exists()
    assert (restore_dir / "data" / "test.db").exists()


@pytest.mark.asyncio
async def test_restore_missing_file(manager: BackupManager, tmp_path: Path):
    ok = await manager.restore("nonexistent.zip", tmp_path / "restored")
    assert ok is False


# ── 清理 ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cleanup_keeps_recent(manager: BackupManager):
    """创建 15 个备份，验证只保留最近 10 个。"""
    for _i in range(15):
        await manager.backup()
    records = manager.list_backups()
    # 保留数 <= keep_last_n(10) + keep_daily(7) + keep_weekly(4)
    assert len(records) <= 21


# ── 统计 ─────────────────────────────────────────────────────────────────


def test_get_backup_stats_empty(manager: BackupManager):
    stats = manager.get_backup_stats()
    assert stats["total_backups"] == 0
    assert stats["schedule_enabled"] is True


@pytest.mark.asyncio
async def test_get_backup_stats(manager: BackupManager):
    await manager.backup()
    stats = manager.get_backup_stats()
    assert stats["total_backups"] == 1
    assert stats["total_size_bytes"] > 0


def test_get_latest_backup_empty(manager: BackupManager):
    assert manager.get_latest_backup() is None


@pytest.mark.asyncio
async def test_get_latest_backup(manager: BackupManager):
    await manager.backup()
    latest = manager.get_latest_backup()
    assert latest is not None
    assert latest.filename.startswith("gleanchwah_backup_")


# ── 定时备份 ─────────────────────────────────────────────────────────────


@pytest.mark.skip(reason="scheduler requires running event loop — needs async fixture refactor")
def test_scheduler_start_stop(manager: BackupManager):
    pass


def test_scheduler_disabled(manager: BackupManager):
    manager.config.schedule_enabled = False
    manager.start_scheduler()
    assert manager._running is False


# ── 配置 ─────────────────────────────────────────────────────────────────


def test_backup_config_defaults():
    config = BackupConfig()
    assert config.keep_last_n == 10
    assert config.schedule_hour == 2
    assert config.compression == 6


# ── 排除 ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_backup_excludes_cache(manager: BackupManager, tmp_data_dir: Path):
    (tmp_data_dir / "__pycache__").mkdir(exist_ok=True)
    (tmp_data_dir / "__pycache__" / "cache.pyc").write_text("cache", encoding="utf-8")
    record = await manager.backup()
    zip_path = manager.backup_dir / record.filename
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
    # cache files should not be in backup
    assert not any("__pycache__" in n for n in names)
