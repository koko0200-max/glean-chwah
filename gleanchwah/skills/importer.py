"""外部技能包导入器（External Skill Pack Importer）。

参考 ECC / WorkBuddy ``SKILL.md`` 规范，将外部技能包导入为拾遗可登记技能：

1. ``SkillPackImporter.import_pack`` 支持 **目录** 或 **zip** 两种形态，
   解析顶层 ``SKILL.md``（YAML frontmatter：``name`` / ``description``
   + Markdown 正文），校验必填字段；
2. 转换为拾遗 ``Skill`` 登记结构（对接 ``skills/protocols.SkillModule``
   的 ``skill_meta`` 语义），落盘到 ``skills/crystallized/`` 并注册到
   ``SimpleSkillRegistry``；
3. 安全检查：扫描 ``SKILL.md`` 正文与 ``scripts/`` 中的危险可执行模式
   （``rm -rf``、``eval(``、``exec(``、``subprocess(... shell=True`` 等），
   **返回风险报告而非静默拒绝**。

frontmatter 解析为纯标准库实现（手写 ``key: value`` 解析），
并可选 ``import yaml``（若环境中可用）做更丰富的解析；不引入硬依赖。
"""

from __future__ import annotations

import logging
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from gleanchwah.learning.crystallizer import CRYSTAL_SKILLS_DIR, Crystallizer, SimpleSkillRegistry
from gleanchwah.types import Skill, SkillSource, SkillState

logger = logging.getLogger(__name__)

# 触发阻断的危险模式：(正则, 严重度, 说明)
# 阻断判定：出现 high / medium 级命中即阻断导入；low 级仅报告不阻断，
# 以降低对正常技能包（如描述里提到设备路径）的误伤。
DANGEROUS_PATTERNS: list[tuple[str, str, str]] = [
    (r"\brm\s+-rf\b", "high", "危险递归删除命令 rm -rf"),
    (r"\bshutil\.rmtree\b", "high", "递归删除调用 shutil.rmtree"),
    (r"\beval\s*\(", "high", "动态执行 eval("),
    (r"\bexec\s*\(", "high", "动态执行 exec("),
    (r"subprocess\.[A-Za-z]+\([^)]*shell\s*=\s*True", "high", "subprocess 启用 shell=True"),
    (r"os\.system\s*\(", "high", "操作系统命令执行 os.system("),
    (r"os\.remove\b|os\.unlink\b", "medium", "文件删除 os.remove/os.unlink"),
    (r"__import__\s*\(", "medium", "动态导入 __import__("),
    (r"\bdd\s+if=", "low", "危险磁盘写入 dd if="),
    (r"/dev/sd[a-z0-9]", "low", "疑似设备路径（如 /dev/sda1）写操作"),
    (r"\bformat\s+[a-zA-Z]:", "low", "疑似格式化磁盘"),
]

# 阻断所接受的最低严重度集合
_BLOCKING_SEVERITIES = {"high", "medium"}

_SCRIPT_SUFFIXES = {".py", ".sh", ".bash", ".bat", ".ps1", ".js"}


@dataclass
class RiskFinding:
    """一条安全检查发现。

    属性：
        severity: 严重度（``high`` / ``medium`` / ``low``）。
        pattern: 命中的危险模式说明。
        location: 位置（``文件:行号`` 或 ``<inline>``）。
        snippet: 命中行片段（截断至 120 字符）。
    """

    severity: str
    pattern: str
    location: str
    snippet: str = ""


@dataclass
class ImportReport:
    """技能包导入结果报告。

    属性：
        pack_name: 导入的包名（目录名或 zip 名）。
        skills: 成功导入并登记的技能列表。
        findings: 安全扫描发现列表。
        blocked: 是否因风险/校验失败而被阻断。
        notes: 过程说明与错误信息。
    """

    pack_name: str
    skills: list[Skill] = field(default_factory=list)
    findings: list[RiskFinding] = field(default_factory=list)
    blocked: bool = False
    notes: list[str] = field(default_factory=list)


