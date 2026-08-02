"""test_auto_discover — Skills 文件自动发现测试。"""

from __future__ import annotations

from gleanchwah.skills.auto_discover import (
    BUILTIN_DIR,
    auto_discover,
    discover_and_load,
    discover_meta_list,
    discover_summary,
    scan_directory,
)


class TestScanDirectory:
    def test_scan_builtin(self) -> None:
        skills = scan_directory(
            BUILTIN_DIR, source="builtin", package_prefix="gleanchwah.skills.builtin."
        )
        assert len(skills) > 40  # 至少 40 个内置技能
        assert all(s.source == "builtin" for s in skills)
        # 不应包含 __init__ 等
        names = [s.name for s in skills]
        assert "__init__" not in names

    def test_scan_nonexistent_dir(self, tmp_path) -> None:

        skills = scan_directory(tmp_path / "no-such", source="test")
        assert skills == []


class TestAutoDiscover:
    def test_auto_discover_finds_builtin(self) -> None:
        skills = auto_discover(include_community=False)
        builtin = [s for s in skills if s.source == "builtin"]
        assert len(builtin) > 40

    def test_auto_discover_sources(self) -> None:
        skills = auto_discover()
        sources = {s.source for s in skills}
        assert "builtin" in sources

    def test_auto_discover_exclude_community(self) -> None:
        with_community = auto_discover(include_community=True)
        without = auto_discover(include_community=False)
        # 不含社区的可能少一些
        assert len(without) <= len(with_community)


class TestDiscoverAndLoad:
    def test_discover_and_load(self) -> None:
        loaded = discover_and_load()
        assert len(loaded) > 40
        # 每个加载的模块应有 skill_meta
        for name, mod in loaded.items():
            assert hasattr(mod, "skill_meta"), f"{name} 缺少 skill_meta"

    def test_discover_meta_list(self) -> None:
        metas = discover_meta_list()
        assert len(metas) > 40
        for m in metas:
            assert "name" in m
            assert "description" in m


class TestDiscoverSummary:
    def test_summary(self) -> None:
        summary = discover_summary()
        assert summary["builtin_total"] > 40
        assert summary["builtin_loaded"] > 0
        assert summary["builtin_loaded"] <= summary["builtin_total"]
