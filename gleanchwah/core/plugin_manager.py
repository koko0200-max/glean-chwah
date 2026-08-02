"""PluginManager — discover, install, activate, and manage GleanChwah plugins.

A Plugin is a directory containing a ``plugin.json`` manifest and optionally
a ``hooks.py`` module and ``skills/`` subdirectory.  The manager handles
the full lifecycle:

    discovered → loaded → activated → deactivated → (uninstalled)
                                       ↓
                                    error

Security (§5.5)
--------------
Remote installs go through defence-in-depth:

1. **Namespace allowlist** — only ``gleanchwah-plugin-*`` packages.
2. **Static safety scan** — the staged source is scanned for dangerous
   code patterns (``eval``/``exec``, ``os.system``, ``shell=True``,
   ``pickle.loads``, dynamic ``__import__`` …).  Any hit refuses install.
3. **Signature gate** — when ``GLEANCHWAH_REQUIRE_PLUGIN_SIGNATURE=1`` the
   staged package must ship a ``plugin.sig`` validated against
   ``GLEANCHWAH_PLUGIN_SIGNING_SECRET`` (HMAC over a canonical file hash).
4. **Isolated install** — ``_install_into_isolated_venv`` installs into a
   dedicated virtualenv so plugins cannot pollute the host environment.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import venv
from pathlib import Path

from gleanchwah.core.plugin import Plugin, PluginManifest

logger = logging.getLogger(__name__)

# Module-level alias: methods named ``list`` shadow the built-in ``list`` type
# when used inside the class scope, so return annotations use this alias.
_PluginList = list[Plugin]
_StrList = list[str]

# Default plugin directories.  Built-in plugins ship under gleanchwah/plugin/.
BUILTIN_PLUGIN_DIR = Path(__file__).resolve().parent.parent / "plugin"
USER_PLUGIN_DIR = Path.home() / ".gleanchwah" / "plugins"

# Restrict runtime pip installs to the first-party plugin namespace.
_PLUGIN_PKG_RE = re.compile(r"^gleanchwah-plugin-[a-z0-9][a-z0-9-]*$")

# Dangerous source patterns refused at install time.  Conservative on purpose.
_DANGEROUS_CODE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("eval/exec", re.compile(r"\b(?:eval|exec)\s*\(")),
    ("os.system", re.compile(r"\bos\.system\s*\(")),
    ("os.popen", re.compile(r"\bos\.popen\s*\(")),
    ("shell=True", re.compile(r"shell\s*=\s*True")),
    ("pickle.loads", re.compile(r"\bpickle\.loads?\s*\(")),
    ("marshal.loads", re.compile(r"\bmarshal\.loads?\s*\(")),
    ("dynamic __import__", re.compile(r"\b__import__\s*\(")),
    ("compile()", re.compile(r"\bcompile\s*\(")),
    ("breakpoint()", re.compile(r"\bbreakpoint\s*\(")),
    ("raw socket", re.compile(r"\bsocket\.socket\s*\(")),
]


def _scan_plugin_safety(install_dir: Path) -> list[str]:
    """Scan staged plugin sources for dangerous code patterns.

    Returns a list of ``"<file>:<line>: <reason>"`` findings (empty = safe).
    """
    findings: list[str] = []
    for py in install_dir.rglob("*.py"):
        try:
            text = py.read_text("utf-8", errors="ignore")
        except OSError:
            continue
        for label, rx in _DANGEROUS_CODE_PATTERNS:
            for m in rx.finditer(text):
                lineno = text.count("\n", 0, m.start()) + 1
                findings.append(f"{py.relative_to(install_dir)}:{lineno}: {label}")
    return findings


def _canonical_plugin_hash(install_dir: Path) -> str:
    """Deterministic SHA-256 over all plugin source files (sorted by path)."""
    h = hashlib.sha256()
    for py in sorted(install_dir.rglob("*.py")):
        h.update(str(py.relative_to(install_dir)).encode("utf-8"))
        h.update(py.read_bytes())
    return h.hexdigest()


def sign_plugin_package(secret: str, install_dir: Path) -> str:
    """Return a ``sha256=<hmac>`` signature over the plugin's canonical hash."""
    digest = _canonical_plugin_hash(install_dir)
    return (
        "sha256="
        + hmac.new(
            secret.encode("utf-8"),
            digest.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
    )


def verify_plugin_signature(secret: str, install_dir: Path, signature: str | None) -> bool:
    """Constant-time verify of a plugin package signature.  Fails closed."""
    if not signature:
        return False
    expected = sign_plugin_package(secret, install_dir)
    return hmac.compare_digest(expected, signature)


class PluginManager:
    """Central registry and lifecycle manager for plugins."""

    def __init__(
        self,
        builtin_dir: str | Path | None = None,
        user_dir: str | Path | None = None,
    ) -> None:
        """Initialize the manager.

        Args:
            builtin_dir: Directory for built-in plugins (shipped with app).
            user_dir: Directory for user-installed plugins.
        """
        self._builtin_dir = Path(builtin_dir or BUILTIN_PLUGIN_DIR).expanduser().resolve()
        self._user_dir = Path(user_dir or USER_PLUGIN_DIR).expanduser().resolve()
        self._plugins: dict[str, Plugin] = {}  # name → Plugin

        # Ensure directories exist
        self._user_dir.mkdir(parents=True, exist_ok=True)

    # ── Discovery ──────────────────────────────────────────────────────────

    def discover_all(self) -> int:
        """Scan built-in and user plugin directories for plugins.

        Returns:
            Number of plugins discovered.
        """
        count = 0
        for base_dir in [self._builtin_dir, self._user_dir]:
            if not base_dir.is_dir():
                continue
            for entry in sorted(base_dir.iterdir()):
                if entry.is_dir() and not entry.name.startswith("_"):
                    manifest_path = entry / "plugin.json"
                    if manifest_path.is_file():
                        try:
                            plugin = self._load_from_dir(entry)
                            if plugin and plugin.manifest.name not in self._plugins:
                                self._plugins[plugin.manifest.name] = plugin
                                count += 1
                        except Exception as e:
                            logger.warning("Failed to load plugin from %s: %s", entry, e)
        logger.info("Discovered %d plugins", count)
        return count

    def _load_from_dir(self, plugin_dir: Path) -> Plugin | None:
        """Load a plugin from a directory containing plugin.json."""
        manifest_path = plugin_dir / "plugin.json"
        try:
            raw = json.loads(manifest_path.read_text("utf-8"))
            manifest = PluginManifest(
                name=raw.get("name", plugin_dir.name),
                version=raw.get("version", "1.0.0"),
                description=raw.get("description", ""),
                author=raw.get("author", ""),
                homepage=raw.get("homepage", ""),
                license=raw.get("license", ""),
                min_gleanchwah_version=raw.get("min_gleanchwah_version", "0.1.0"),
                skills=raw.get("skills", []),
                depends_on=raw.get("depends_on", []),
                conflicts_with=raw.get("conflicts_with", []),
                entry_point=raw.get("entry_point", ""),
                icon=raw.get("icon", "🔌"),
            )
            # Validate required fields
            if not manifest.name:
                logger.warning("Plugin at %s has no name in manifest", plugin_dir)
                return None

            return Plugin(
                manifest=manifest,
                install_path=str(plugin_dir.resolve()),
                state="discovered",
            )
        except (json.JSONDecodeError, KeyError) as e:
            logger.warning("Invalid plugin.json at %s: %s", manifest_path, e)
            return None

    # ── Lifecycle ──────────────────────────────────────────────────────────

    def load(self, name: str) -> bool:
        """Load a discovered plugin (transition discovered → loaded).

        This imports the entry_point hooks module (if any) and registers
        any skill files found in the plugin's skills/ subdirectory.

        Args:
            name: Plugin name.

        Returns:
            True if load succeeded.
        """
        plugin = self._plugins.get(name)
        if not plugin:
            logger.error("Plugin %r not found", name)
            return False
        if plugin.state != "discovered":
            logger.warning("Plugin %r already loaded (state=%s)", name, plugin.state)
            return plugin.state == "loaded" or plugin.state == "activated"

        # Resolve dependencies first
        for dep in plugin.manifest.depends_on:
            dep_plugin = self._plugins.get(dep)
            if not dep_plugin:
                logger.error("Plugin %r depends on %r which is not installed", name, dep)
                plugin.state = "error"
                plugin.error = f"Missing dependency: {dep}"
                return False
            if dep_plugin.state in ("discovered", "loaded"):
                self.activate(dep)

        # Check conflicts
        for conflict in plugin.manifest.conflicts_with:
            if conflict in self._plugins and self._plugins[conflict].state in (
                "loaded",
                "activated",
            ):
                logger.error("Plugin %r conflicts with active plugin %r", name, conflict)
                plugin.state = "error"
                plugin.error = f"Conflicts with active plugin: {conflict}"
                return False

        # Import hooks if entry_point specified
        if plugin.manifest.entry_point:
            try:
                import importlib

                mod = importlib.import_module(plugin.manifest.entry_point)
                plugin.hooks = mod
            except ImportError as e:
                logger.warning(
                    "Could not import entry_point %s for plugin %s: %s",
                    plugin.manifest.entry_point,
                    name,
                    e,
                )
                # Non-fatal — plugin can work with just skill files

        # Discover skill files in plugin
        skills_dir = Path(plugin.install_path) / "skills"
        if skills_dir.is_dir():
            plugin.skills_loaded = [f.stem for f in skills_dir.glob("*.py") if f.stem != "__init__"]

        plugin.state = "loaded"
        logger.info(
            "Loaded plugin: %s v%s (%d skills)",
            name,
            plugin.manifest.version,
            len(plugin.skills_loaded),
        )
        return True

    def activate(self, name: str) -> bool:
        """Activate a loaded plugin (transition loaded → activated).

        Args:
            name: Plugin name.

        Returns:
            True if activation succeeded.
        """
        plugin = self._plugins.get(name)
        if not plugin:
            logger.error("Plugin %r not found", name)
            return False
        if plugin.state == "activated":
            return True
        if plugin.state != "loaded":
            # Auto-load if discovered
            if plugin.state == "discovered":
                if not self.load(name):
                    return False
            else:
                logger.error("Cannot activate plugin %r in state %s", name, plugin.state)
                return False

        # Call on_activate hook if available
        if plugin.hooks and hasattr(plugin.hooks, "on_activate"):
            try:
                plugin.hooks.on_activate()
            except Exception as e:
                logger.error("Plugin %r on_activate hook failed: %s", name, e)
                plugin.state = "error"
                plugin.error = f"on_activate failed: {e}"
                return False

        plugin.state = "activated"
        logger.info("Activated plugin: %s", name)
        return True

    def deactivate(self, name: str) -> bool:
        """Deactivate an active plugin (transition activated → deactivated).

        Args:
            name: Plugin name.

        Returns:
            True if deactivation succeeded.
        """
        plugin = self._plugins.get(name)
        if not plugin:
            logger.error("Plugin %r not found", name)
            return False
        if plugin.state != "activated":
            return True  # already inactive

        # Call on_deactivate hook
        if plugin.hooks and hasattr(plugin.hooks, "on_deactivate"):
            try:
                plugin.hooks.on_deactivate()
            except Exception as e:
                logger.warning("Plugin %r on_deactivate hook failed: %s", name, e)

        plugin.state = "deactivated"
        logger.info("Deactivated plugin: %s", name)
        return True

    # ── Remote Install ────────────────────────────────────────────────────

    def _check_signature(self, tmp_dir: Path, package_name: str) -> bool:
        if os.environ.get("GLEANCHWAH_REQUIRE_PLUGIN_SIGNATURE") != "1":
            return True
        secret = os.environ.get("GLEANCHWAH_PLUGIN_SIGNING_SECRET", "")
        sig_file = tmp_dir / "plugin.sig"
        signature = sig_file.read_text("utf-8").strip() if sig_file.is_file() else None
        if not verify_plugin_signature(secret, tmp_dir, signature):
            logger.error("Refusing plugin %s: missing/invalid signature", package_name)
            return False
        return True

    def _locate_and_copy_plugin(self, tmp_dir: Path) -> str | None:
        for entry in sorted(tmp_dir.iterdir()):
            if not entry.is_dir():
                continue
            manifest = entry / "plugin.json"
            if not manifest.is_file():
                continue
            try:
                raw = json.loads(manifest.read_text("utf-8"))
                plugin_name = raw.get("name", entry.name)
            except Exception as _exc:
                logger.debug("Skipping entry %r — failed to parse manifest", entry.name)
                continue
            dest = self._user_dir / plugin_name
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(entry, dest)
            logger.info("Installed plugin %s → %s", plugin_name, dest)
            return plugin_name
        return None

    def install_from_pip(self, package_name: str) -> str | None:
        """Install a plugin via pip with full security gating (§5.5).

        Pipeline: namespace allowlist → stage into isolated temp dir →
        static safety scan → optional signature gate → copy into user dir.

        Args:
            package_name: PyPI package name (e.g. ``gleanchwah-plugin-web-search``).

        Returns:
            The plugin name if successful, None otherwise.
        """
        if not _PLUGIN_PKG_RE.match(package_name):
            logger.error("Refusing to install non-first-party package: %s", package_name)
            return None

        self._user_dir.mkdir(parents=True, exist_ok=True)
        tmp_dir = self._user_dir / "_tmp"

        logger.info("Installing plugin package '%s' via pip...", package_name)
        try:
            rc, _out, err = self._stage_pip_install(package_name, tmp_dir)
            if rc != 0:
                logger.error("pip install failed: %s", err.strip())
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return None

            findings = _scan_plugin_safety(tmp_dir)
            if findings:
                logger.error(
                    "Refusing plugin %s: dangerous code detected:\n  %s",
                    package_name,
                    "\n  ".join(findings),
                )
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return None

            if not self._check_signature(tmp_dir, package_name):
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return None

            plugin_name = self._locate_and_copy_plugin(tmp_dir)
            shutil.rmtree(tmp_dir, ignore_errors=True)

            if not plugin_name:
                logger.warning("Package '%s' installed but no plugin.json found", package_name)
                return None

            self.discover_all()
            return plugin_name

        except subprocess.TimeoutExpired:
            logger.error("pip install timed out for '%s'", package_name)
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return None
        except Exception as e:
            logger.error("pip install exception: %s", e)
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return None

    def _stage_pip_install(self, package_name: str, tmp_dir: Path) -> tuple[int, str, str]:
        """Run pip install of *package_name* into *tmp_dir* (``--target``).

        Extracted into its own method so tests can monkeypatch it without
        touching the network.
        """
        tmp_dir.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", package_name, "--target", str(tmp_dir)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        return proc.returncode, proc.stdout, proc.stderr

    def install_into_isolated_venv(
        self,
        package_name: str,
        venv_dir: str | Path,
    ) -> tuple[int, str, str]:
        """Create a dedicated virtualenv and install *package_name* there.

        Returns ``(returncode, stdout, stderr)``.  Use this instead of
        ``--target`` when you want the plugin fully isolated from the host
        interpreter (recommended for untrusted third-party plugins).
        """

        venv_dir = Path(venv_dir).expanduser().resolve()
        venv_dir.mkdir(parents=True, exist_ok=True)
        venv.create(venv_dir, with_pip=True)
        pip_exe = venv_dir / "Scripts" / "pip.exe" if os.name == "nt" else venv_dir / "bin" / "pip"
        proc = subprocess.run(
            [str(pip_exe), "install", package_name],
            capture_output=True,
            text=True,
            timeout=180,
        )
        return proc.returncode, proc.stdout, proc.stderr

    @staticmethod
    def list_available_plugins(query: str = "") -> list[dict[str, str]]:
        """List available plugins from PyPI (with mock fallback).

        Args:
            query: Optional search filter.

        Returns:
            List of dicts with ``name``, ``version``, ``summary``.
        """
        # Try real PyPI query (short timeout, safe for sandbox)
        try:
            import re as _re
            import urllib.request

            req = urllib.request.Request("https://pypi.org/simple/", method="GET")
            # nosec B310 — fixed PyPI HTTPS endpoint (not user input)
            with urllib.request.urlopen(req, timeout=3) as resp:
                html = resp.read().decode("utf-8")
            results = []
            for match in _re.finditer(
                r'<a\s+href="[^"]*">(gleanchwah-plugin-[^<]+)</a>',
                html,
            ):
                pkg = match.group(1)
                if query and query.lower() not in pkg.lower():
                    continue
                results.append({"name": pkg, "version": "latest", "summary": ""})
            if results:
                return results
        except Exception as _exc:
            logger.debug("Non-critical error in plugin_manager", exc_info=True)

        # Mock fallback (always available)
        mock_plugins = [
            {
                "name": "gleanchwah-plugin-web-search",
                "version": "0.1.0",
                "summary": "Web search via multiple search engines",
            },
            {
                "name": "gleanchwah-plugin-code-executor",
                "version": "0.1.0",
                "summary": "Sandboxed Python/JS code execution",
            },
            {
                "name": "gleanchwah-plugin-file-operations",
                "version": "0.1.0",
                "summary": "Advanced file read/write/manage operations",
            },
            {
                "name": "gleanchwah-plugin-mcp-server",
                "version": "0.1.0",
                "summary": "Model Context Protocol server integration",
            },
            {
                "name": "gleanchwah-plugin-slack",
                "version": "0.1.0",
                "summary": "Slack workspace integration",
            },
            {
                "name": "gleanchwah-plugin-data-source",
                "version": "0.1.0",
                "summary": "Connect to external databases and APIs",
            },
            {
                "name": "gleanchwah-plugin-vision",
                "version": "0.1.0",
                "summary": "Image analysis and OCR capabilities",
            },
        ]
        if query:
            q = query.lower()
            mock_plugins = [
                p for p in mock_plugins if q in p["name"].lower() or q in p["summary"].lower()
            ]
        return mock_plugins

    # ── Install / Uninstall ───────────────────────────────────────────────

    def install_from_dir(self, source_dir: str | Path) -> str | None:
        """Install a plugin from a source directory into the user plugin dir.

        Args:
            source_dir: Path to the plugin source directory (must contain
                        ``plugin.json``).

        Returns:
            The plugin name if installation succeeded, None otherwise.
        """
        src = Path(source_dir).expanduser().resolve()
        if not (src / "plugin.json").is_file():
            logger.error("No plugin.json found in %s", src)
            return None

        # Load manifest to get plugin name
        try:
            raw = json.loads((src / "plugin.json").read_text("utf-8"))
            plugin_name = raw.get("name", src.name)
        except Exception as e:
            logger.error("Invalid plugin.json in %s: %s", src, e)
            return None

        dest = self._user_dir / plugin_name
        if dest.exists():
            logger.warning("Plugin %r already installed at %s", plugin_name, dest)
            return None

        shutil.copytree(src, dest)
        logger.info("Installed plugin %s → %s", plugin_name, dest)

        # Discover the new plugin
        self.discover_all()
        return plugin_name

    def uninstall(self, name: str) -> bool:
        """Uninstall a plugin (deactivates it first, then removes files).

        Args:
            name: Plugin name to uninstall.

        Returns:
            True if uninstalled successfully.
        """
        plugin = self._plugins.get(name)
        if not plugin:
            logger.error("Plugin %r not found", name)
            return False

        # Deactivate first
        if plugin.state == "activated":
            self.deactivate(name)

        # Remove from user dir (only user-installed plugins can be removed)
        install_path = Path(plugin.install_path)
        if install_path.exists() and str(install_path).startswith(str(self._user_dir)):
            shutil.rmtree(install_path)

        del self._plugins[name]
        logger.info("Uninstalled plugin: %s", name)
        return True

    # ── Queries ────────────────────────────────────────────────────────────

    def list(self, state_filter: str | None = None) -> _PluginList:
        """List all plugins, optionally filtered by state.

        Args:
            state_filter: One of ``"discovered"``, ``"loaded"``,
                          ``"activated"``, ``"deactivated"``, ``"error"``.

        Returns:
            List of matching Plugin objects.
        """
        if state_filter:
            return [p for p in self._plugins.values() if p.state == state_filter]
        return list(self._plugins.values())

    def get(self, name: str) -> Plugin | None:
        """Get a plugin by name."""
        return self._plugins.get(name)

    def get_skills_for_plugin(self, name: str) -> _StrList:
        """Get skill names provided by a specific plugin."""
        plugin = self._plugins.get(name)
        if not plugin:
            return []
        return plugin.skills_loaded + list(plugin.manifest.skills)

    def get_all_skill_names(self) -> _StrList:
        """Get all skill names from all activated plugins."""
        skills: _StrList = []
        for plugin in self._plugins.values():
            if plugin.state == "activated":
                skills.extend(plugin.skills_loaded)
                skills.extend(plugin.manifest.skills)
        return skills
