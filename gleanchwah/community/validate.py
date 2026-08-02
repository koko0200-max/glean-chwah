"""CLI: validate the GleanChwah Hub registry.

Usage:
    python -m gleanchwah.community.validate [--registry community/registry.json]

Exits non-zero when validation fails (for CI). Reuses the same rules described
in docs/COMMUNITY_ECOSYSTEM_RESEARCH.md ("automatic checks" stage).
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from gleanchwah.community.registry import validate_registry

logger = logging.getLogger(__name__)

DEFAULT_REGISTRY = Path(__file__).resolve().parents[2] / "community" / "registry.json"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate the GleanChwah Hub registry")
    parser.add_argument(
        "--registry", type=Path, default=DEFAULT_REGISTRY, help="path to registry.json"
    )
    parser.add_argument(
        "--no-skill-files",
        action="store_true",
        help="skip checking referenced SKILL.md frontmatter",
    )
    args = parser.parse_args(argv)

    report = validate_registry(args.registry, check_skill_files=not args.no_skill_files)
    if report.ok:
        logger.info(f"✓ registry OK: {args.registry}")
        return 0
    logger.error(f"✗ registry validation failed ({len(report.issues)} issue(s)):")
    logger.info(report.as_text())
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
