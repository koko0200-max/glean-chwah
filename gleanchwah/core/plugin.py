"""Plugin — dataclass for installable GleanChwah plugins."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class PluginManifest:
    """Metadata from a plugin's plugin.json manifest file."""

    name: str
    version: str
    description: str = ""
    author: str = ""
    homepage: str = ""
    license: str = ""
    min_gleanchwah_version: str = "0.1.0"
    skills: list[str] = field(default_factory=list)  # skill names this plugin provides
    depends_on: list[str] = field(default_factory=list)  # plugin name dependencies
    conflicts_with: list[str] = field(default_factory=list)  # incompatible plugins
    entry_point: str = ""  # Python module path, e.g. "plugin.my_plugin.hooks"
    icon: str = "🔌"


@dataclass
class Plugin:
    """A loaded plugin instance in the system."""

    manifest: PluginManifest
    install_path: str  # absolute path to plugin directory
    state: str = "discovered"  # discovered → loaded → activated → deactivated → error
    skills_loaded: list[str] = field(default_factory=list)
    hooks: Any | None = None  # reference to loaded hook module
    installed_at: datetime = field(default_factory=datetime.now)
    error: str | None = None
