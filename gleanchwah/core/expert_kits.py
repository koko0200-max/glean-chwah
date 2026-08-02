"""ExpertKits — pre-configured skill bundles for common roles.

Each expert kit maps a professional role (developer, data analyst, etc.)
to a curated set of skill names that can be bulk-applied to a skill
system.  Kits can be loaded from JSON files in ``skills/kits/`` or
created programmatically.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from gleanchwah.types import ExpertKit, Skill, SkillSource, SkillState

logger = logging.getLogger(__name__)

# Module-level aliases avoid shadowing the built-in ``list`` type by methods
# named ``list`` inside the class scope.
_ExpertKitList = list[ExpertKit]
_StrList = list[str]

# ── Kits directory ─────────────────────────────────────────────────────────

KITS_DIR = Path(__file__).resolve().parent.parent.parent / "skills" / "kits"


# ── ExpertKits ─────────────────────────────────────────────────────────────


class ExpertKits:
    """Registry of expert kits with file-based and programmatic loading.

    Typical usage::

        kits = ExpertKits()
        kits.scan_directory()          # load from skills/kits/
        kit = kits.get("developer")
        kit.apply("developer", skill_system)
    """

    def __init__(self) -> None:
        self._kits: dict[str, ExpertKit] = {}

    # ── Directory scanning ─────────────────────────────────────────────────

    def scan_directory(self, dir_path: str | Path | None = None) -> int:
        """Scan a directory for .json kit files and load them.

        Args:
            dir_path: Path to scan.  Defaults to ``skills/kits/``.

        Returns:
            Number of kits loaded.
        """
        base = Path(dir_path or KITS_DIR).expanduser().resolve()
        if not base.is_dir():
            logger.warning("Kits directory not found: %s", base)
            return 0

        count = 0
        for f in sorted(base.glob("*.json")):
            try:
                kit = self.load_from_file(str(f))
                self._kits[kit.name] = kit
                count += 1
            except Exception as e:
                logger.warning("Failed to load kit from %s: %s", f.name, e)
        logger.debug("Scanned %s — loaded %d kits", base, count)
        return count

    # ── Access ─────────────────────────────────────────────────────────────

    def get(self, name: str) -> ExpertKit | None:
        """Retrieve an expert kit by name.

        Args:
            name: Kit name (e.g. ``"developer"``, ``"pm"``).

        Returns:
            The ``ExpertKit``, or ``None`` if not found.
        """
        return self._kits.get(name)

    def list(self) -> _ExpertKitList:
        """Return all registered expert kits."""
        return list(self._kits.values())

    def names(self) -> _StrList:
        """Return the names of all available kits."""
        return list(self._kits.keys())

    # ── Apply ──────────────────────────────────────────────────────────────

    def apply(self, name: str, skill_system: Any) -> int:
        """Apply an expert kit to a skill system.

        For each skill name in the kit, this method creates a minimal
        ``Skill`` object and registers it if it does not already exist.

        Args:
            name: Kit name to apply.
            skill_system: A ``SkillSystem`` instance (duck-typed via
                          ``register`` and ``get`` methods).

        Returns:
            Number of skills registered.

        Raises:
            ValueError: If the kit *name* is unknown.
        """
        kit = self._kits.get(name)
        if not kit:
            raise ValueError(f"Unknown expert kit: {name!r}. Available: {self.names()}")

        registered = 0
        for skill_name in kit.skills:
            if skill_system.get(skill_name) is not None:
                continue  # already registered
            skill = Skill(
                name=skill_name,
                description=f"Part of the {name} expert kit",
                source=SkillSource.builtin,
                state=SkillState.active,
                category=name,
                version="1.0.0",
            )
            skill_system.register(skill)
            registered += 1

        logger.debug(
            "Applied kit %r: %d skills registered, %d already present",
            name,
            registered,
            len(kit.skills) - registered,
        )
        return registered

    # ── File-based loading ─────────────────────────────────────────────────

    def load_from_file(self, path: str | Path) -> ExpertKit:
        """Load an expert kit from a JSON file.

        Expected JSON structure::

            {
                "name": "my_kit",
                "description": "...",
                "skills": ["skill_a", "skill_b"],
                "icon": "🔧"
            }

        Args:
            path: Path to the JSON file.

        Returns:
            The loaded ``ExpertKit``.

        Raises:
            FileNotFoundError: If the file does not exist.
            json.JSONDecodeError: If the file is not valid JSON.
        """
        p = Path(path).expanduser()
        with open(p, encoding="utf-8") as f:
            data: dict[str, Any] = json.load(f)

        kit = ExpertKit(
            name=data["name"],
            description=data.get("description", ""),
            skills=data.get("skills", []),
            icon=data.get("icon", "🧰"),
        )
        logger.debug("Loaded expert kit from %s: %s", p, kit.name)
        return kit
