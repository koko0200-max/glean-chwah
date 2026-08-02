"""Skills 文件自动发现 — 扫描目录动态注册技能。

替代 skills/__init__.py 中硬编码 _skill_names 列表的方式，
自动扫描目录中的 skill.py / SKILL.md 文件并动态导入。

扫描目录（按优先级）：
1. gleanchwah/skills/builtin/       — 内置技能（.py 文件）
2. gleanchwah/skills/crystallized/  — 学习循环结晶技能
3. ~/.gleanchwah/skills/community/  — 已安装社区技能

每个 .py 文件需暴露 ``skill_meta`` 字典（含 name/description/category）。
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

# ── 常量 ────────────────────────────────────────────────────────────────────

BUILTIN_DIR = Path(__file__).resolve().parent / "builtin"
CRYSTALLIZED_DIR = Path(__file__).resolve().parent / "crystallized"
COMMUNITY_DIR = Path.home() / ".gleanchwah" / "skills" / "community"

# 排除的文件名（非技能模块）
_EXCLUDED = {
    "__init__",
    "conftest",
    "_template",
    "base",
    "setup",  # 避免误识别为技能
    "config",
    "constants",
    "utils",
    "helpers",
    "types",
}


@dataclass
class DiscoveredSkill:
    """发现的技能模块信息。"""

    name: str
    module_path: str  # Python 导入路径 或文件路径
    source: str  # builtin / crystallized / community
    file_path: str = ""
    meta: dict = field(default_factory=dict)
    loaded: bool = False
    error: str = ""


# ── 内部辅助 ────────────────────────────────────────────────────────────────


def _read_plugin_json(path: Path) -> dict | None:
    """读取 plugin.json；失败返回 None。

    P1 修复：消除原代码中 import json 重复出现的反模式。
    """
    if not path.exists():
        return None
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.debug("读取 plugin.json 失败 %s: %s", path, e)
        return None


# ── 自动发现 ────────────────────────────────────────────────────────────────


def scan_directory(
    directory: Path,
    source: str,
    package_prefix: str = "",
) -> list[DiscoveredSkill]:
    """扫描目录中的技能 .py 文件。

    Args:
        directory: 要扫描的目录。
        source: 来源标签 (builtin/crystallized/community)。
        package_prefix: Python 包导入前缀（如 "gleanchwah.skills.builtin."）。
            为空则表示无法通过 importlib 导入（仅文件路径）。

    Returns:
        DiscoveredSkill 列表。
    """
    if not directory.is_dir():
        return []

    discovered = []
    for py_file in sorted(directory.glob("*.py")):
        stem = py_file.stem
        if stem in _EXCLUDED or stem.startswith("_"):
            continue

        module_path = f"{package_prefix}{stem}" if package_prefix else str(py_file)
        skill = DiscoveredSkill(
            name=stem,
            module_path=module_path,
            source=source,
            file_path=str(py_file),
        )

        # 尝试读取 skill_meta
        if package_prefix:
            try:
                mod = importlib.import_module(module_path)
                if hasattr(mod, "skill_meta"):
                    skill.meta = mod.skill_meta
                    skill.loaded = True
            except Exception as e:
                skill.error = str(e)
                logger.debug("导入技能 %s 失败: %s", module_path, e)
        else:
            # 社区技能：尝试从 plugin.json 读取 meta
            meta = _read_plugin_json(py_file.parent / "plugin.json")
            if meta is not None:
                skill.meta = meta
                skill.loaded = True

        discovered.append(skill)

    return discovered


def _scan_community() -> list[DiscoveredSkill]:
    """扫描社区技能目录（P1 修复：抽取为独立函数 + 复用 _read_plugin_json）。"""
    if not COMMUNITY_DIR.is_dir():
        return []
    discovered: list[DiscoveredSkill] = []
    # 社区技能目录结构: ~/.gleanchwah/skills/community/<name>/skill.py
    for skill_dir in sorted(COMMUNITY_DIR.iterdir()):
        if not skill_dir.is_dir():
            continue
        skill_py = skill_dir / "skill.py"
        if not skill_py.exists():
            continue
        skill = DiscoveredSkill(
            name=skill_dir.name,
            module_path=str(skill_py),
            source="community",
            file_path=str(skill_py),
        )
        meta = _read_plugin_json(skill_dir / "plugin.json")
        if meta is not None:
            skill.meta = meta
            skill.loaded = True
        discovered.append(skill)
    return discovered


# P2 修复：用 lru_cache 缓存扫描结果（社区目录可能含数百技能）
@lru_cache(maxsize=32)
def auto_discover(
    include_builtin: bool = True,
    include_crystallized: bool = True,
    include_community: bool = True,
) -> tuple[DiscoveredSkill, ...]:
    """自动发现所有技能。

    P2 修复：返回 tuple 以便 lru_cache 兼容，并缓存结果避免重复扫描。

    Args:
        include_builtin: 扫描内置技能目录。
        include_crystallized: 扫描结晶技能目录。
        include_community: 扫描社区已安装技能目录。

    Returns:
        所有发现的技能元组（按来源优先级排序）。
    """
    all_skills: list[DiscoveredSkill] = []

    if include_builtin:
        all_skills.extend(
            scan_directory(
                BUILTIN_DIR,
                source="builtin",
                package_prefix="gleanchwah.skills.builtin.",
            )
        )

    if include_crystallized:
        all_skills.extend(
            scan_directory(
                CRYSTALLIZED_DIR,
                source="crystallized",
                package_prefix="gleanchwah.skills.crystallized.",
            )
        )

    if include_community:
        all_skills.extend(_scan_community())

    return tuple(all_skills)


def invalidate_cache() -> None:
    """清空 auto_discover 缓存（在新增/删除技能后调用）。"""
    auto_discover.cache_clear()


def discover_and_load(
    include_builtin: bool = True,
    include_crystallized: bool = True,
    include_community: bool = False,  # P1 修复：默认 False 保持向后兼容
) -> dict[str, object]:
    """自动发现并导入所有可加载的技能模块。

    P1 修复：增加参数控制是否加载社区技能。
    P1 修复：合并三来源的加载逻辑，错误统一 warning 级别。

    Args:
        include_builtin: 加载内置技能。
        include_crystallized: 加载结晶技能。
        include_community: 加载社区技能（默认 False，需要显式开启）。

    Returns:
        {skill_name: module} 字典（仅成功加载的）。
    """
    sources = []
    if include_builtin:
        sources.append("builtin")
    if include_crystallized:
        sources.append("crystallized")
    if include_community:
        sources.append("community")

    loaded: dict[str, object] = {}
    for skill in auto_discover(
        include_builtin=include_builtin,
        include_crystallized=include_crystallized,
        include_community=include_community,
    ):
        if not skill.loaded or skill.source not in sources:
            continue
        # builtin/crystallized 通过 module_path 导入，community 通过 file_path spec
        if skill.source == "community":
            # 社区技能：动态加载文件路径
            try:
                spec = importlib.util.spec_from_file_location(
                    f"gleanchwah_community_{skill.name}", skill.file_path
                )
                if spec is None or spec.loader is None:
                    continue
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)  # noqa: S102 — 显式社区代码加载
                loaded[skill.name] = mod
            except Exception as e:
                logger.warning("加载社区技能 %s 失败: %s", skill.name, e)
        else:
            try:
                mod = importlib.import_module(skill.module_path)
                loaded[skill.name] = mod
            except Exception as e:
                logger.warning("加载技能 %s 失败: %s", skill.name, e)
    return loaded


def discover_meta_list(
    include_builtin: bool = True,
    include_crystallized: bool = True,
    include_community: bool = True,
) -> list[dict]:
    """自动发现并返回所有技能的 skill_meta 列表。

    Returns:
        skill_meta 字典列表（仅成功加载的）。
    """
    metas: list[dict] = []
    for skill in auto_discover(
        include_builtin=include_builtin,
        include_crystallized=include_crystallized,
        include_community=include_community,
    ):
        if skill.loaded and skill.meta:
            metas.append(skill.meta)
    return metas


def discover_summary(
    include_builtin: bool = True,
    include_crystallized: bool = True,
    include_community: bool = True,
) -> dict[str, int]:
    """返回各来源的技能发现统计。"""

    skills = auto_discover(
        include_builtin=include_builtin,
        include_crystallized=include_crystallized,
        include_community=include_community,
    )
    counts = Counter(s.source for s in skills)
    loaded = Counter(s.source for s in skills if s.loaded)
    return {
        "builtin_total": counts.get("builtin", 0),
        "builtin_loaded": loaded.get("builtin", 0),
        "crystallized_total": counts.get("crystallized", 0),
        "crystallized_loaded": loaded.get("crystallized", 0),
        "community_total": counts.get("community", 0),
        "community_loaded": loaded.get("community", 0),
    }
