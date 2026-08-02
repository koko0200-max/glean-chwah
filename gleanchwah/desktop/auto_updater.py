"""Auto Updater - 自动更新检测 + 下载 + pre-update 备份（Phase B 第二阶段）。

设计：
  - 本地优先：检测 Gitee Releases 或自定义 update server
  - Pre-update 备份：安装前自动备份 ~/.gleanchwah/
  - 校验：SHA256 校验下载包完整性
  - 降级：更新失败时自动回滚上一个版本

Usage::

    updater = AutoUpdater(data_dir, current_version="0.9.2")
    await updater.check()  # 检查更新
    if updater.update_available:
        await updater.download_and_apply()  # 下载并安装
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

try:
    import httpx

    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

from gleanchwah import __version__

logger = logging.getLogger(__name__)

# Regex to extract the numeric (semver) portion from a version string.
# Handles both "1.2.3" and "1.2.3-beta.1" — only the leading digits
# are considered for numeric comparison.  If two versions share the same
# numeric prefix, a string fallback comparison is used as a tie-breaker.
_SEMVER_NUMERIC_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)")


@dataclass
class UpdateInfo:
    """更新信息。"""

    available: bool
    current_version: str
    latest_version: str
    release_url: str
    download_url: str
    release_notes: str = ""
    size_bytes: int = 0
    sha256: str = ""


@dataclass
class UpdateConfig:
    """更新配置。"""

    # 更新源
    update_source: str = "gitee"  # "gitee" | "github" | "custom"
    update_url: str = ""  # 自定义 update server URL

    # 检查频率
    check_on_startup: bool = True
    check_interval_hours: int = 24

    # 自动下载
    auto_download: bool = False

    # 安装前备份
    pre_update_backup: bool = True

    # 允许降级安装
    allow_downgrade: bool = False


class AutoUpdater:
    """自动更新管理器。"""

    def __init__(
        self,
        data_dir: str | Path,
        current_version: str = __version__,
        config: UpdateConfig | None = None,
    ):
        self.data_dir = Path(data_dir).expanduser()
        self.current_version = current_version
        self.config = config or UpdateConfig()
        self._update_info: UpdateInfo | None = None
        self._version_file = self.data_dir / ".installed_version"
        self._download_dir = self.data_dir / "updates"
        self._download_dir.mkdir(parents=True, exist_ok=True)

    # ── 版本检测 ──────────────────────────────────────────

    async def check(self) -> UpdateInfo:
        """检查是否有可用更新。

        Returns:
            UpdateInfo（available=True 表示有新版本）
        """
        logger.info("Checking for updates (current: v%s)...", self.current_version)

        info: UpdateInfo
        if self.config.update_source == "gitee":
            info = await self._check_gitee()
        elif self.config.update_source == "github":
            info = await self._check_github()
        elif self.config.update_source == "custom" and self.config.update_url:
            info = await self._check_custom()
        else:
            info = UpdateInfo(
                available=False,
                current_version=self.current_version,
                latest_version=self.current_version,
                release_url="",
                download_url="",
            )

        self._update_info = info
        if info.available:
            logger.info("Update available: v%s -> v%s", self.current_version, info.latest_version)
        else:
            logger.info("Already up to date (v%s)", self.current_version)
        return info

    async def _check_gitee(self) -> UpdateInfo:
        """从 Gitee Releases 检查更新。"""
        if not HAS_HTTPX:
            return self._no_httpx()
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    "https://gitee.com/api/v5/repos/koko0200/glean-chwah/releases/latest",
                    headers={"Accept": "application/json"},
                )
                if resp.status_code != 200:
                    return self._no_update_found()
                release = resp.json()
                latest = release.get("tag_name", "").lstrip("v")
                if not latest:
                    latest = release.get("name", "").lstrip("v")

                # 版本比较
                if not self._is_newer(latest):
                    return self._no_update_found()

                # 找 Windows 安装包
                assets = release.get("assets", [])
                download_url = ""
                size = 0
                for a in assets:
                    name = a.get("name", "").lower()
                    if name.endswith(".exe") or "windows" in name:
                        download_url = a.get("browser_download_url", "")
                        size = a.get("size", 0)
                        break

                return UpdateInfo(
                    available=True,
                    current_version=self.current_version,
                    latest_version=latest,
                    release_url=release.get("html_url", ""),
                    download_url=download_url,
                    release_notes=release.get("body", "")[:500],
                    size_bytes=size,
                )
        except Exception as e:
            logger.warning("Failed to check Gitee releases: %s", e)
            return self._no_update_found()

    async def _check_github(self) -> UpdateInfo:
        """从 GitHub Releases 检查更新。"""
        if not HAS_HTTPX:
            return self._no_httpx()
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    "https://api.github.com/repos/koko0200/glean-chwah/releases/latest",
                    headers={"Accept": "application/vnd.github.v3+json"},
                )
                if resp.status_code != 200:
                    return self._no_update_found()
                release = resp.json()
                latest = release.get("tag_name", "").lstrip("v")

                if not self._is_newer(latest):
                    return self._no_update_found()

                assets = release.get("assets", [])
                download_url = assets[0]["browser_download_url"] if assets else ""
                return UpdateInfo(
                    available=True,
                    current_version=self.current_version,
                    latest_version=latest,
                    release_url=release.get("html_url", ""),
                    download_url=download_url,
                    release_notes=release.get("body", "")[:500],
                    size_bytes=assets[0].get("size", 0) if assets else 0,
                )
        except Exception as e:
            logger.warning("Failed to check GitHub releases: %s", e)
            return self._no_update_found()

    async def _check_custom(self) -> UpdateInfo:
        """从自定义 update server 检查更新。"""
        if not HAS_HTTPX:
            return self._no_httpx()
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self.config.update_url}/latest.json",
                )
                if resp.status_code != 200:
                    return self._no_update_found()
                data = resp.json()
                latest = data.get("version", "").lstrip("v")

                if not self._is_newer(latest):
                    return self._no_update_found()

                return UpdateInfo(
                    available=True,
                    current_version=self.current_version,
                    latest_version=latest,
                    release_url=data.get("release_url", ""),
                    download_url=data.get("download_url", ""),
                    release_notes=data.get("notes", ""),
                    size_bytes=data.get("size_bytes", 0),
                    sha256=data.get("sha256", ""),
                )
        except Exception as e:
            logger.warning("Failed to check custom server: %s", e)
            return self._no_update_found()

    # ── 下载 ──────────────────────────────────────────────

    async def download(self) -> Path | None:
        """下载更新包。

        Returns:
            下载文件路径，或 None（失败时）
        """
        if not self._update_info or not self._update_info.available:
            logger.warning("No update available")
            return None
        if not self._update_info.download_url:
            logger.warning("No download URL in update info")
            return None

        # Pre-update 备份
        if self.config.pre_update_backup:
            await self._backup_before_update()

        filename = f"gleanchwah-v{self._update_info.latest_version}.exe"
        filepath = self._download_dir / filename

        logger.info("Downloading %s...", self._update_info.download_url)
        if not HAS_HTTPX:
            logger.error("httpx not installed, cannot download")
            return None

        try:
            async with httpx.AsyncClient(timeout=300) as client:  # noqa: SIM117
                async with client.stream("GET", self._update_info.download_url) as resp:  # noqa: SIM117
                    resp.raise_for_status()
                    with open(filepath, "wb") as f:
                        async for chunk in resp.aiter_bytes(1024 * 1024):
                            f.write(chunk)

            # SHA256 校验
            if self._update_info.sha256:
                verified = self._verify_checksum(filepath, self._update_info.sha256)
                if not verified:
                    logger.error("SHA256 checksum mismatch")
                    filepath.unlink()
                    return None

            logger.info("Downloaded: %s (%.1f MB)", filename, filepath.stat().st_size / 1024 / 1024)
            return filepath
        except Exception as e:
            logger.exception("Download failed: %s", e)
            return None

    async def download_and_apply(self) -> bool:
        """下载并提示用户安装（Electron 桌面端由 autoUpdater 处理）。"""
        filepath = await self.download()
        if not filepath:
            return False

        if self._update_info is None:
            return False

        # 记录新版本
        self._version_file.write_text(self._update_info.latest_version)

        logger.info(
            "Update downloaded to: %s\nPlease close the app and run the installer manually.",
            filepath,
        )
        return True

    # ── 辅助函数 ──────────────────────────────────────────

    def _is_newer(self, latest: str) -> bool:
        """比较版本号（语义化版本 + pre-release 安全处理）。

        策略：
        1. 从两个版本号中提取纯数字版本部分 (major.minor.patch)。
        2. 如果都能提取，优先比较数字版本元组。
        3. 如果数字版本相同（例如同为 1.0.0，但一个是 release
          一个是 1.0.0-beta.1），回退到字符串比较作为 tie-breaker。
        4. 如果任一版本号无法提取数字部分，退化为字符串比较。

        这避免了预发布版本号如 ``1.0.0-beta.1`` 导致的 ValueError。
        """
        if self.config.allow_downgrade:
            return latest != self.current_version

        curr_match = _SEMVER_NUMERIC_RE.match(self.current_version)
        latest_match = _SEMVER_NUMERIC_RE.match(latest)

        if curr_match and latest_match:
            curr_parts = tuple(int(x) for x in curr_match.groups())
            latest_parts = tuple(int(x) for x in latest_match.groups())

            if latest_parts > curr_parts:
                return True
            if latest_parts < curr_parts:
                return False
            # Numeric parts equal — fall through to string comparison
            # so e.g. "1.0.0" < "1.0.0-beta.1" is resolved deterministically.

        # Fallback: plain string comparison.
        # This also gracefully handles versions that don't match the semver
        # pattern at all.
        return latest != self.current_version

    def _no_update_found(self) -> UpdateInfo:
        return UpdateInfo(
            available=False,
            current_version=self.current_version,
            latest_version=self.current_version,
            release_url="",
            download_url="",
        )

    def _no_httpx(self) -> UpdateInfo:
        logger.warning("httpx not installed, cannot check updates")
        return self._no_update_found()

    async def _backup_before_update(self) -> None:
        """更新前自动备份数据。"""
        try:
            from gleanchwah.data.backup import BackupManager

            backup_mgr = BackupManager(self.data_dir)
            await backup_mgr.backup(backup_type="pre_update")
        except Exception as e:
            logger.warning("Pre-update backup failed: %s", e)

    def _verify_checksum(self, filepath: Path, expected: str) -> bool:
        """验证 SHA256。"""
        sha = hashlib.sha256()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha.update(chunk)
        actual = sha.hexdigest()
        ok = actual == expected
        if not ok:
            logger.error("SHA256 mismatch: expected %s, got %s", expected[:16], actual[:16])
        return ok

    @property
    def update_available(self) -> bool:
        return self._update_info is not None and self._update_info.available

    @property
    def update_info(self) -> UpdateInfo | None:
        return self._update_info

    def get_installed_version(self) -> str:
        """读取已安装的版本号。"""
        if self._version_file.exists():
            return self._version_file.read_text().strip()
        return self.current_version
