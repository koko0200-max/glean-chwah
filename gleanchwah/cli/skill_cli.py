"""Skill CLI — 技能注册中心命令行工具（UPGRADE_PLAN 方案一 Phase 1）。

支持操作：
  - gleanchwah-skill init <name>    生成技能骨架
  - gleanchwah-skill search <query>  搜索注册中心
  - gleanchwah-skill install <name>  安装技能
  - gleanchwah-skill update --all    更新所有技能
  - gleanchwah-skill list            列出已安装技能
  - gleanchwah-skill publish         发布技能到注册中心

Usage::

    gleanchwah-skill init my-skill --category data
    gleanchwah-skill search "数据分析"
    gleanchwah-skill install supply-chain-analyzer
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

# ── Constants ──────────────────────────────────────────────────────────────

SKILLS_DIR = Path.home() / ".gleanchwah" / "skills" / "community"
REGISTRY_URL = (
    "https://gitee.com/api/v5/repos/koko0200/glean-chwah/contents/community/registry.json"
)


# ── init ───────────────────────────────────────────────────────────────────


def _write_skill_py(target: Path, name: str, args: argparse.Namespace) -> None:
    (target / "skill.py").write_text(
        f"""skill_meta = {{
    "name": "{name}",
    "description": "{args.description or "TODO: describe this skill"}",
    "category": "{args.category}",
    "version": "0.1.0",
    "author": "{args.author or "unknown"}",
}}

async def execute(args: dict, context: dict) -> str:
    \"\"\"Skill entry point.\"\"\"
    return "Hello from {name}!"
""",
        encoding="utf-8",
    )


def _write_skill_md(target: Path, name: str, args: argparse.Namespace) -> None:
    (target / "SKILL.md").write_text(
        f"""---
name: {name}
version: 0.1.0
description: {args.description or "TODO"}
category: {args.category}
author: {args.author or "unknown"}
---

# {name}

## Usage

Describe how to use this skill.
""",
        encoding="utf-8",
    )


def _write_plugin_json(target: Path, name: str) -> None:
    (target / "plugin.json").write_text(
        json.dumps(
            {
                "name": name,
                "version": "0.1.0",
                "entry_point": "skill.execute",
                "depends_on": [],
                "min_gleanchwah_version": "0.7.0",
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )


def _write_test_file(target: Path) -> None:
    (target / "tests").mkdir()
    (target / "tests" / "test_skill.py").write_text(
        """import pytest
from skill import execute

@pytest.mark.asyncio
async def test_execute():
    result = await execute({}, {})
    assert "Hello" in result
