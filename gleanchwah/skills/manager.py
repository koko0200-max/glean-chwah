"""统一技能包管理器（Unified Skill Manager）。

融合三套并行 skill 机制为单一入口：
1. SkillPackImporter — 本地目录/zip 导入（SKILL.md 规范）
2. registry.json — Gitee 远程注册中心下载
3. SkillMarket — 多租户组织级市场（可选）

支持 opkg-style 安装语法：
    gleanchwah skill install openpackage://essentials
    gleanchwah skill install /path/to/skill
    gleanchwah skill install skill.zip
    gleanchwah skill install essentials
    gleanchwah skill pack install data-analysis-pack
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# ── 常量 ────────────────────────────────────────────────────────────────────


def _gleanchwah_home() -> Path:
    """P2 修复：支持 XDG_CONFIG_HOME 环境变量。

    优先级：
    1. $GLEANCHWAH_HOME 环境变量（强制覆盖）
    2. $XDG_CONFIG_HOME/gleanchwah（XDG 标准）
    3. ~/.gleanchwah（默认）
    """
    env = os.environ.get("GLEANCHWAH_HOME")
    if env:
        return Path(env)
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "gleanchwah"
    return Path.home() / ".gleanchwah"


_HOME = _gleanchwah_home()
HOME_SKILLS_DIR = _HOME / "skills" / "community"
HOME_PACKS_DIR = _HOME / "packs"
REGISTRY_CACHE = _HOME / "cache" / "registry.json"
REGISTRY_CACHE_TTL = 300  # 秒

REGISTRY_URL = (
    "https://gitee.com/api/v5/repos/koko0200/glean-chwah/contents/community/registry.json"
)

# 项目内技能包目录（fallback）
PROJECT_PACKS_DIR = Path(__file__).resolve().parents[2] / "community" / "packs"

# opkg-style 前缀
OPKG_PREFIX = "openpackage://"


# ── 输入校验常量（P0 安全修复） ─────────────────────────────────────────────
# 技能名必须以字母数字开头，仅允许 [a-zA-Z0-9_-]，长度 1-50。
# 这能阻止通过换行符/引号注入 Python 或 YAML 代码的攻击。
_SAFE_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,49}$")
_MAX_NAME_LEN = 50
_MAX_CATEGORY_LEN = 30
_MAX_AUTHOR_LEN = 100
_MAX_DESC_LEN = 500
# 控制字符正则（用于清洗描述/作者/分类字段）
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class InvalidSkillNameError(ValueError):
    """技能名不合法（包含非法字符或长度超限）。"""


# ── 数据类 ──────────────────────────────────────────────────────────────────


@dataclass
class InstallResult:
    """安装操作结果。"""

    success: bool
    name: str = ""
    version: str = ""
    source: str = ""  # registry / local-dir / local-zip / pack
    path: str = ""
    message: str = ""
    skills: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class SkillInfo:
    """已安装技能的元信息。"""

    name: str
    version: str = "0.0.0"
    category: str = "general"
    description: str = ""
    source: str = "unknown"
    path: str = ""
    installed_at: str = ""


# ── SkillManager ────────────────────────────────────────────────────────────


class SkillManager:
    """统一技能包管理器。

    Args:
        skills_dir: 已安装技能落盘目录。
        packs_dir: 技能包定义目录。
        registry_url: 远程注册中心 URL。
    """

    # ── 输入校验（P0 安全修复） ──────────────────────────────────────────
    @staticmethod
    def _validate_name(name: str) -> str:
        """校验技能名合法性（P0 修复：阻止注入）。

        合法名：以字母数字开头，仅含 [a-zA-Z0-9_-]，长度 1-50。
        不合法抛 :class:`InvalidSkillNameError`。
        """
        if not isinstance(name, str):
            raise InvalidSkillNameError(f"技能名必须是字符串，得到 {type(name).__name__}")
        if not name:
            raise InvalidSkillNameError("技能名不能为空")
        if len(name) > _MAX_NAME_LEN:
            raise InvalidSkillNameError(f"技能名长度 {len(name)} 超过最大 {_MAX_NAME_LEN}")
        if not _SAFE_NAME_RE.match(name):
            raise InvalidSkillNameError(
                f"技能名包含非法字符（仅允许 a-zA-Z0-9_-，且必须以字母数字开头）: {name!r}"
            )
        # 阻断路径穿越
        if name in {".", ".."}:
            raise InvalidSkillNameError(f"技能名不允许为路径别名: {name!r}")
        return name

    @staticmethod
    def _sanitize_field(value: str, field_name: str, max_len: int) -> str:
        """清洗自由文本字段（category/author/description）。

        步骤：
        1. 去除控制字符（包括换行符 \\n/\\r/\\t）— 防止 Python/YAML 注入
        2. 去除反斜杠、双引号、单引号 — 防止字符串边界逃逸
        3. 限制长度 — 防止 DoS
        """
        if not isinstance(value, str):
            value = str(value)
        # 移除控制字符（含换行）
        value = _CONTROL_CHARS_RE.sub("", value)
        value = value.replace("\n", "").replace("\r", "").replace("\t", " ")
        # 去除反斜杠与引号（防止字符串边界逃逸注入）
        value = value.replace("\\", "").replace('"', "'").replace("'", "")
        # 限制长度
        if len(value) > max_len:
            value = value[:max_len]
        return value

    def __init__(
        self,
        skills_dir: str | Path | None = None,
        packs_dir: str | Path | None = None,
        registry_url: str = REGISTRY_URL,
    ) -> None:
        self.skills_dir = Path(skills_dir or HOME_SKILLS_DIR)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        self.packs_dir = Path(packs_dir or HOME_PACKS_DIR)
        self.packs_dir.mkdir(parents=True, exist_ok=True)
        self.registry_url = registry_url
        self._registry_cache: list[dict] | None = None
        # P1 修复：保护 _registry_cache 并发访问
        self._registry_lock = threading.Lock()

    # ── install ────────────────────────────────────────────────────────────

    def install(self, target: str, force: bool = False) -> InstallResult:
        """安装技能（统一入口）。

        支持格式：
            openpackage://<name>  — opkg-style 从 registry 安装
            /path/to/dir         — 本地目录安装
            ./skill.zip          — 本地 zip 安装
            <name>               — 从 registry 安装（纯名字）

        Args:
            target: 安装目标。
            force: 强制覆盖已安装。

        Returns:
            InstallResult
        """
        # 1) opkg-style
        if target.startswith(OPKG_PREFIX):
            name = target[len(OPKG_PREFIX) :]
            try:
                self._validate_name(name)
            except InvalidSkillNameError as e:
                return InstallResult(success=False, name=name, message=f"非法技能名: {e}")
            return self._install_from_registry(name, force)

        # 2) 本地路径
        path = Path(target)
        if path.exists():
            if path.is_dir():
                return self._install_local_dir(path, force)
            if path.suffix.lower() == ".zip":
                return self._install_local_zip(path, force)
            return InstallResult(
                success=False, name=target, message=f"不支持的文件类型: {path.suffix}"
            )

        # 3) 纯名字 → registry
        try:
            self._validate_name(target)
        except InvalidSkillNameError as e:
            return InstallResult(success=False, name=target, message=f"非法技能名: {e}")
        return self._install_from_registry(target, force)

    # ── uninstall ──────────────────────────────────────────────────────────

    def uninstall(self, name: str) -> InstallResult:
        """卸载已安装技能。"""
        target = self.skills_dir / name
        if not target.exists():
            return InstallResult(success=False, name=name, message=f"技能 '{name}' 未安装")

        try:
            shutil.rmtree(target)
        except Exception as e:
            return InstallResult(success=False, name=name, message=f"卸载失败: {e}")

        return InstallResult(
            success=True, name=name, source="uninstall", message=f"✓ 已卸载 '{name}'"
        )

    # ── update ─────────────────────────────────────────────────────────────

    def update(self, name: str | None = None) -> list[InstallResult]:
        """更新技能。

        Args:
            name: 指定技能名；None 表示更新全部。

        Returns:
            InstallResult 列表。
        """
        if name:
            return [self._update_one(name)]
        results = []
        for d in sorted(self.skills_dir.iterdir()):
            if d.is_dir():
                results.append(self._update_one(d.name))
        return results

    # ── info ───────────────────────────────────────────────────────────────

    def info(self, name: str) -> SkillInfo | None:
        """查看已安装技能详情。"""
        target = self.skills_dir / name
        if not target.exists():
            return None
        meta_file = target / "plugin.json"
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                return SkillInfo(
                    name=meta.get("name", name),
                    version=meta.get("version", "0.0.0"),
                    category=meta.get("category", "general"),
                    description=meta.get("description", ""),
                    source=meta.get("source", "unknown"),
                    path=str(target),
                    installed_at=meta.get("installed_at", ""),
                )
            except Exception as _exc:
                pass
        return SkillInfo(name=name, path=str(target))

    # ── search ─────────────────────────────────────────────────────────────

    def search(self, query: str, local_only: bool = False) -> list[dict]:
        """搜索技能。

        Args:
            query: 搜索关键词。
            local_only: 仅搜索本地已安装。

        Returns:
            匹配的技能字典列表。
        """
        results: list[dict] = []

        # 本地已安装
        for d in sorted(self.skills_dir.iterdir()):
            if not d.is_dir():
                continue
            meta_file = d / "plugin.json"
            if meta_file.exists():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    n = meta.get("name", d.name)
                    desc = meta.get("description", "")
                    if query.lower() in n.lower() or query.lower() in desc.lower():
                        meta["_source"] = "installed"
                        results.append(meta)
                except Exception as _exc:
                    pass

        if local_only:
            return results

        # 远程 registry
        registry = self._fetch_registry()
        for s in registry:
            if not isinstance(s, dict):
                continue
            n = s.get("name", "")
            desc = s.get("description", "")
            if query.lower() in n.lower() or query.lower() in desc.lower():
                s_copy = dict(s)
                s_copy["_source"] = "registry"
                # 去重：如果本地已有同名，跳过
                if not any(r.get("name") == n and r.get("_source") == "installed" for r in results):
                    results.append(s_copy)

        return results

    # ── list ───────────────────────────────────────────────────────────────

    def list_installed(self, category: str | None = None) -> list[SkillInfo]:
        """列出所有已安装技能。"""
        installed: list[SkillInfo] = []
        for d in sorted(self.skills_dir.iterdir()):
            if not d.is_dir():
                continue
            info = self.info(d.name)
            if info is None:
                continue
            if category and info.category != category:
                continue
            installed.append(info)
        return installed

    # ── pack ───────────────────────────────────────────────────────────────

    def install_pack(self, pack_name: str, force: bool = False) -> InstallResult:
        """安装技能包（一次安装多个关联技能）。

        技能包定义查找顺序：
            1. ~/.gleanchwah/packs/<pack_name>.json
            2. community/packs/<pack_name>.json（项目内）

        Args:
            pack_name: 技能包名。
            force: 强制覆盖。

        Returns:
            InstallResult
        """
        pack_file = self.packs_dir / f"{pack_name}.json"
        if not pack_file.exists():
            pack_file = PROJECT_PACKS_DIR / f"{pack_name}.json"
        if not pack_file.exists():
            return InstallResult(
                success=False, name=pack_name, message=f"技能包 '{pack_name}' 未找到"
            )

        try:
            pack = json.loads(pack_file.read_text(encoding="utf-8"))
        except Exception as e:
            return InstallResult(success=False, name=pack_name, message=f"技能包解析失败: {e}")

        skills = pack.get("skills", [])
        if not skills:
            return InstallResult(success=False, name=pack_name, message="技能包中无技能定义")

        results = []
        warnings = []
        for skill_name in skills:
            r = self.install(skill_name, force=force)
            results.append(r)
            if not r.success:
                warnings.append(f"{skill_name}: {r.message}")

        success_count = sum(1 for r in results if r.success)
        return InstallResult(
            success=success_count > 0,
            name=pack_name,
            version=pack.get("version", "0.0.0"),
            source="pack",
            message=f"技能包 '{pack_name}': {success_count}/{len(skills)} 技能安装成功",
            skills=[r.name for r in results if r.success],
            warnings=warnings,
        )

    def list_packs(self) -> list[dict]:
        """列出可用技能包。"""
        packs = []
        seen = set()
        for d in [self.packs_dir, PROJECT_PACKS_DIR]:
            if not d.exists():
                continue
            for f in sorted(d.glob("*.json")):
                if f.name in seen:
                    continue
                seen.add(f.name)
                try:
                    pack = json.loads(f.read_text(encoding="utf-8"))
                    pack["_file"] = str(f)
                    packs.append(pack)
                except Exception as _exc:
                    pass
        return packs

    # ── init ───────────────────────────────────────────────────────────────

    def init_skeleton(
        self,
        name: str,
        category: str = "general",
        author: str = "unknown",
        description: str = "",
        target_dir: str | Path | None = None,
    ) -> InstallResult:
        """生成技能骨架目录。"""
        # P0 安全：先校验 name，阻止注入
        try:
            safe_name = self._validate_name(name)
        except InvalidSkillNameError as e:
            return InstallResult(success=False, name=name, message=f"非法技能名: {e}")

        target = Path(target_dir or Path.cwd()) / safe_name
        if target.exists():
            return InstallResult(success=False, name=safe_name, message=f"目录已存在: {target}")

        target.mkdir(parents=True)
        self._write_skill_py(target, safe_name, category, author, description)
        self._write_skill_md(target, safe_name, category, author, description)
        self._write_plugin_json(target, safe_name, category, author, description)
        self._write_test_file(target, safe_name)

        return InstallResult(
            success=True,
            name=safe_name,
            source="init",
            path=str(target),
            message=f"✓ 已创建技能骨架: {safe_name}/",
        )

    # ── 内部方法 ──────────────────────────────────────────────────────────

    def _install_from_registry(self, name: str, force: bool) -> InstallResult:
        """从远程 registry 安装。"""
        target = self.skills_dir / name
        if target.exists() and not force:
            return InstallResult(
                success=False,
                name=name,
                message=f"已安装，用 --force 覆盖或 `gleanchwah skill update {name}`",
            )

        registry = self._fetch_registry()
        match = None
        for s in registry:
            if isinstance(s, dict) and s.get("name") == name:
                match = s
                break

        if not match:
            return InstallResult(success=False, name=name, message=f"registry 中未找到 '{name}'")

        download_url = match.get("download_url") or match.get("source_url", "")
        if not download_url:
            return InstallResult(success=False, name=name, message="无 download_url / source_url")

        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)

        try:
            urllib.request.urlretrieve(download_url, str(target / "skill.py"))
        except Exception as e:
            shutil.rmtree(target, ignore_errors=True)
            return InstallResult(success=False, name=name, message=f"下载失败: {e}")

        meta = {
            "name": match.get("name", name),
            "version": match.get("version", "0.1.0"),
            "category": match.get("category", "general"),
            "description": match.get("description", ""),
            "entry_point": match.get("entry_point", "skill.execute"),
            "source": "registry",
            "source_url": download_url,
            "installed_at": str(Path.cwd()),
        }
        (target / "plugin.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        return InstallResult(
            success=True,
            name=name,
            version=meta["version"],
            source="registry",
            path=str(target),
            message=f"✓ 从 registry 安装 '{name}' v{meta['version']}",
        )

    def _install_local_dir(self, path: Path, force: bool) -> InstallResult:
        """从本地目录安装（复用 SkillPackImporter）。"""
        from gleanchwah.skills.importer import SkillPackImporter

        name = path.name
        target = self.skills_dir / name
        if target.exists() and not force:
            return InstallResult(success=False, name=name, message="已安装，用 --force 覆盖")

        importer = SkillPackImporter()
        report = importer.import_pack(path)

        if report.blocked:
            return InstallResult(
                success=False,
                name=name,
                source="local-dir",
                message="; ".join(report.notes),
                warnings=[f"{f.severity}: {f.pattern} @ {f.location}" for f in report.findings],
            )

        # 复制到 skills_dir
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(path, target)

        skill_names = [s.name for s in report.skills]
        return InstallResult(
            success=True,
            name=name,
            source="local-dir",
            path=str(target),
            message=f"✓ 从本地目录安装 '{name}'",
            skills=skill_names,
            warnings=[f"{f.severity}: {f.pattern}" for f in report.findings],
        )

    def _install_local_zip(self, path: Path, force: bool) -> InstallResult:
        """从本地 zip 安装。"""
        from gleanchwah.skills.importer import SkillPackImporter

        name = path.stem
        target = self.skills_dir / name
        if target.exists() and not force:
            return InstallResult(success=False, name=name, message="已安装，用 --force 覆盖")

        importer = SkillPackImporter()
        report = importer.import_pack(path)

        if report.blocked:
            return InstallResult(
                success=False,
                name=name,
                source="local-zip",
                message="; ".join(report.notes),
                warnings=[f"{f.severity}: {f.pattern} @ {f.location}" for f in report.findings],
            )

        # 从结晶目录复制到 skills_dir
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)

        for skill in report.skills:
            if skill.file_path:
                src = Path(skill.file_path)
                if src.exists():
                    shutil.copy2(src, target / src.name)

        skill_names = [s.name for s in report.skills]
        return InstallResult(
            success=True,
            name=name,
            source="local-zip",
            path=str(target),
            message=f"✓ 从 zip 安装 '{name}'",
            skills=skill_names,
            warnings=[f"{f.severity}: {f.pattern}" for f in report.findings],
        )

    def _update_one(self, name: str) -> InstallResult:
        """更新单个技能。"""
        target = self.skills_dir / name
        meta_file = target / "plugin.json"
        if not meta_file.exists():
            return InstallResult(success=False, name=name, message="无 plugin.json，跳过")

        try:
            local = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception as _exc:
            return InstallResult(success=False, name=name, message="plugin.json 解析失败")

        local_ver = local.get("version", "0.0.0")
        local_source = local.get("source", "unknown")

        # 仅 registry 来源可自动更新
        if local_source != "registry":
            return InstallResult(
                success=False,
                name=name,
                message=f"v{local_ver} (来源 {local_source}，非 registry，跳过自动更新)",
            )

        # 检查 registry 版本
        registry = self._fetch_registry()
        for s in registry:
            if isinstance(s, dict) and s.get("name") == name:
                remote_ver = s.get("version", "0.0.0")
                if remote_ver == local_ver:
                    return InstallResult(
                        success=True,
                        name=name,
                        version=local_ver,
                        message=f"v{local_ver} (已最新)",
                    )
                # 重新安装
                result = self._install_from_registry(name, force=True)
                if result.success:
                    result.message = f"v{local_ver} → v{remote_ver} ✓"
                return result

        return InstallResult(success=False, name=name, message="registry 中未找到")

    def _fetch_registry(self) -> list[dict]:
        """获取 registry（带本地缓存）。

        P1 修复：
        - 顶层 import time（替换 __import__ 反模式）
        - 缓存字段加锁保护并发
        """
        with self._registry_lock:
            if self._registry_cache is not None:
                return self._registry_cache

        # 尝试磁盘缓存
        if REGISTRY_CACHE.exists():
            try:
                age = time.time() - REGISTRY_CACHE.stat().st_mtime
                if age < REGISTRY_CACHE_TTL:
                    data = json.loads(REGISTRY_CACHE.read_text(encoding="utf-8"))
                    skills = data.get("skills", data) if isinstance(data, dict) else data
                    if isinstance(skills, dict):
                        skills = list(skills.values())
                    with self._registry_lock:
                        self._registry_cache = skills
                    return skills
            except Exception as _exc:
                pass

        # 在线获取
        try:
            resp = urllib.request.urlopen(self.registry_url, timeout=10)
            raw = resp.read()
            data = json.loads(raw)
            skills = data.get("skills", data) if isinstance(data, dict) else data
            if isinstance(skills, dict):
                skills = list(skills.values())

            # 写磁盘缓存（原子）
            REGISTRY_CACHE.parent.mkdir(parents=True, exist_ok=True)
            tmp = REGISTRY_CACHE.with_suffix(REGISTRY_CACHE.suffix + ".tmp")
            try:
                tmp.write_text(raw, encoding="utf-8")
                os.replace(tmp, REGISTRY_CACHE)
            except Exception as _exc:
                if tmp.exists():
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
                raise

            with self._registry_lock:
                self._registry_cache = skills
            return skills
        except Exception as e:
            logger.warning("registry 获取失败: %s", e)
            with self._registry_lock:
                self._registry_cache = []
            return []

    # ── 骨架生成辅助 ──────────────────────────────────────────────────────

    def _write_skill_py(
        self, target: Path, name: str, category: str, author: str, description: str
    ) -> None:
        # P0 安全：校验 name 并清洗所有自由文本字段
        safe_name = self._validate_name(name)
        safe_category = self._sanitize_field(category, "category", _MAX_CATEGORY_LEN)
        safe_author = self._sanitize_field(author, "author", _MAX_AUTHOR_LEN)
        safe_desc = self._sanitize_field(
            description or "TODO: describe this skill", "description", _MAX_DESC_LEN
        )
        (target / "skill.py").write_text(
            f'''skill_meta = {{
    "name": "{safe_name}",
    "description": "{safe_desc}",
    "category": "{safe_category}",
    "version": "0.1.0",
    "author": "{safe_author}",
}}


async def execute(args: dict, context: dict) -> str:
    """Skill entry point."""
    return "Hello from {safe_name}!"
''',
            encoding="utf-8",
        )

    def _write_skill_md(
        self, target: Path, name: str, category: str, author: str, description: str
    ) -> None:
        # P0 安全：清洗所有字段防 YAML frontmatter 注入
        safe_name = self._validate_name(name)
        safe_category = self._sanitize_field(category, "category", _MAX_CATEGORY_LEN)
        safe_author = self._sanitize_field(author, "author", _MAX_AUTHOR_LEN)
        safe_desc = self._sanitize_field(description or "TODO", "description", _MAX_DESC_LEN)
        (target / "SKILL.md").write_text(
            f"""---
