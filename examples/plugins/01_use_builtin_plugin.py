"""Discover, load and activate plugins.

Demonstrates: ``gleanchwah.core.plugin_manager.PluginManager`` lifecycle
(discovered → loaded → activated). A plugin is a directory containing a
``plugin.json`` manifest, optional ``hooks.py`` and ``skills/``.
Expected output: the discovered plugin table; state transitions for the
first plugin found (or a friendly note if none are installed).

Run (no API key needed):
    python examples/plugins/01_use_builtin_plugin.py
"""

from gleanchwah.core.plugin_manager import PluginManager


def main() -> None:
    # Scans both the built-in plugin dir and ~/.gleanchwah/plugins/.
    mgr = PluginManager()
    count = mgr.discover_all()
    print(f"Discovered {count} plugin(s)")

    plugins = mgr.list()
    if not plugins:
        print("No plugins installed yet — try:")
        print("  mgr.install_from_dir('examples/plugins/report_scheduler')")
        print("  (see 02_install_from_pip.py for the pip route)")
        return

    print(f"\n{'Name':<24} {'Version':<10} {'State':<12} Description")
    print("-" * 72)
    for p in plugins:
        m = p.manifest
        print(f"{m.name:<24} {m.version:<10} {p.state:<12} "
              f"{m.description[:30]}")

    # Walk the first plugin through its lifecycle.
    name = plugins[0].manifest.name
    if mgr.load(name):                       # discovered → loaded
        print(f"\nLoaded '{name}' "
              f"(skills: {mgr.get_skills_for_plugin(name)})")
    if mgr.activate(name):                   # loaded → activated
        print(f"Activated '{name}' -> state={mgr.get(name).state}")

    # Deactivate when done (plugins keep running until you do).
    mgr.deactivate(name)
    print(f"Deactivated '{name}'")


if __name__ == "__main__":
    try:
        main()
        print("✅ 01_use_builtin_plugin finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
