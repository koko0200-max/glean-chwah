"""Install plugins from pip or from a local directory.

Demonstrates: ``PluginManager.list_available_plugins()`` (the mini
marketplace index), ``install_from_pip()`` and ``install_from_dir()``.
Expected output: the available-plugin listing; the pip install only
runs when GLEANCHWAH_EXAMPLE_PIP_INSTALL=1 is set (it hits the network).

Run (no API key needed):
    python examples/plugins/02_install_from_pip.py
"""

import os

from gleanchwah.core.plugin_manager import PluginManager


def main() -> None:
    mgr = PluginManager()

    # 1. Browse the plugin index. Tries a live PyPI query first (can be
    #    slow on a cold network), then falls back to a built-in list.
    available = PluginManager.list_available_plugins(query="gleanchwah")
    print(f"{len(available)} plugin(s) in the index:")
    for item in available[:8]:
        print(f"- {item['name']} ({item['version']}): "
              f"{item.get('summary', '')[:50]}")

    # 2. Install from pip — packages named gleanchwah-plugin-*.
    #    Guarded behind an env var because it needs network access.
    if os.getenv("GLEANCHWAH_EXAMPLE_PIP_INSTALL") == "1":
        pkg = os.getenv("GLEANCHWAH_EXAMPLE_PIP_PKG", "gleanchwah-plugin-hello")
        name = mgr.install_from_pip(pkg)
        if name:
            print(f"Installed '{name}' from pip — activating…")
            mgr.load(name)
            mgr.activate(name)
        else:
            print(f"pip install of {pkg!r} failed (see logs)")
    else:
        print("\nSkipping live pip install "
              "(set GLEANCHWAH_EXAMPLE_PIP_INSTALL=1 to enable).")

    # 3. Offline alternative: install from a local plugin directory that
    #    contains a plugin.json manifest.
    #    name = mgr.install_from_dir("path/to/my_plugin")


if __name__ == "__main__":
    try:
        main()
        print("✅ 02_install_from_pip finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