name: {safe_name}
version: 0.1.0
description: {safe_desc}
category: {safe_category}
author: {safe_author}
---

# {safe_name}

## Usage

Describe how to use this skill.
""",
            encoding="utf-8",
        )

    def _write_plugin_json(
        self, target: Path, name: str, category: str, author: str, description: str
    ) -> None:
        # 校验：json.dumps 防 JSON 注入但仍需长度限制防 DoS
        safe_name = self._validate_name(name)
        safe_category = self._sanitize_field(category, "category", _MAX_CATEGORY_LEN)
        safe_author = self._sanitize_field(author, "author", _MAX_AUTHOR_LEN)
        safe_desc = self._sanitize_field(description, "description", _MAX_DESC_LEN)
        (target / "plugin.json").write_text(
            json.dumps(
                {
                    "name": safe_name,
                    "version": "0.1.0",
                    "category": safe_category,
                    "description": safe_desc,
                    "author": safe_author,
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

    def _write_test_file(self, target: Path, name: str) -> None:
        """生成 tests/ 目录与 test_skill.py。

        P1 修复：
        - 使用 sys.path 注入而非硬编码 `from skill import execute`
        - 这样测试可以从任意 cwd 运行（不再依赖目录结构）
        - 添加 conftest.py 让 pytest 自动注入 sys.path
        """
        safe_name = self._validate_name(name)
        tests_dir = target / "tests"
        tests_dir.mkdir(exist_ok=True)
        # 添加 __init__.py 让 tests 成为包（pytest 友好）
        (tests_dir / "__init__.py").write_text("", encoding="utf-8")
        # conftest.py 自动把 skill 目录加入 sys.path
        (tests_dir / "conftest.py").write_text(
            '''"""Pytest 配置：自动将 skill 目录加入 sys.path。"""
import sys
from pathlib import Path

_SKILL_DIR = Path(__file__).resolve().parent.parent
if str(_SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(_SKILL_DIR))
''',
            encoding="utf-8",
        )
        (tests_dir / "test_skill.py").write_text(
            f'''"""Tests for skill: {safe_name}"""
import pytest

from skill import execute


@pytest.mark.asyncio
async def test_execute():
    result = await execute({{}}, {{}})
    assert "Hello" in result
''',
            encoding="utf-8",
        )