""",
        encoding="utf-8",
    )


def cmd_init(args: argparse.Namespace) -> int:
    """生成技能骨架目录。"""
    name = args.name
    target = Path.cwd() / name
    if target.exists():
        print(f"ERROR: {target} already exists")
        return 1

    target.mkdir(parents=True)
    _write_skill_py(target, name, args)
    _write_skill_md(target, name, args)
    _write_plugin_json(target, name)
    _write_test_file(target)

    print(f"✓ Created skill: {name}/")
    print("  ├── skill.py")
    print("  ├── SKILL.md")
    print("  ├── plugin.json")
    print("  └── tests/test_skill.py")
    print(f"\nNext: cd {name} && gleanchwah-skill publish")
    return 0


# ── search ─────────────────────────────────────────────────────────────────


def cmd_search(args: argparse.Namespace) -> int:
    """搜索注册中心技能。"""
    query = args.query
    try:
        import urllib.request

        # nosec B310 — REGISTRY_URL is a hardcoded Gitee HTTPS endpoint (not user input)
        resp = urllib.request.urlopen(REGISTRY_URL, timeout=10)
        data = json.loads(resp.read())
        # registry.json 可能是 {"skills": [...]} 或直接是 list
        skills = data.get("skills", data) if isinstance(data, dict) else data
        if isinstance(skills, dict):
            skills = list(skills.values())
    except Exception as e:
        print(f"Warning: Could not fetch registry ({e}). Local search only.")
        return _local_search(query)

    # Filter
    matches = []
    for s in skills:
        if not isinstance(s, dict):
            continue
        name = s.get("name", "")
        desc = s.get("description", "")
        if query.lower() in name.lower() or query.lower() in desc.lower():
            matches.append(s)

    if not matches:
        print(f"No skills found for: {query}")
        return 0

    print(f"\nFound {len(matches)} skills:\n")
    for s in matches[:20]:
        print(f"  {s.get('name', '?'):<30} {s.get('version', '?'):<10} ⭐{s.get('rating', 0)}")
        desc = s.get("description", "")
        if desc:
            print(f"    {desc[:80]}")
    return 0


def _local_search(query: str) -> int:
    """本地已安装技能搜索。"""
    if not SKILLS_DIR.exists():
        print("No skills installed. Use 'gleanchwah-skill install <name>' to get started.")
        return 0

    matches = []
    for d in SKILLS_DIR.iterdir():
        if not d.is_dir():
            continue
        meta_file = d / "plugin.json"
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                name = meta.get("name", d.name)
                if query.lower() in name.lower():
                    matches.append(meta)
            except Exception as _exc:
                pass

    if not matches:
        print(f"No local skills found for: {query}")
        return 0

    print(f"\nLocal skills matching '{query}':\n")
    for m in matches:
        print(f"  {m.get('name', '?'):<30} v{m.get('version', '?')}")
    return 0


# ── install ────────────────────────────────────────────────────────────────


def cmd_install(args: argparse.Namespace) -> int:
    """安装远程技能到本地。"""
    name = args.name
    target = SKILLS_DIR / name
    if target.exists():
        print(f"Skill '{name}' already installed. Use 'gleanchwah-skill update {name}' to update.")
        return 0

    # 搜索注册中心
    try:
        import urllib.request

        # nosec B310 — REGISTRY_URL is a hardcoded Gitee HTTPS endpoint (not user input)
        resp = urllib.request.urlopen(REGISTRY_URL, timeout=10)
        data = json.loads(resp.read())
        skills = data.get("skills", data) if isinstance(data, dict) else data
        if isinstance(skills, dict):
            skills = list(skills.values())
    except Exception as _exc:
        print("Registry not available. Try manual install.")
        return 1

    # 找匹配的技能
    match = None
    for s in skills:
        if isinstance(s, dict) and s.get("name") == name:
            match = s
            break

    if not match:
        print(f"Skill '{name}' not found in registry.")
        return 1

    # 下载并安装
    download_url = match.get("download_url", "")
    if not download_url:
        print(f"Skill '{name}' has no download URL.")
        return 1

    print(f"Installing {name} v{match.get('version')}...")
    target.mkdir(parents=True)

    try:
        import urllib.request

        urllib.request.urlretrieve(download_url, str(target / "skill.py"))
    except Exception as e:
        print(f"Download failed: {e}")
        shutil.rmtree(target, ignore_errors=True)
        return 1

    # 写 plugin.json
    (target / "plugin.json").write_text(
        json.dumps(
            {
                "name": match.get("name", name),
                "version": match.get("version", "0.1.0"),
                "entry_point": match.get("entry_point", "skill.execute"),
                "installed_at": str(Path.cwd()),
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"✓ Installed: {name}")
    return 0


# ── update ─────────────────────────────────────────────────────────────────


def cmd_update(args: argparse.Namespace) -> int:
    """更新已安装技能。"""
    if args.all:
        if not SKILLS_DIR.exists():
            print("No skills installed.")
            return 0
        for d in SKILLS_DIR.iterdir():
            if not d.is_dir():
                continue
            name = d.name
            print(f"  Checking {name}...")
            _check_update(name)
        return 0

    if args.name:
        _check_update(args.name)
        return 0

    print("Use --all or specify a skill name.")
    return 1


def _check_update(name: str) -> None:
    """检查单个技能的更新。"""
    target = SKILLS_DIR / name
    meta_file = target / "plugin.json"
    if not meta_file.exists():
        print(f"  {name}: no plugin.json, skipping")
        return

    try:
        local = json.loads(meta_file.read_text(encoding="utf-8"))
        local_ver = local.get("version", "0.0.0")

        # Check registry
        import urllib.request

        # nosec B310 — REGISTRY_URL is a hardcoded Gitee HTTPS endpoint (not user input)
        resp = urllib.request.urlopen(REGISTRY_URL, timeout=10)
        data = json.loads(resp.read())
        skills = data.get("skills", data) if isinstance(data, dict) else data
        if isinstance(skills, dict):
            skills = list(skills.values())

        for s in skills:
            if isinstance(s, dict) and s.get("name") == name:
                remote_ver = s.get("version", "0.0.0")
                if remote_ver != local_ver:
                    print(f"  {name}: v{local_ver} → v{remote_ver} (update available)")
                else:
                    print(f"  {name}: v{local_ver} (up to date)")
                return
    except Exception as _exc:
        pass
    print(f"  {name}: could not check")


# ── list ───────────────────────────────────────────────────────────────────


def cmd_list(args: argparse.Namespace) -> int:
    """列出所有已安装技能。"""
    if not SKILLS_DIR.exists():
        print("No skills installed.")
        return 0

    installed = []
    for d in sorted(SKILLS_DIR.iterdir()):
        if not d.is_dir():
            continue
        meta_file = d / "plugin.json"
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                installed.append(meta)
            except Exception as _exc:
                installed.append({"name": d.name, "version": "?"})

    if not installed:
        print("No skills installed.")
        return 0

    print(f"\nInstalled skills ({len(installed)}):\n")
    for m in installed:
        print(f"  {m.get('name', '?'):<30} v{m.get('version', '?')}")
    return 0


# ── publish ────────────────────────────────────────────────────────────────


def cmd_publish(args: argparse.Namespace) -> int:
    """发布技能到注册中心。"""
    cwd = Path.cwd()
    plugin_file = cwd / "plugin.json"
    if not plugin_file.exists():
        print("ERROR: No plugin.json found. Run from skill directory.")
        return 1

    meta = json.loads(plugin_file.read_text(encoding="utf-8"))
    print(f"Publishing: {meta['name']} v{meta['version']}")
    print("  (Submit via registry server API — see docs for details)")
    print(f"  POST {REGISTRY_URL.replace('contents', 'issues')}")
    return 0


# ── Main ───────────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(description="GleanChwah Skill CLI")
    sub = parser.add_subparsers(dest="command")

    # init
    p = sub.add_parser("init", help="Create new skill skeleton")
    p.add_argument("name", help="Skill name")
    p.add_argument("--category", default="general", help="Skill category")
    p.add_argument("--author", default="unknown", help="Author name")
    p.add_argument("--description", default="", help="Short description")

    # search
    p = sub.add_parser("search", help="Search skill registry")
    p.add_argument("query", help="Search keyword")

    # install
    p = sub.add_parser("install", help="Install skill from registry")
    p.add_argument("name", help="Skill name")

    # update
    p = sub.add_parser("update", help="Update installed skills")
    p.add_argument("--all", action="store_true", help="Update all")
    p.add_argument("name", nargs="?", default=None, help="Skill name")

    # list
    sub.add_parser("list", help="List installed skills")

    # publish
    sub.add_parser("publish", help="Publish skill to registry")

    args = parser.parse_args()

    if args.command == "init":
        return cmd_init(args)
    elif args.command == "search":
        return cmd_search(args)
    elif args.command == "install":
        return cmd_install(args)
    elif args.command == "update":
        return cmd_update(args)
    elif args.command == "list":
        return cmd_list(args)
    elif args.command == "publish":
        return cmd_publish(args)
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
