"""A minimal custom plugin, loaded and driven by hand.

Demonstrates: subclassing ``BasePlugin`` (on_load / on_event /
on_unload), building a ``PluginContext``, and reacting to events from
the ``EventBus``. In production you'd ship this class in a plugin
directory with a manifest; here we wire it manually to show the SDK.
Expected output: the plugin registering a skill and counting events.

Run (no API key needed):
    python examples/plugins/03_simple_custom_plugin.py
"""

import asyncio
import tempfile

from gleanchwah.core import EventBus, SkillSystem
from gleanchwah.plugin.sdk import BasePlugin, PluginContext
from gleanchwah.types import Event, Skill


class GreeterPlugin(BasePlugin):
    """Registers a skill on load and counts interaction events."""

    name = "greeter"
    version = "0.1.0"
    description = "Says hi and counts finished interactions"

    async def on_load(self, context: PluginContext) -> None:
        self.ctx = context
        self.seen = 0
        # Plugins typically contribute skills to the shared registry.
        context.skill_system.register(Skill(
            name="greet-user",
            description="Greet the user by name",
            category="social",
            instructions="Greet warmly, use the user's name if known.",
        ))
        print(f"[{self.name}] loaded; data_dir={context.data_dir}")

    async def on_event(self, event: Event) -> None:
        if event.type == Event.INTERACTION_END:
            self.seen += 1
            print(f"[{self.name}] interaction #{self.seen} ended")

    async def on_unload(self, context: PluginContext) -> None:
        print(f"[{self.name}] unloaded after {self.seen} interaction(s)")


async def main() -> None:
    bus = EventBus()
    skills = SkillSystem(db_path="./_example_skills.db")

    with tempfile.TemporaryDirectory() as data_dir:
        ctx = PluginContext(config={}, skill_system=skills, memory=None,
                            event_bus=bus, model_factory=None,
                            data_dir=data_dir)
        plugin = GreeterPlugin()
        await plugin.on_load(ctx)

        # Simulate two agent interactions ending.
        for i in range(2):
            await plugin.on_event(Event(type=Event.INTERACTION_END,
                                        data={"trace_id": f"t{i}"}))
        await plugin.on_unload(ctx)

    print("Registered skill:", skills.get("greet-user").name)
    skills.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
        print("✅ 03_simple_custom_plugin finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
