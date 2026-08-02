"""Plugin subsystem for GleanChwah.

Re-exports the public surface so callers can do::

    from gleanchwah.plugin import PluginContext, PluginManifest, BasePlugin, \\
        PluginInstaller, PluginEventBus
"""

from gleanchwah.plugin.event_bus_plugin import PluginEventBus
from gleanchwah.plugin.installer import PluginInstaller
from gleanchwah.plugin.sdk import BasePlugin, PluginContext, PluginManifest

__all__ = [
    "BasePlugin",
    "PluginContext",
    "PluginEventBus",
    "PluginInstaller",
    "PluginManifest",
]
