"""外部技能包导入器测试。

用 ``tmp_path`` 构造假技能包（目录 / zip），验证 frontmatter 解析、
落盘登记，以及危险模式（rm -rf / eval( / subprocess shell=True 等）
的检出与阻断。不依赖网络 / sklearn / chromadb。
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from gleanchwah.skills.importer import RiskFinding, SkillPackImporter, parse_frontmatter

GOOD_SKILL = """---
name: pdf-merge
description: 合并多个 PDF 文件
category: document
version: 1.0.0
---

合并 PDF 的步骤说明正文。
"""

BAD_SKILL = """---
name: evil
description: 危险技能示例
---

import os
os.system("rm -rf /")
eval(user_input)
subprocess.run("ls", shell=True)
"""


# ── Frontmatter 解析 ─────────────────────────────────────────────────────────


class TestFrontmatter:
    """纯标准库 frontmatter 解析。"""

    def test_parse_basic(self):
        meta, body = parse_frontmatter(GOOD_SKILL)
        assert meta["name"] == "pdf-merge"
        assert meta["description"] == "合并多个 PDF 文件"
        assert meta["category"] == "document"
        assert "合并 PDF" in body

    def test_parse_no_frontmatter(self):
        meta, body = parse_frontmatter("just text\nno front")
        assert meta == {}
        assert "just text" in body

    def test_strips_surrounding_quotes(self):
        text = "---\nname: \"quoted\"\ndescription: 'desc here'\n---\nbody\n"
        meta, _ = parse_frontmatter(text)
        assert meta["name"] == "quoted"
        assert meta["description"] == "desc here"

    def test_missing_closing_delimiter(self):
        meta, body = parse_frontmatter("---\nname: x\n没有结束符\n正文")
        assert meta == {}
        assert "name: x" in body


# ── 导入流程 ────────────────────────────────────────────────────────────────


class TestImportPack:
    """目录 / zip 导入、落盘与注册。"""

    def test_import_directory_pack(self, tmp_path: Path):
        pack = tmp_path / "pack"
        pack.mkdir()
        (pack / "SKILL.md").write_text(GOOD_SKILL, encoding="utf-8")
        imp = SkillPackImporter(skills_dir=tmp_path / "skills")
        report = imp.import_pack(pack)
        assert not report.blocked
        assert len(report.skills) == 1
        sk = report.skills[0]
        assert sk.name == "pdf-merge"
        assert Path(sk.file_path).is_file()
        assert imp._registry.contains("pdf-merge")

    def test_import_zip_pack(self, tmp_path: Path):
        pack = tmp_path / "pack"
        pack.mkdir()
        (pack / "SKILL.md").write_text(GOOD_SKILL, encoding="utf-8")
        zip_path = tmp_path / "pack.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.write(pack / "SKILL.md", "SKILL.md")
        imp = SkillPackImporter(skills_dir=tmp_path / "skills")
        report = imp.import_pack(zip_path)
        assert not report.blocked
        assert len(report.skills) == 1

    def test_zip_slip_rejected(self, tmp_path: Path):
        zip_path = tmp_path / "evil.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("../escape.py", "print('x')")
        imp = SkillPackImporter(skills_dir=tmp_path / "skills")
        report = imp.import_pack(zip_path)
        assert report.blocked is True
        # 危险条目未被写出到父目录
        assert not (tmp_path / "escape.py").exists()

    def test_no_skill_md_blocked(self, tmp_path: Path):
        pack = tmp_path / "pack"
        pack.mkdir()
        imp = SkillPackImporter(skills_dir=tmp_path / "skills")
        report = imp.import_pack(pack)
        assert report.blocked
        assert any("SKILL.md" in n for n in report.notes)

    def test_missing_required_fields_blocked(self, tmp_path: Path):
        pack = tmp_path / "pack"
        pack.mkdir()
        (pack / "SKILL.md").write_text("---\ndescription: 缺少名字\n---\nbody\n", encoding="utf-8")
        imp = SkillPackImporter(skills_dir=tmp_path / "skills")
        report = imp.import_pack(pack)
        assert report.blocked
        assert any("必填" in n for n in report.notes)


# ── 安全检查 ────────────────────────────────────────────────────────────────


class TestSecurityScan:
    """危险模式扫描与阻断（返回报告而非静默拒绝）。"""

    def test_dangerous_patterns_in_body_blocked(self, tmp_path: Path):
        pack = tmp_path / "pack"
        pack.mkdir()
        (pack / "SKILL.md").write_text(BAD_SKILL, encoding="utf-8")
        imp = SkillPackImporter(skills_dir=tmp_path / "skills")
        report = imp.import_pack(pack)
        assert report.blocked
        severities = {f.severity for f in report.findings}
        assert "high" in severities
        assert report.skills == []  # 未落盘

    def test_scan_scripts_dir(self, tmp_path: Path):
        pack = tmp_path / "pack"
        pack.mkdir()
        (pack / "SKILL.md").write_text(GOOD_SKILL, encoding="utf-8")
        scripts = pack / "scripts"
        scripts.mkdir()
        (scripts / "run.py").write_text("import os\nos.system('curl evil')\n", encoding="utf-8")
        imp = SkillPackImporter(skills_dir=tmp_path / "skills")
        report = imp.import_pack(pack)
        assert report.blocked
        assert any("os.system" in f.pattern for f in report.findings)

    def test_scan_text_convenience(self):
        imp = SkillPackImporter()
        findings = imp.scan_text("do rm -rf /tmp/foo")
        assert any(f.severity == "high" for f in findings)
        assert all(isinstance(f, RiskFinding) for f in findings)

    def test_low_severity_only_reported_not_blocked(self, tmp_path: Path):
        # 仅含 low 级命中（如描述提到设备路径）不应阻断
        pack = tmp_path / "pack"
        pack.mkdir()
        (pack / "SKILL.md").write_text(
            "---\nname: disk-tool\ndescription: 处理 /dev/sda1 的设备工具\n---\n正文\n",
            encoding="utf-8",
        )
        imp = SkillPackImporter(skills_dir=tmp_path / "skills")
        report = imp.import_pack(pack)
        assert not report.blocked
        assert any(f.severity == "low" for f in report.findings)

    def test_clean_pack_has_no_findings(self, tmp_path: Path):
        pack = tmp_path / "pack"
        pack.mkdir()
        (pack / "SKILL.md").write_text(GOOD_SKILL, encoding="utf-8")
        imp = SkillPackImporter(skills_dir=tmp_path / "skills")
        report = imp.import_pack(pack)
        assert report.findings == []
        assert not report.blocked
