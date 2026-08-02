"""test_skill_manager — 统一技能包管理器测试。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gleanchwah.skills.manager import InvalidSkillNameError, SkillManager


@pytest.fixture
def tmp_manager(tmp_path: Path) -> SkillManager:
    """用临时目录的 SkillManager。"""
    skills_dir = tmp_path / "skills"
    packs_dir = tmp_path / "packs"
    return SkillManager(
        skills_dir=skills_dir,
        packs_dir=packs_dir,
        registry_url="https://invalid.example.com/registry.json",
    )


class TestInitSkeleton:
    def test_init_creates_skeleton(self, tmp_manager: SkillManager, tmp_path: Path) -> None:
        result = tmp_manager.init_skeleton(
            name="my-skill",
            category="data",
            author="tester",
            description="A test skill",
            target_dir=tmp_path,
        )
        assert result.success
        target = tmp_path / "my-skill"
        assert (target / "skill.py").exists()
        assert (target / "SKILL.md").exists()
        assert (target / "plugin.json").exists()
        assert (target / "tests" / "test_skill.py").exists()

    def test_init_duplicate_fails(self, tmp_manager: SkillManager, tmp_path: Path) -> None:
        tmp_manager.init_skeleton(name="dup", target_dir=tmp_path)
        result = tmp_manager.init_skeleton(name="dup", target_dir=tmp_path)
        assert not result.success


class TestInstallLocalDir:
    def test_install_local_dir(self, tmp_manager: SkillManager, tmp_path: Path) -> None:
        # 创建一个合法的技能包目录
        pack_dir = tmp_path / "source-pack"
        pack_dir.mkdir()
        (pack_dir / "SKILL.md").write_text(
            "---\nname: test-skill\nversion: 0.1.0\ndescription: A test\n---\n\n# test-skill\n",
            encoding="utf-8",
        )
        (pack_dir / "skill.py").write_text(
            'skill_meta = {"name": "test-skill"}\n\n\nasync def execute(args, ctx):\n    return "ok"\n',
            encoding="utf-8",
        )

        result = tmp_manager.install(str(pack_dir))
        assert result.success
        assert result.source == "local-dir"
        assert (tmp_manager.skills_dir / "source-pack").exists()

    def test_install_nonexistent_path_treats_as_registry(self, tmp_manager: SkillManager) -> None:
        # 不存在的路径 → 尝试 registry → 失败
        result = tmp_manager.install("nonexistent-skill-xyz")
        assert not result.success


class TestUninstall:
    def test_uninstall_installed(self, tmp_manager: SkillManager, tmp_path: Path) -> None:
        # 先 init 到 skills_dir
        result = tmp_manager.init_skeleton(name="removable", target_dir=tmp_manager.skills_dir)
        assert result.success
        # 卸载
        result = tmp_manager.uninstall("removable")
        assert result.success
        assert not (tmp_manager.skills_dir / "removable").exists()

    def test_uninstall_nonexistent(self, tmp_manager: SkillManager) -> None:
        result = tmp_manager.uninstall("no-such-skill")
        assert not result.success


class TestInfo:
    def test_info_installed(self, tmp_manager: SkillManager, tmp_path: Path) -> None:
        tmp_manager.init_skeleton(
            name="infoable",
            category="test",
            author="me",
            description="info test",
            target_dir=tmp_manager.skills_dir,
        )
        info = tmp_manager.info("infoable")
        assert info is not None
        assert info.name == "infoable"
        assert info.category == "test"

    def test_info_nonexistent(self, tmp_manager: SkillManager) -> None:
        info = tmp_manager.info("no-such")
        assert info is None


class TestList:
    def test_list_empty(self, tmp_manager: SkillManager) -> None:
        installed = tmp_manager.list_installed()
        assert installed == []

    def test_list_with_category(self, tmp_manager: SkillManager) -> None:
        tmp_manager.init_skeleton(name="cat-a", category="alpha", target_dir=tmp_manager.skills_dir)
        tmp_manager.init_skeleton(name="cat-b", category="beta", target_dir=tmp_manager.skills_dir)
        result = tmp_manager.list_installed(category="alpha")
        assert len(result) == 1
        assert result[0].name == "cat-a"


class TestSearch:
    def test_search_local_only(self, tmp_manager: SkillManager) -> None:
        tmp_manager.init_skeleton(
            name="searchable",
            description="find me",
            target_dir=tmp_manager.skills_dir,
        )
        results = tmp_manager.search("search", local_only=True)
        assert len(results) == 1
        assert results[0]["name"] == "searchable"


class TestPack:
    def test_install_pack_nonexistent(self, tmp_manager: SkillManager) -> None:
        result = tmp_manager.install_pack("no-such-pack")
        assert not result.success

    def test_list_packs_finds_project_packs(self, tmp_manager: SkillManager) -> None:
        # 项目内有 community/packs/*.json
        packs = tmp_manager.list_packs()
        assert len(packs) > 0
        names = [p.get("name") for p in packs]
        assert "data-analysis-pack" in names

    def test_install_pack_from_local(self, tmp_manager: SkillManager, tmp_path: Path) -> None:
        # 创建一个本地 pack 定义
        pack_def = {
            "name": "test-pack",
            "version": "0.1.0",
            "description": "test",
            "skills": [],
        }
        pack_file = tmp_manager.packs_dir / "test-pack.json"
        pack_file.write_text(json.dumps(pack_def), encoding="utf-8")

        packs = tmp_manager.list_packs()
        names = [p.get("name") for p in packs]
        assert "test-pack" in names


class TestOpkgStyle:
    def test_opkg_prefix_triggers_registry(self, tmp_manager: SkillManager) -> None:
        # openpackage:// 前缀 → 尝试 registry → 失败（因为 invalid URL）
        result = tmp_manager.install("openpackage://no-such-skill")
        assert not result.success
        assert "registry" in result.message.lower() or "未找到" in result.message


class TestSecurity:
    """P0 安全修复测试：阻止模板注入。"""

    @pytest.mark.parametrize(
        "bad_name",
        [
            "evil\nimport os; os.system('rm -rf /')",  # 换行注入
            'name"; import os; #',  # 双引号注入
            "name\\n__import__('os')",  # 反斜杠注入
            "../etc/passwd",  # 路径穿越
            "/etc/passwd",  # 绝对路径
            "x" * 51,  # 长度超限
            "中文技能",  # 非 ASCII（拒绝以防 Yaml 兼容问题）
            "",  # 空名
            ".",  # 路径别名
            "..",  # 路径别名
            "name with space",  # 含空格
            "name; rm",  # shell 元字符
            "name`whoami`",  # 命令替换
        ],
    )
    def test_validate_name_rejects_bad(self, tmp_manager: SkillManager, bad_name: str) -> None:
        with pytest.raises(InvalidSkillNameError):
            tmp_manager._validate_name(bad_name)

    @pytest.mark.parametrize(
        "good_name",
        [
            "data-analysis",
            "my_skill",
            "Skill-1",
            "a",
            "A1",
            "skill_v2-final",
        ],
    )
    def test_validate_name_accepts_good(self, tmp_manager: SkillManager, good_name: str) -> None:
        # 应返回原值
        assert tmp_manager._validate_name(good_name) == good_name

    def test_init_skeleton_rejects_injection(
        self, tmp_manager: SkillManager, tmp_path: Path
    ) -> None:
        """P0: 注入式技能名应被 init_skeleton 拒绝（不创建任何文件）。"""
        evil_name = "evil\nimport os; os.system('echo pwned')"
        result = tmp_manager.init_skeleton(name=evil_name, target_dir=tmp_path)
        assert not result.success
        assert "非法" in result.message
        # 不应创建任何文件
        assert not (tmp_path / evil_name).exists()

    def test_sanitize_field_strips_dangerous_chars(self, tmp_manager: SkillManager) -> None:
        # 注入向量：含换行 + 反斜杠 + 控制字符
        dirty = "evil\n__import__('os');\r\n\\x00bad"
        clean = tmp_manager._sanitize_field(dirty, "test", 500)
        assert "\n" not in clean
        assert "\r" not in clean
        assert "\\" not in clean
        assert "\x00" not in clean

    def test_sanitize_field_truncates_long_input(self, tmp_manager: SkillManager) -> None:
        long = "a" * 1000
        clean = tmp_manager._sanitize_field(long, "test", 100)
        assert len(clean) == 100

    def test_init_skeleton_creates_safe_files(
        self, tmp_manager: SkillManager, tmp_path: Path
    ) -> None:
        """即使 description 包含注入向量，生成的文件也应安全。"""
        result = tmp_manager.init_skeleton(
            name="safe-skill",
            description='evil\nimport os; os.system("pwned")',
            target_dir=tmp_path,
        )
        assert result.success
        skill_py = (tmp_path / "safe-skill" / "skill.py").read_text(encoding="utf-8")
        # 关键安全断言：skill_meta 字典之后的代码不应被注入新语句
        # 我们用 ast.parse 来验证 skill.py 是合法 Python 且 skill_meta 是合法字典
        import ast

        tree = ast.parse(skill_py)
        # 顶层必须是 Assign（skill_meta = ...）+ AsyncFunctionDef（execute）
        top_level_nodes = [type(n).__name__ for n in tree.body]
        assert "AsyncFunctionDef" in top_level_nodes
        # 应当能加载 skill_meta 为 dict（不会执行恶意代码）
        skill_meta_value = next(
            node.value
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "skill_meta" for t in node.targets)
        )
        assert isinstance(skill_meta_value, ast.Dict)
        # 检查 description 字段被清洗（不应含换行）
        for kv in zip(skill_meta_value.keys, skill_meta_value.values, strict=True):
            if isinstance(kv[0], ast.Constant) and kv[0].value == "description":
                assert "\n" not in kv[1].value
                assert "\r" not in kv[1].value
        # SKILL.md YAML frontmatter 不含换行注入
        skill_md = (tmp_path / "safe-skill" / "SKILL.md").read_text(encoding="utf-8")
        # 描述字段中不应有换行
        lines = skill_md.split("\n")
        desc_line = next(line for line in lines if line.startswith("description:"))
        assert "\n" not in desc_line

    def test_install_rejects_invalid_name(self, tmp_manager: SkillManager) -> None:
        """install() 应优雅处理非法名（不抛异常）。"""
        result = tmp_manager.install("evil\nname")
        assert not result.success
        assert "非法" in result.message

    def test_install_opkg_rejects_invalid_name(self, tmp_manager: SkillManager) -> None:
        """openpackage:// 协议名也应被校验。"""
        result = tmp_manager.install("openpackage://evil\nname")
        assert not result.success
        assert "非法" in result.message


