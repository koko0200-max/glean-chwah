"""CLI entry-point for the ``gleanchwah.community`` package.

Thin wrapper over :class:`gleanchwah.community.hub.Hub` so contributors can
inspect and search the local community ecosystem without writing Python.

Usage::

    python -m gleanchwah.community stats
    python -m gleanchwah.community list                # all categories
    python -m gleanchwah.community list prompts        # one category
    python -m gleanchwah.community info agents code-reviewer
    python -m gleanchwah.community search "review"
    python -m gleanchwah.community validate            # registry sanity (CI)

All subcommands exit non-zero on user error so this is CI-safe.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from gleanchwah.community.hub import Hub

# Map CLI category names → Hub attribute names.  Kept here (not on Hub) so the
# Hub stays generic and we can rename CLI terms without touching the runtime.
_CATEGORIES = {
    "prompts": "prompts",
    "agents": "agents",
    "workflows": "workflows",
    "packs": "packs",
    "mcp-servers": "mcp_servers",
}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m gleanchwah.community",
        description="GleanChwah community Hub CLI — list, search, inspect",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="override the community root (default: repo 'community/' dir)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True, metavar="<subcommand>")

    sub.add_parser("stats", help="print per-category counts")
    list_p = sub.add_parser("list", help="list entries (all categories or one)")
    list_p.add_argument(
        "category",
        nargs="?",
        choices=sorted(_CATEGORIES),
        help="optional category filter",
    )
    info_p = sub.add_parser("info", help="show full JSON for one entry")
    info_p.add_argument("category", choices=sorted(_CATEGORIES))
    info_p.add_argument("name")
    search_p = sub.add_parser("search", help="search across all categories")
    search_p.add_argument("keyword")
    sub.add_parser("validate", help="validate registry.json (CI gate)")
    return parser


def _print_table(rows: list[tuple[str, str, str]]) -> None:
    if not rows:
        print("(no entries)")
        return
    name_w = max(len(r[0]) for r in rows)
    cat_w = max(len(r[1]) for r in rows)
    for name, cat, desc in rows:
        print(f"{name:<{name_w}}  {cat:<{cat_w}}  {desc}")


def _list(hub: Hub, category: str | None) -> int:
    rows: list[tuple[str, str, str]] = []
    cats = [_CATEGORIES[category]] if category else list(_CATEGORIES.values())
    for cli_name, attr in _CATEGORIES.items():
        if attr not in cats:
            continue
        for entry in getattr(hub, attr).list():
            rows.append(
                (
                    str(entry.get("name", "?")),
                    cli_name,
                    str(entry.get("description", "")),
                )
            )
    rows.sort(key=lambda r: (r[1], r[0]))
    _print_table(rows)
    return 0


def _info(hub: Hub, category: str, name: str) -> int:
    attr = _CATEGORIES[category]
    for entry in getattr(hub, attr).list():
        if entry.get("name") == name:
            print(json.dumps(entry, ensure_ascii=False, indent=2))
            return 0
    print(f"error: '{name}' not found in '{category}'", file=sys.stderr)
    return 1


def _search(hub: Hub, keyword: str) -> int:
    hits = hub.search(keyword)
    total = sum(len(v) for v in hits.values())
    if total == 0:
        print(f"(no matches for {keyword!r})")
        return 0
    print(f"found {total} match(es) for {keyword!r}:")
    for cli_name, attr in _CATEGORIES.items():
        if not hits.get(attr):
            continue
        print(f"  [{cli_name}]")
        for entry in hits[attr]:
            print(f"    - {entry.get('name')}: {entry.get('description', '')}")
    return 0


def _validate() -> int:
    # Delegate to the registry validator (separate CI contract).
    from gleanchwah.community.validate import main as validate_main

    return validate_main([])


def main(argv=None) -> int:  # noqa: D401 — simple CLI main
    parser = _build_parser()
    args = parser.parse_args(argv)
    hub = Hub(root=args.root)

    if args.cmd == "stats":
        for k, v in hub.stats().items():
            print(f"{k:<12} {v}")
        return 0
    if args.cmd == "list":
        cat = getattr(args, "category", None)
        return _list(hub, cat)
    if args.cmd == "info":
        return _info(hub, args.category, args.name)
    if args.cmd == "search":
        return _search(hub, args.keyword)
    if args.cmd == "validate":
        return _validate()

    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
