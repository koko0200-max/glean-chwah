"""SkillRegistry — Skill / Expert 双层技能治理体系。

为什么需要它
------------
GleanChwah 目前只有一个 ``community/skills/ppt-master/`` 技能包，且只有「文档层」。
文章 7/12/14/15 一致指出：当技能数超过个位数，没有注册表会失控。本模块把
claude-skills 的「三层规范」与 WorkBuddy 的「Skill/Expert 双层」合并落地：

* **两层（Layer）**
    - ``SKILL``   = 可执行能力（带 scripts/ 能直接干活）
    - ``EXPERT``  = 领域知识包（行业口径、指标定义、方言规则，由 context_layer 按领域装载）
* **三层（三层规范，每个技能包内）**
    - ``SKILL.md``      知识灌顶（必含）
    - ``references/``   参考文档（可选但推荐）
    - ``scripts/``     可执行脚本（SKILL 层必备，EXPERT 层可无）
    - ``PERSONA.md``   行为人设（可选，用于多人设交叉复审）

目录约定（见 ``community/skills/SKILL_SPEC.md``）：::

    community/skills/
        skills/          # SKILL 层
            ppt-master/SKILL.md + references/ + scripts/ + PERSONA.md
            sql-architect/...
        experts/         # EXPERT 层
            finance/SKILL.md + references/
            ecommerce/...

每个 ``SKILL.md`` 头部 frontmatter 可声明 ``layer: skill|expert`` 与 ``capabilities: [...]``；
未声明时按所在目录（skills/ 或 experts/）推断。

用法::

    reg = SkillRegistry.scan([Path("community/skills")])
    reg.deduplicate()
    hits = reg.recommend("生成一份销售看板")
    for s in hits:
        print(s.name, s.layer, s.capabilities)
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class SkillLayer(StrEnum):
    """技能双层。"""

    SKILL = "skill"  # 可执行能力
    EXPERT = "expert"  # 领域知识

    @property
    def label(self) -> str:
        return self.name


@dataclass
class SkillEntry:
    """一个技能包（SKILL 或 EXPERT）的注册表记录。"""

    name: str
    layer: SkillLayer
    path: Path
    description: str = ""
    capabilities: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    scripts: list[str] = field(default_factory=list)
    persona: str = ""
    content_hash: str = ""
    source_root: str = ""
    version: str = ""  # 语义版本，如 "1.2.0"；缺省视为 "0"
    roles: list[str] = field(default_factory=list)  # RBAC 白名单；空=公开（任何角色可用）

    @property
    def qualified_name(self) -> str:
        return f"{self.layer.value}:{self.name}"

    @property
    def version_tuple(self) -> tuple[int, ...]:
        """把 version 解析为可比较的数值元组（供版本管理挑最新）。"""
        return _parse_version(self.version)

    def allows(self, role: str | None) -> bool:
        """RBAC 判定：``roles`` 为空=公开；非空=白名单，仅列出的角色可用。

        ``role=None`` 表示「未指定调用者」——仅公开技能对其可见（保守：默认最小可见）。
        """
        if not self.roles:
            return True
        if role is None:
            return False
        return role in self.roles

    def to_capability(self) -> dict[str, Any]:
        """导出为能力描述，供 capability_registry / orchestration 检索。"""
        return {
            "name": self.qualified_name,
            "layer": self.layer.value,
            "description": self.description,
            "capabilities": self.capabilities,
            "path": str(self.path),
            "version": self.version or "0",
            "roles": self.roles,
        }


# ── 极简 frontmatter 解析（不依赖 pyyaml） ──────────────────────────────────

_FRONT_RE = re.compile(r"^---\s*$(.*?)^---\s*$", re.DOTALL | re.MULTILINE)

# ── 文本分词（CJK 按字切分） ──────────────────────────────────────────────────

_CJK_RE = re.compile(r"[一-龥]")


def _tokenize(text: str) -> set[str]:
    """统一分词：ASCII/数字/下划线按词、CJK 按单字。

    CJK 无词边界，若整段作为一个 token 会使查询与描述永不相交，故 CJK 拆到字级。
    """
    text = (text or "").lower()
    out: set[str] = set(re.findall(r"[a-z0-9_]+", text))
    out.update(_CJK_RE.findall(text))
    return out


def _parse_block_scalar(lines: list[str], i: int, n: int, folded: bool) -> tuple[str, int]:
    """解析块标量（``>`` 折叠 / ``|`` 字面），返回 (值, 新行索引)。"""
    body: list[str] = []
    i += 1
    while i < n:
        nxt = lines[i]
        if not nxt.strip():
            if not folded:
                body.append("")
            i += 1
            continue
        if nxt[0] in " \t":
            body.append(nxt.strip())
            i += 1
        else:
            break
    val = (" ".join(b for b in body if b) if folded else "\n".join(body)).strip()
    return val, i


def _parse_block_sequence(lines: list[str], i: int, n: int) -> tuple[list[str], int]:
    """解析块序列（``- x`` 形式），返回 (列表, 新行索引)。"""
    items: list[str] = []
    i += 1
    while i < n:
        nxt = lines[i]
        if not nxt.strip():
            i += 1
            continue
        if nxt[0] in " \t" and nxt.strip().startswith("-"):
            items.append(nxt.strip()[1:].strip().strip('"').strip("'"))
            i += 1
        else:
            break
    return items, i


def _skip_nested_mapping(lines: list[str], i: int, n: int) -> int:
    """跳过嵌套映射的缩进行，返回新行索引。"""
    i += 1
    while i < n and lines[i] and (lines[i][0] in " \t"):
        i += 1
    return i


def _parse_frontmatter(text: str) -> dict[str, Any]:
    """解析 SKILL.md 头部的 YAML frontmatter。

    支持：顶层 ``key: value``、行内列表（``[a, b]``）、块序列（``- x``）、块标量
    （``key: >`` / ``key: |`` 及变体，折叠/字面多行）、嵌套映射（整段跳过）。
    不依赖 pyyaml，覆盖 GleanChwah 技能包实际使用的子集。每个分支自管 ``i`` 推进，
    以避免块标量/块序列 break 在边界行时被外层 ``i += 1`` 越界跳过。
    """
    m = _FRONT_RE.search(text)
    if not m:
        return {}
    block = m.group(1)
    out: dict[str, Any] = {}
    lines = block.splitlines()
    n = len(lines)
    i = 0
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if ":" not in stripped:
            i += 1
            continue
        key, _, val = stripped.partition(":")
        key, val = key.strip(), val.strip()
        if val[:1] in (">", "|"):
            out[key], i = _parse_block_scalar(lines, i, n, val[:1] == ">")
            continue
        if val == "":
            if (
                i + 1 < n
                and lines[i + 1]
                and lines[i + 1][0] in " \t"
                and lines[i + 1].strip().startswith("-")
            ):
                out[key], i = _parse_block_sequence(lines, i, n)
            else:
                i = _skip_nested_mapping(lines, i, n)
            continue
        if val.startswith("[") and val.endswith("]"):
            out[key] = [x.strip().strip('"').strip("'") for x in val[1:-1].split(",") if x.strip()]
            i += 1
            continue
        out[key] = val.strip('"').strip("'")
        i += 1
    return out


def _hash_text(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "ignore"), usedforsecurity=False).hexdigest()[:12]


def _parse_version(v: str) -> tuple[int, ...]:
    """把版本串解析为可比较的整数元组。

    ``"1.2.3" -> (1,2,3)``；``"v2.0" -> (2,0)``；非数字段按 0 计；空串 -> ``(0,)``。
    只需「可比较、大者为新」，不追求完整 semver（预发布标签等按 0 降级处理即可）。
    """
    parts = re.split(r"[.\-+_]", str(v or "").strip().lstrip("vV"))
    out: list[int] = []
    for p in parts:
        m = re.match(r"\d+", p)
        out.append(int(m.group()) if m else 0)
    return tuple(out) if out else (0,)


def _roles_from_fm(fm: dict[str, Any]) -> list[str]:
    """从 frontmatter 解析 RBAC 角色白名单：兼容 ``roles`` / ``allow_roles`` / ``visibility``。"""
    raw = fm.get("roles")
    if raw is None:
        raw = fm.get("allow_roles")
    if raw is None:
        vis = fm.get("visibility")
        # visibility: public -> 空(公开)；其余当作单一角色白名单
        if isinstance(vis, str) and vis.strip() and vis.strip().lower() != "public":
            return [vis.strip()]
        return []
    if isinstance(raw, str):
        return [x.strip() for x in re.split(r"[,\s]+", raw) if x.strip()]
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    return []


class SkillRegistry:
    """技能注册表：扫描 → 索引 → 去重 → 推荐 → 校验。"""

    def __init__(self) -> None:
        self.entries: list[SkillEntry] = []
        self._by_id: dict[str, SkillEntry] = {}

    # -- 工厂 ---------------------------------------------------------------

    @classmethod
    def scan(cls, roots: list[Path | str]) -> SkillRegistry:
        reg = cls()
        for root in roots:
            root = Path(root)
            if not root.exists():
                continue
            for skill_md in root.rglob("SKILL.md"):
                entry = cls._load_entry(skill_md, root)
                if entry is not None:
                    reg.entries.append(entry)
        reg._reindex()
        return reg

    @staticmethod
    def _infer_layer(md_path: Path, root: Path) -> SkillLayer:
        """按目录约定推断层：skills/ 下为 SKILL，experts/ 下为 EXPERT。"""
        try:
            rel = md_path.parent.relative_to(root)
            parts = rel.parts
            if "experts" in parts:
                return SkillLayer.EXPERT
        except ValueError:
            pass
        return SkillLayer.SKILL

    @classmethod
    def _load_entry(cls, md_path: Path, root: Path) -> SkillEntry | None:
        try:
            text = md_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return None
        fm = _parse_frontmatter(text)
        layer_raw = (fm.get("layer") or "").lower()
        layer = SkillLayer.EXPERT if layer_raw == "expert" else cls._infer_layer(md_path, root)
        name = fm.get("name") or md_path.parent.name
        refs_dir = md_path.parent / "references"
        scripts_dir = md_path.parent / "scripts"
        persona_md = md_path.parent / "PERSONA.md"
        return SkillEntry(
            name=str(name),
            layer=layer,
            path=md_path.parent,
            description=str(fm.get("description", "")),
            capabilities=list(fm.get("capabilities", []) or []),
            references=[p.name for p in refs_dir.iterdir()] if refs_dir.is_dir() else [],
            scripts=[p.name for p in scripts_dir.iterdir()] if scripts_dir.is_dir() else [],
            persona=persona_md.read_text(encoding="utf-8", errors="ignore")
            if persona_md.exists()
            else "",
            content_hash=_hash_text(text),
            source_root=str(root),
            version=str(fm.get("version", "") or ""),
            roles=_roles_from_fm(fm),
        )

    def _reindex(self) -> None:
        self._by_id = {e.qualified_name: e for e in self.entries}

    # -- 去重 ---------------------------------------------------------------

    def deduplicate(self, prefer_version: bool = True) -> list[str]:
        """去除同名同层重复与内容完全一致的副本。

        版本管理：同一 ``qualified_name`` 出现多次时，``prefer_version=True`` 保留**最高版本**
        （而非先扫描到的）——这样把新版技能包扫进来即自动顶替旧版，无需手工清理旧目录。
        ``prefer_version=False`` 退回「保留先扫描到的」旧行为。

        Returns:
            被移除的 ``qualified_name@version`` 列表（用于审计日志）。
        """
        kept_by_id: dict[str, SkillEntry] = {}
        order: list[str] = []  # 保持首次出现顺序，版本顶替不改变排序位置
        seen_hash: dict[str, str] = {}
        removed: list[str] = []

        def _tag(e: SkillEntry) -> str:
            return f"{e.qualified_name}@{e.version or '0'}"

        for e in self.entries:
            qn = e.qualified_name
            if qn in kept_by_id:
                cur = kept_by_id[qn]
                if prefer_version and e.version_tuple > cur.version_tuple:
                    # 新版本胜出：淘汰旧的、换上新的（保留其在 order 中的位置）
                    removed.append(_tag(cur))
                    if seen_hash.get(cur.content_hash) == qn:
                        del seen_hash[cur.content_hash]
                    kept_by_id[qn] = e
                    seen_hash[e.content_hash] = qn
                else:
                    removed.append(_tag(e))
                continue
            # 跨 id 的内容完全一致副本（空哈希不参与去重，避免未计算哈希的条目误判重复）
            if e.content_hash and e.content_hash in seen_hash and seen_hash[e.content_hash] != qn:
                removed.append(_tag(e))
                continue
            kept_by_id[qn] = e
            if e.content_hash:
                seen_hash[e.content_hash] = qn
            order.append(qn)

        self.entries = [kept_by_id[qn] for qn in order]
        self._reindex()
        return removed

    def latest_version(self, name: str, layer: SkillLayer | None = None) -> SkillEntry | None:
        """返回某技能名当前注册表中的最高版本条目（版本管理查询入口）。"""
        cands = [e for e in self.entries if e.name == name and (layer is None or e.layer == layer)]
        if not cands:
            return None
        return max(cands, key=lambda e: e.version_tuple)

    # -- 推荐 ---------------------------------------------------------------

    def recommend(self, query: str, top_k: int = 5, role: str | None = None) -> list[SkillEntry]:
        """基于关键词重叠的简单推荐（可后续替换为向量检索）。

        评分 = 命中 capabilities 词数 *2 + 命中 description 词数 + 命中 name 词数。
        ``role`` 非空时先做 RBAC 过滤——无权访问的技能根本不进入候选（而非打分后再滤，
        避免把「存在但你不可用」的技能名泄露给调用者）。
        """
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        pool = self.accessible(role) if role is not None else self.entries
        scored: list[tuple[int, SkillEntry]] = []
        for e in pool:
            score = 0
            for cap in e.capabilities:
                score += 2 * len(q_tokens & _tokenize(cap))
            score += len(q_tokens & _tokenize(e.description))
            score += len(q_tokens & _tokenize(e.name))
            if score > 0:
                scored.append((score, e))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [e for _, e in scored[:top_k]]

    def accessible(self, role: str | None) -> list[SkillEntry]:
        """按角色过滤：返回该角色有权使用的技能（RBAC）。"""
        return [e for e in self.entries if e.allows(role)]

    # -- 校验 ---------------------------------------------------------------

    def validate(self, entry: SkillEntry) -> list[str]:
        """校验一个技能包是否符合三层规范。返回问题列表（空=通过）。"""
        problems: list[str] = []
        if not entry.description:
            problems.append(f"{entry.qualified_name}: SKILL.md 缺 description")
        if not entry.capabilities:
            problems.append(f"{entry.qualified_name}: 未声明 capabilities")
        if entry.layer == SkillLayer.SKILL and not entry.scripts:
            problems.append(f"{entry.qualified_name}: SKILL 层应含 scripts/ 可执行脚本")
        return problems

    def validate_all(self) -> dict[str, list[str]]:
        return {e.qualified_name: self.validate(e) for e in self.entries}

    # -- 导出 ---------------------------------------------------------------

    def capabilities(self) -> list[dict[str, Any]]:
        return [e.to_capability() for e in self.entries]

    def by_layer(self, layer: SkillLayer) -> list[SkillEntry]:
        return [e for e in self.entries if e.layer == layer]


# ── RBAC：技能访问控制 ────────────────────────────────────────────────────────


@dataclass
class AccessDecision:
    """一次 RBAC 判定结果（allowed + 可读原因，便于审计）。"""

    allowed: bool
    reason: str = ""


class SkillAccessControl:
    """基于角色的技能访问控制（RBAC）——「雇佣 AI」命题的权限侧落地。

    规则（与 ``SkillEntry.allows`` 一致，外加 admin 直通）：
        * ``entry.roles`` 为空          -> 公开，任何角色（含 None）可用；
        * ``entry.roles`` 非空          -> 白名单，仅列出的角色可用；
        * ``role in admin_roles``       -> 直通放行（``admin_bypass=True`` 时）。

    这样既支持「大多数技能公开、少数敏感技能限角色」的常见形态，也给运维/管理员留了后门。
    与 ``risk_policy`` 正交：risk 管「这个动作危不危险」，RBAC 管「这个角色能不能碰这个技能」。
    """

    def __init__(
        self, admin_roles: tuple[str, ...] = ("admin",), admin_bypass: bool = True
    ) -> None:
        self.admin_roles = set(admin_roles)
        self.admin_bypass = admin_bypass

    def can_access(self, entry: SkillEntry, role: str | None) -> AccessDecision:
        if self.admin_bypass and role is not None and role in self.admin_roles:
            return AccessDecision(True, f"admin 角色 {role} 直通")
        if not entry.roles:
            return AccessDecision(True, "公开技能")
        if role is None:
            return AccessDecision(False, "未指定角色，无法访问受限技能")
        if role in entry.roles:
            return AccessDecision(True, f"角色 {role} 在白名单内")
        return AccessDecision(False, f"角色 {role} 不在白名单 {entry.roles}")

    def filter(self, entries: list[SkillEntry], role: str | None) -> list[SkillEntry]:
        """过滤出该角色可访问的技能列表。"""
        return [e for e in entries if self.can_access(e, role).allowed]


__all__ = [
    "SkillLayer",
    "SkillEntry",
    "SkillRegistry",
    "AccessDecision",
    "SkillAccessControl",
]