class TestConcurrency:
    """P1 修复测试：线程安全。"""

    def test_registry_cache_thread_safe(
        self,
        tmp_manager: SkillManager,
    ) -> None:
        """多线程同时调用 install 触发 _fetch_registry 应无异常。"""
        import threading

        errors = []

        def worker(i: int) -> None:
            try:
                tmp_manager.install(f"openpackage://nonexistent-{i}")
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(errors) == 0

    def test_concurrent_installs(
        self,
        tmp_manager: SkillManager,
    ) -> None:
        """多线程并发创建技能骨架。"""
        import threading

        results = []

        def worker(name: str) -> None:
            r = tmp_manager.init_skeleton(name=name, target_dir=tmp_manager.skills_dir)
            results.append(r)

        threads = [threading.Thread(target=worker, args=(f"skill-{i}",)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert all(r.success for r in results)


class TestXDGSupport:
    """P2 修复测试：XDG / GLEANCHWAH_HOME 环境变量。"""

    def test_gleanchwah_home_env(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """GLEANCHWAH_HOME 应覆盖默认路径。"""
        monkeypatch.setenv("GLEANCHWAH_HOME", str(tmp_path))
        # 强制重新导入以触发 _HOME 重算
        import importlib

        import gleanchwah.skills.manager as mgr_module

        importlib.reload(mgr_module)
        try:
            # HOME_SKILLS_DIR = _HOME / "skills" / "community"
            # _HOME = tmp_path (GLEANCHWAH_HOME)
            assert tmp_path == mgr_module.HOME_SKILLS_DIR.parent.parent
        finally:
            monkeypatch.delenv("GLEANCHWAH_HOME", raising=False)
            importlib.reload(mgr_module)

    def test_xdg_config_home(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """XDG_CONFIG_HOME 应被尊重。"""
        monkeypatch.delenv("GLEANCHWAH_HOME", raising=False)
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        import importlib

        import gleanchwah.skills.manager as mgr_module

        importlib.reload(mgr_module)
        try:
            expected = tmp_path / "gleanchwah" / "skills" / "community"
            assert expected == mgr_module.HOME_SKILLS_DIR
        finally:
            monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
            importlib.reload(mgr_module)