def parse_frontmatter(text: str, prefer_yaml: bool = False) -> tuple[dict[str, str], str]:
    """解析带 YAML frontmatter 的 Markdown 文本（纯标准库）。

    约定：文本以 ``---`` 起始，其后若干 ``key: value`` 行为元数据，
    遇到第二个 ``---`` 结束，其余为正文（Markdown）。

    Args:
        text: 含 frontmatter 的原始文本。
        prefer_yaml: 若环境中 ``yaml`` 可用，则优先用其解析元数据
            （失败时回退到简易解析）。

    Returns:
        ``(meta, body)``：元数据字典与正文文本。
    """
    if prefer_yaml:
        yaml_result = _try_yaml_frontmatter(text)
        if yaml_result is not None:
            return yaml_result

    meta: dict[str, str] = {}
    body = text.strip()

    if not text.lstrip().startswith("---"):
        return meta, body

    lines = text.splitlines()
    end = _find_frontmatter_end(lines)
    if end is None:
        return meta, body

    meta_lines = lines[1:end]
    body = "\n".join(lines[end + 1 :]).strip()
    meta = _parse_meta_lines(meta_lines)
    return meta, body


def _try_yaml_frontmatter(text: str) -> tuple[dict[str, str], str] | None:
    try:
        import yaml  # type: ignore

        if text.lstrip().startswith("---"):
            parts = text.split("---", 2)
            if len(parts) >= 3:
                raw_meta = yaml.safe_load(parts[1]) or {}
                if isinstance(raw_meta, dict):
                    meta = {str(k).lower(): str(v) for k, v in raw_meta.items()}
                    body = parts[2].strip()
                    return meta, body
    except Exception as exc:  # pragma: no cover - 环境依赖回退
        logger.debug("yaml 解析失败，回退简易解析：%s", exc)
    return None


def _find_frontmatter_end(lines: list[str]) -> int | None:
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return i
    return None


def _parse_meta_lines(meta_lines: list[str]) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in meta_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in stripped:
            continue
        key, _, val = stripped.partition(":")
        key = key.strip().lower()
        val = val.strip()
        if len(val) >= 2 and val[0] in "\"'" and val[-1] == val[0]:
            val = val[1:-1]
        meta[key] = val
    return meta


