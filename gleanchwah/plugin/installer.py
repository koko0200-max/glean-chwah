"""Plugin installer — install, update, and uninstall GleanChwah plugins.

The :class:`PluginInstaller` supports three installation sources:

* ``pip:package-name`` — install from PyPI (or a custom index).
* ``gh:user/repo`` — clone and install a plugin from a GitHub repository.
* A local filesystem path — install from a local directory or archive.

It also provides stub methods for querying available plugins on PyPI
and listing currently-installed plugins.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Literal

from gleanchwah.core.plugin_manager import PluginManager

logger = logging.getLogger(__name__)

# Default plugin directory inside the GleanChwah workspace
_DEFAULT_PLUGIN_DIR = Path("~/.gleanchwah/plugins").expanduser().resolve()


class PluginInstaller:
    """Install, update, uninstall, and query GleanChwah plugins.

    Typical usage::

        installer = PluginInstaller(manager=plugin_manager)
        info = await installer.install("pip:gleanchwah-plugin-web-search")
        await installer.uninstall("web-search")
        available = await installer.list_available()
        installed = installer.list_installed()
    """

    def __init__(
        self,
        manager: PluginManager,
        plugin_dir: str | None = None,
        pip_index_url: str | None = None,
    ) -> None:
        """Initialise the plugin installer.

        Args:
            manager: A :class:`PluginManager` instance that will register
                installed plugins.
            plugin_dir: Directory where local plugins are stored.
                Defaults to ``~/.gleanchwah/plugins``.
            pip_index_url: Custom PyPI index URL for pip-based installs.
                If ``None``, uses the default PyPI index.
        """
        self._manager = manager
        self._plugin_dir: Path = Path(plugin_dir or _DEFAULT_PLUGIN_DIR).expanduser().resolve()
        self._pip_index_url: str | None = pip_index_url
        self._plugin_dir.mkdir(parents=True, exist_ok=True)

        # Track pip-installed packages for later uninstall
        self._pip_installed: dict[str, str] = {}  # plugin_name → pip package name

    # ── Install ─────────────────────────────────────────────────────

    async def install(
        self,
        source: str,
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Install a plugin from the given source.

        Args:
            source: One of:
                - ``"pip:package-name"`` — install from PyPI.
                - ``"gh:user/repo"`` — clone from GitHub and install.
                - A local filesystem path — a directory or ``.tar.gz`` /
                  ``.zip`` archive containing a GleanChwah plugin.
            config: Optional plugin-specific configuration to store in
                the manager's global config.

        Returns:
            A dictionary with keys:
                - ``"name"`` — the plugin name.
                - ``"version"`` — the installed version.
                - ``"source"`` — the source string that was used.

        Raises:
            ValueError: If the source scheme is unknown.
            RuntimeError: If the installation fails.
        """
        self._plugin_dir.mkdir(parents=True, exist_ok=True)

        if source.startswith("pip:"):
            return self._install_from_pip(source[4:], config)
        elif source.startswith("gh:"):
            return await self._install_from_github(source[3:], config)
        elif os.path.exists(source):
            return await self._install_from_local(source, config)
        else:
            raise ValueError(
                f"Unknown source: '{source}'. Expected 'pip:...', 'gh:user/repo', or a local path.",
            )

    # ── Uninstall ───────────────────────────────────────────────────

    async def uninstall(self, plugin_name: str, remove_data: bool = False) -> None:
        """Uninstall a plugin by name.

        The plugin is deactivated and removed from the plugin manager's
        registry.  If it was installed via pip, the pip package is also
        uninstalled.

        Args:
            plugin_name: Name of the plugin to uninstall.
            remove_data: If ``True``, also delete the plugin's data
                directory under ``~/.gleanchwah/plugins/<name>``.
        """
        # Deactivate and remove from registry
        # (PluginManager methods are synchronous — no await)
        self._manager.uninstall(plugin_name)

        # Remove pip package if tracked
        pip_pkg = self._pip_installed.pop(plugin_name, None)
        if pip_pkg:
            self._run_pip(["uninstall", pip_pkg, "-y"])

        # Remove data directory
        plugin_data_dir = self._plugin_dir / plugin_name
        if remove_data and plugin_data_dir.is_dir():
            shutil.rmtree(plugin_data_dir, ignore_errors=True)
            logger.info("Removed plugin data directory: %s", plugin_data_dir)

        logger.info("Uninstalled plugin '%s'.", plugin_name)

    # ── Update ──────────────────────────────────────────────────────

    async def update(self, plugin_name: str) -> dict[str, Any]:
        """Update a plugin to the latest available version.

        The current version is deactivated, the plugin source is
        updated, and then it is re-discovered and loaded.

        Args:
            plugin_name: Name of the plugin to update.

        Returns:
            Updated plugin info dictionary.

        Raises:
            KeyError: If the plugin is not found in the registry.
            RuntimeError: If the update fails.
        """
        info = self._manager.get(plugin_name)
        if info is None:
            raise KeyError(f"Plugin '{plugin_name}' is not installed.")

        # Deactivate current version
        # (PluginManager methods are synchronous — no await)
        self._manager.deactivate(plugin_name)

        # Update based on install source
        pip_pkg = self._pip_installed.get(plugin_name)
        if pip_pkg:
            self._run_pip(["install", "--upgrade", pip_pkg])
            # Re-load to pick up the new version
            self._manager.load(plugin_name)
        else:
            # Local / GitHub — re-discover from plugin directory
            self._manager.discover_all()

        # Activate the updated version
        self._manager.activate(plugin_name)

        updated = self._manager.get(plugin_name) or info
        logger.info("Updated plugin '%s'.", plugin_name)
        return {
            "name": updated.manifest.name,
            "version": updated.manifest.version,
            "state": updated.state,
        }

    # ── List ────────────────────────────────────────────────────────

    async def list_available(self, query: str = "") -> list[dict[str, Any]]:
        """Query available plugins from PyPI.

        This is a **stub** implementation.  In production environments
        without PyPI access, it returns mocked data.

        Args:
            query: Optional search term to filter plugins.

        Returns:
            A list of dictionaries with ``name``, ``version``,
            ``summary``, and ``author`` keys.
        """
        # ── Attempt actual PyPI query ────────────────────────────────
        try:
            return await self._query_pypi_plugins(query)
        except Exception as exc:
            logger.warning(
                "PyPI query failed (%s). Falling back to mock data.",
                exc,
            )

        # ── Stub / mock fallback ─────────────────────────────────────
        mock_plugins = [
            {
                "name": "gleanchwah-plugin-web-search",
                "version": "0.1.0",
                "summary": "Web search capability for GleanChwah",
                "author": "GleanChwah Team",
            },
            {
                "name": "gleanchwah-plugin-code-executor",
                "version": "0.1.0",
                "summary": "Sandboxed code execution for GleanChwah",
                "author": "GleanChwah Team",
            },
            {
                "name": "gleanchwah-plugin-file-operations",
                "version": "0.1.0",
                "summary": "File read/write operations for GleanChwah",
                "author": "GleanChwah Team",
            },
            {
                "name": "gleanchwah-plugin-mcp-server",
                "version": "0.1.0",
                "summary": "Model Context Protocol server integration",
                "author": "GleanChwah Team",
            },
            {
                "name": "gleanchwah-plugin-slack",
                "version": "0.1.0",
                "summary": "Slack integration for GleanChwah",
                "author": "GleanChwah Team",
            },
        ]
        if query:
            q = query.lower()
            mock_plugins = [p for p in mock_plugins if q in p["name"].lower()]
        return mock_plugins

    def list_installed(self) -> list[dict[str, Any]]:
        """List currently installed plugins with their versions.

        Returns:
            A list of info dictionaries (``name`` / ``version`` /
            ``state`` / ``install_path``) derived from
            :meth:`PluginManager.list` ``Plugin`` objects.
        """
        return [
            {
                "name": p.manifest.name,
                "version": p.manifest.version,
                "state": p.state,
                "install_path": p.install_path,
            }
            for p in self._manager.list()
        ]

    # ── Private: pip-based install ──────────────────────────────────

    def _install_from_pip(
        self,
        package_name: str,
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Install a plugin via pip through the canonical secure gate.

        Delegates to :meth:`PluginManager.install_from_pip`, which enforces
        the defence-in-depth policy (namespace allowlist → static safety
        scan → optional signature gate → isolated venv). This is the single
        install path for both managers (§5.1 consolidation), so there is no
        longer an unguarded ``pip install`` RCE vector here.
        """
        name = self._manager.install_from_pip(package_name)
        if not name:
            raise RuntimeError(
                f"Secure plugin install refused for '{package_name}'.",
            )

        # Track for later uninstall/update
        self._pip_installed[name] = package_name

        return {
            "name": name,
            "version": "unknown",  # refined after load
            "source": f"pip:{package_name}",
        }

    def _run_pip(self, args: list[str]) -> None:
        """Run a pip subcommand.

        Args:
            args: Arguments to pip (e.g. ``["install", "package"]``).

        Raises:
            RuntimeError: If the pip command fails.
        """
        cmd = [sys.executable, "-m", "pip"] + args
        if self._pip_index_url:
            cmd.extend(["--index-url", self._pip_index_url])

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
            )
            logger.debug("pip stdout: %s", result.stdout.strip())
        except subprocess.CalledProcessError as exc:
            logger.error(
                "pip failed (exit %d): %s",
                exc.returncode,
                exc.stderr.strip(),
            )
            raise RuntimeError(
                f"pip command failed: {' '.join(cmd)}\n{exc.stderr.strip()}",
            ) from exc

    @staticmethod
    def _infer_plugin_name(package_name: str) -> str:
        """Infer a human-friendly plugin name from a pip package name.

        For example, ``gleanchwah-plugin-web-search`` → ``web-search``.
        """
        for prefix in ("gleanchwah-plugin-", "gleanchwah-", "gleanchwah_"):
            if package_name.startswith(prefix):
                return package_name[len(prefix) :]
        # Fall back to the full name
        return package_name.replace("-", "_")

    # ── Private: GitHub install ─────────────────────────────────────

    async def _install_from_github(
        self,
        repo_spec: str,
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Clone a GitHub repository and install the plugin.

        Args:
            repo_spec: ``"user/repo"`` or ``"user/repo@branch"``.
            config: Plugin-specific configuration.

        Returns:
            Installed plugin info.
        """
        # Parse optional branch/tag
        branch: str | None = None
        if "@" in repo_spec:
            repo_spec, branch = repo_spec.split("@", 1)

        clone_url = f"https://github.com/{repo_spec}.git"
        target_dir = self._plugin_dir / repo_spec.split("/")[-1]

        if target_dir.is_dir():
            logger.info("Directory '%s' exists, pulling latest...", target_dir)
            # Pull instead of clone
            self._run_git(["pull", "origin"], cwd=str(target_dir))
            if branch:
                self._run_git(["checkout", branch], cwd=str(target_dir))
        else:
            clone_args = ["clone", clone_url, str(target_dir)]
            if branch:
                clone_args.extend(["--branch", branch])
            self._run_git(clone_args)

        # Install the package from the cloned directory
        await self._install_from_local(str(target_dir), config)

        plugin_name = repo_spec.split("/")[-1]
        return {
            "name": plugin_name,
            "version": "git",
            "source": f"gh:{repo_spec}",
        }

    @staticmethod
    def _run_git(args: list[str], cwd: str | None = None) -> None:
        """Run a git subcommand.

        Args:
            args: Arguments to git.
            cwd: Working directory.

        Raises:
            RuntimeError: If the git command fails.
        """
        try:
            result = subprocess.run(
                ["git"] + args,
                capture_output=True,
                text=True,
                check=True,
                cwd=cwd,
            )
            logger.debug("git stdout: %s", result.stdout.strip()[:200])
        except subprocess.CalledProcessError as exc:
            logger.error(
                "git failed (exit %d): %s",
                exc.returncode,
                exc.stderr.strip(),
            )
            raise RuntimeError(
                f"git command failed: {' '.join(args)}\n{exc.stderr.strip()}",
            ) from exc
        except FileNotFoundError:
            raise RuntimeError(
                "git is not installed. Please install git to install plugins from GitHub.",
            ) from None

    # ── Private: local install ──────────────────────────────────────

    async def _install_from_local(
        self,
        path: str,
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Install a plugin from a local filesystem path.

        Supports directories, ``.tar.gz`` archives, and ``.zip`` files.
        """
        src_path = Path(path).expanduser().resolve()

        if src_path.is_dir():
            # Copy the directory to the plugin directory
            plugin_name = src_path.name
            dest = self._plugin_dir / plugin_name
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(
                src_path, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git")
            )
            logger.info("Copied plugin '%s' from %s", plugin_name, src_path)

        elif src_path.suffixes and (
            "".join(src_path.suffixes[-2:]) == ".tar.gz"
            or src_path.suffix == ".tgz"
            or src_path.suffix == ".zip"
        ):
            # Extract archive
            plugin_name = self._extract_archive(src_path)
            logger.info("Extracted plugin '%s' from %s", plugin_name, src_path)

        else:
            raise ValueError(
                f"Unsupported local path: '{path}'. Expected a directory, .tar.gz, or .zip file.",
            )

        # Re-discover to register the new plugin
        # (PluginManager methods are synchronous — no await)
        self._manager.discover_all()

        plugin_info = self._manager.get(plugin_name)
        if plugin_info is None:
            raise RuntimeError(
                f"Plugin '{plugin_name}' was copied but not discovered. "
                f"Ensure it has a valid plugin.yaml or plugin.json manifest.",
            )

        return {
            "name": plugin_name,
            "version": plugin_info.manifest.version,
            "source": str(src_path),
        }

    def _extract_archive(self, archive_path: Path) -> str:
        """Extract a ``.tar.gz`` / ``.tgz`` / ``.zip`` archive to the
        plugin directory and return the inferred plugin name."""
        import tarfile

        if archive_path.suffix == ".zip":
            with zipfile.ZipFile(archive_path, "r") as zf:
                # Determine top-level directory
                top = _archive_top_level(zf.namelist())
                # Safe extraction: reject members escaping the destination root.
                _safe_extract_zip(zf, self._plugin_dir)
        else:
            # .tar.gz or .tgz
            # .tar.gz → suffixes = ['.tar', '.gz']; .tgz → suffix = '.tgz'
            is_gzip = (".tar.gz" in archive_path.name) or (archive_path.suffix == ".tgz")
            mode: Literal["r", "r:gz"] = "r:gz" if is_gzip else "r"
            with tarfile.open(str(archive_path), mode) as tf:
                top = _archive_top_level(tf.getnames())
                # filter="data" blocks path-traversal / absolute-path members (3.12+ hardening)
                tf.extractall(self._plugin_dir, filter="data")  # nosec B202

        if top:
            return top
        # Fall back to archive stem name
        return archive_path.stem

    # ── Private: PyPI query (stub with fallback) ────────────────────

    async def _query_pypi_plugins(self, query: str) -> list[dict[str, Any]]:
        """Query PyPI for ``gleanchwah-plugin-*`` packages.

        This method attempts to perform a real PyPI search via the
        JSON API.  If the request fails (e.g. no network access) it
        raises an exception, and the caller should fall back to mock data.

        Args:
            query: Optional search filter.

        Returns:
            A list of package info dictionaries.

        Raises:
            RuntimeError: If the PyPI API is unreachable.
        """
        import urllib.error
        import urllib.request

        # PyPI JSON API — simple search
        search_url = "https://pypi.org/simple/"

        try:
            with urllib.request.urlopen(search_url, timeout=5) as response:
                html = response.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Cannot reach PyPI: {exc}") from exc

        # Naive HTML parsing — find gleanchwah-plugin-* links
        import re

        results: list[dict[str, Any]] = []
        for match in re.finditer(
            r'<a\s+href="[^"]*">(gleanchwah-plugin-[^<]+)</a>',
            html,
        ):
            pkg_name = match.group(1)
            if query and query.lower() not in pkg_name.lower():
                continue
            results.append(
                {
                    "name": pkg_name,
                    "version": "latest",
                    "summary": "",
                    "author": "",
                }
            )

        return results


# ── Internal helpers ─────────────────────────────────────────────────


def _archive_top_level(names: list[str]) -> str | None:
    """Determine the top-level directory name from archive member names."""
    if not names:
        return None
    first = names[0]
    if "/" in first:
        return first.split("/")[0]
    return None


def _safe_extract_zip(zf: zipfile.ZipFile, dest: str | Path) -> None:
    """Extract a zip archive rejecting any member that escapes ``dest``.

    zipfile has no ``filter=`` argument (unlike tarfile), so we validate each
    member path explicitly to prevent zip-slip / path-traversal extraction.
    """
    dest = Path(dest).resolve()
    for member in zf.namelist():
        target = (dest / member).resolve()
        if not str(target).startswith(str(dest) + os.sep) and target != dest:
            raise RuntimeError(f"Unsafe zip member (path traversal): {member!r}")
    zf.extractall(str(dest))  # nosec B202  (paths validated above)
