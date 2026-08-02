"""List and search the skill registry.

Demonstrates: ``SkillSystem.scan_directory()``, ``list()`` with filters,
and full-text ``find()``.
Expected output: a table of built-in skills, then the skills matching
category "developer" and the query "pdf".

Run (no API key needed):
    python examples/skills/01_list_skills.py
"""

from pathlib import Path

import gleanchwah.skills.builtin as builtin_pkg
from gleanchwah.core import SkillSystem
from gleanchwah.types import SkillSource


def main() -> None:
    skills = SkillSystem(db_path="./_example_skills.db")

    # Import the ~28 built-in skills shipped with GleanChwah.
    builtin_dir = Path(builtin_pkg.__file__).parent
    loaded = skills.scan_directory(builtin_dir)
    print(f"Scanned {loaded} skills from {builtin_dir.name}/\n")

    # 1. Full listing.
    print(f"{'Name':<24} {'Category':<12} {'Source':<8} Description")
    print("-" * 78)
    for s in skills.list()[:12]:  # first dozen to keep output short
        print(f"{s.name:<24} {s.category:<12} {s.source.value:<8} "
              f"{s.description[:30]}")

    # 2. Filter by category / source.
    dev = skills.list(category="developer")
    print(f"\nDeveloper skills: {[s.name for s in dev]}")

    builtin_only = skills.list(source=SkillSource.builtin)
    print(f"Built-in count: {len(builtin_only)}")

    # 3. Free-text search over name + description.
    hits = skills.find("pdf")
    print(f"Skills matching 'pdf': {[s.name for s in hits]}")

    skills.close()


if __name__ == "__main__":
    try:
        main()
        print("✅ 01_list_skills finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