class SkillPackImporter:
    """外部技能包导入器。

    Args:
        skills_dir: 结晶技能落盘目录，默认 ``skills/crystallized``。
        fail_on_risk: 命中阻断级风险时是否阻断（默认 True）。
            置 False 可在报告中保留发现但同时仍尝试导入。
    """

    def __init__(
        self,
        skills_dir: str | Path | None = None,
        fail_on_risk: bool = True,
    ) -> None:
        self._skills_dir = Path(skills_dir or CRYSTAL_SKILLS_DIR)
        self._skills_dir.mkdir(parents=True, exist_ok=True)
        self._crystallizer = Crystallizer(skills_dir=self._skills_dir)
        self._registry = SimpleSkillRegistry()
        self.fail_on_risk = fail_on_risk

    # ── 公共 API ───────────────────────────────────────────────────────

    def import_pack(self, path: str | Path) -> ImportReport:
        """导入一个技能包（目录或 zip）。

        Args:
            path: 目录路径或 ``.zip`` 文件路径。

        Returns:
            ``ImportReport``：含导入技能、风险发现与阻断状态。
        """
        path = Path(path)
        report = ImportReport(pack_name=path.name)
        temp_root: Path | None = None

        try:
            if path.is_file() and path.suffix.lower() == ".zip":
                temp_root = self._extract_zip(path, report)
                if temp_root is None:
                    return report
                root = temp_root
            elif path.is_dir():
                root = path
            else:
                report.notes.append(f"路径不存在或格式不支持：{path}")
                report.blocked = True
                return report

            skill_md = root / "SKILL.md"
            if not skill_md.is_file():
                report.notes.append("未找到顶层 SKILL.md")
                report.blocked = True
                return report

            text = skill_md.read_text("utf-8", errors="ignore")

            # 1) 安全检查：SKILL.md 正文 + scripts 目录
            findings = self.scan_location(text, str(skill_md))
            findings.extend(self._scan_scripts(root))
            report.findings = findings

            if findings and self.fail_on_risk:
                blocking = [f for f in findings if f.severity in _BLOCKING_SEVERITIES]
                if blocking:
                    report.blocked = True
                    report.notes.append("检测到危险模式，已阻断导入")
                    return report

            # 2) 解析 frontmatter 并校验必填字段
            meta, body = parse_frontmatter(text)
            missing = [f for f in ("name", "description") if not meta.get(f)]
            if missing:
                report.notes.append(f"缺少必填字段：{', '.join(missing)}")
                report.blocked = True
                return report

            # 3) 转换为 Skill 并落盘 + 注册
            related = meta.get("related_skills") or meta.get("related_tools") or ""
            skill = Skill(
                name=meta["name"],
                description=meta["description"],
                source=SkillSource.manual,
                state=SkillState.active,
                instructions=body,
                category=meta.get("category", "imported"),
                version=meta.get("version", "1.0.0"),
                related_skills=[s.strip() for s in related.split(",") if s.strip()],
            )
            skill.file_path = self._crystallizer.save_skill(skill)
            self._registry.register(skill)
            report.skills.append(skill)
            report.notes.append(f"成功导入技能 '{skill.name}'")
            return report
        finally:
            if temp_root is not None:
                shutil.rmtree(temp_root, ignore_errors=True)

    def scan_text(self, text: str) -> list[RiskFinding]:
        """对一段文本做危险模式扫描（便捷方法）。

        Args:
            text: 待扫描文本。

        Returns:
            ``RiskFinding`` 列表（位置标记为 ``<inline>``）。
        """
        return self.scan_location(text, "<inline>")

    # ── 内部 ───────────────────────────────────────────────────────────

    def scan_location(self, text: str, location: str) -> list[RiskFinding]:
        """按行扫描文本，返回命中危险模式的发现列表。"""
        findings: list[RiskFinding] = []
        for lineno, line in enumerate(text.splitlines(), 1):
            for rx, severity, desc in DANGEROUS_PATTERNS:
                if re.search(rx, line):
                    findings.append(
                        RiskFinding(
                            severity=severity,
                            pattern=desc,
                            location=f"{location}:{lineno}",
                            snippet=line.strip()[:120],
                        )
                    )
        return findings

    def _scan_scripts(self, root: Path) -> list[RiskFinding]:
        """扫描包内脚本文件（``scripts/`` 或根下脚本类文件）。"""
        findings: list[RiskFinding] = []
        scripts_dir = root / "scripts"
        if scripts_dir.is_dir():
            candidates = [p for p in scripts_dir.rglob("*") if p.is_file()]
        else:
            candidates = [
                p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in _SCRIPT_SUFFIXES
            ]
        for p in candidates:
            try:
                content = p.read_text("utf-8", errors="ignore")
            except Exception as _exc:  # pragma: no cover - 不可读文件
                continue
            findings.extend(self.scan_location(content, str(p)))
        return findings

    def _extract_zip(self, zip_path: Path, report: ImportReport) -> Path | None:
        """安全解压 zip（逐条校验，防 zip slip），返回临时根目录或 None。"""
        try:
            tmp = Path(tempfile.mkdtemp(prefix="chwah-pack-"))
            tmp_resolved = tmp.resolve()
            with zipfile.ZipFile(zip_path, "r") as zf:
                for member in zf.namelist():
                    norm = member.replace("\\", "/")
                    if norm.startswith("/") or ".." in norm.split("/"):
                        report.notes.append(f"跳过可疑压缩条目：{member}")
                        continue
                    target = (tmp / norm).resolve()
                    if not str(target).startswith(str(tmp_resolved)):
                        report.notes.append(f"跳过越界压缩条目：{member}")
                        continue
                    if member.endswith("/"):
                        target.mkdir(parents=True, exist_ok=True)
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(member) as src, open(target, "wb") as dst:
                            shutil.copyfileobj(src, dst)
            return tmp
        except zipfile.BadZipFile:
            report.notes.append("不是有效的 zip 文件")
            report.blocked = True
            return None
        except Exception as exc:  # pragma: no cover - 解压异常
            report.notes.append(f"解压失败：{exc}")
            report.blocked = True
            return None
