"""Tests for the §5.1 plugin-system security gate.

``PluginInstaller`` must route its pip installs through the canonical,
security-hardened ``gleanchwah.core.plugin_manager.PluginManager`` install
gate (no unguarded RCE path).  The legacy ``gleanchwah.plugin.manager``
adapter was removed on 2026-07-26 (P2-2) — plugin logic now has a single
source of truth in ``core.plugin_manager``.
"""

from __future__ import annotations

import pytest

from gleanchwah.plugin.installer import PluginInstaller


def test_installer_uses_secure_install_gate():
    """PluginInstaller._install_from_pip must delegate to the secure gate."""

    class FakeManager:
        def __init__(self):
            self.called_with = None

        def install_from_pip(self, package_name: str):
            self.called_with = package_name
            return "web-search"  # plugin name as the canonical gate returns

    fake = FakeManager()
    installer = PluginInstaller(manager=fake)
    result = installer._install_from_pip("gleanchwah-plugin-web-search")

    assert fake.called_with == "gleanchwah-plugin-web-search"
    assert result["name"] == "web-search"
    assert result["source"] == "pip:gleanchwah-plugin-web-search"


def test_installer_refuses_when_secure_gate_blocks():
    """If the secure gate refuses (returns None), install must fail closed."""

    class FakeManager:
        def install_from_pip(self, package_name: str):
            return None  # refused by namespace/scan/signature gate

    installer = PluginInstaller(manager=FakeManager())
    with pytest.raises(RuntimeError):
        installer._install_from_pip("evil-package")
