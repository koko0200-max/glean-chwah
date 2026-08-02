"""test_file_memory — 文件式记忆系统测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from gleanchwah.core.file_memory import FileMemory, FileMemoryConfig


@pytest.fixture
def fm(tmp_path: Path) -> FileMemory:
    """用临时目录的 FileMemory。"""
    config = FileMemoryConfig(
        soul_path=tmp_path / "SOUL.md",
        user_path=tmp_path / "USER.md",
        memory_path=tmp_path / "MEMORY.md",
        heartbeat_path=tmp_path / "HEARTBEAT.md",
        max_heartbeat=5,
    )
    return FileMemory(config=config)


class TestInit:
    def test_init_creates_all_files(self, fm: FileMemory) -> None:
        created = fm.init_if_missing()
        assert len(created) == 4
        assert fm.config.soul_path.exists()
        assert fm.config.user_path.exists()
        assert fm.config.memory_path.exists()
        assert fm.config.heartbeat_path.exists()

    def test_init_idempotent(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        created = fm.init_if_missing()
        assert len(created) == 0


class TestSoul:
    def test_read_soul_default(self, fm: FileMemory) -> None:
        soul = fm.read_soul()
        assert "SOUL" in soul
        assert "拾遗" in soul

    def test_read_soul_custom(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        fm.config.soul_path.write_text("# My Custom Soul", encoding="utf-8")
        soul = fm.read_soul()
        assert "My Custom Soul" in soul


class TestUser:
    def test_append_user(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        fm.append_user("名称: koko", category="basic")
        user = fm.read_user()
        assert "koko" in user
        assert "basic" in user

    def test_append_user_multiple(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        fm.append_user("名称: koko", category="basic")
        fm.append_user("喜欢 Python", category="preference")
        user = fm.read_user()
        assert "koko" in user
        assert "Python" in user


class TestMemory:
    def test_append_and_read_memory(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        fm.append_memory("用户喜欢简洁的回复", category="preference")
        fm.append_memory("项目使用 Python 3.12", category="fact")

        entries = fm.read_memory()
        assert len(entries) >= 2
        contents = [e.content for e in entries]
        assert any("简洁" in c for c in contents)
        assert any("Python" in c for c in contents)

    def test_search_memory(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        fm.append_memory("用户喜欢 Python", category="preference")
        fm.append_memory("项目使用 Rust", category="fact")

        results = fm.search_memory("Python")
        assert len(results) >= 1
        assert any("Python" in r.content for r in results)

    def test_search_memory_no_match(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        fm.append_memory("hello world", category="fact")
        results = fm.search_memory("nonexistent")
        assert len(results) == 0


class TestHeartbeat:
    def test_heartbeat_single(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        fm.heartbeat({"status": "ok", "skills": 48})
        entries = fm.read_heartbeat()
        assert len(entries) >= 1
        assert any("ok" in e.content for e in entries)

    def test_heartbeat_ring_buffer(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        for i in range(10):  # 超过 max_heartbeat=5
            fm.heartbeat({"iter": i})

        entries = fm.read_heartbeat()
        assert len(entries) <= fm.config.max_heartbeat
        # 应保留最近的 5 条 (iter 5-9)
        all_content = " ".join(e.content for e in entries)
        assert "**iter**: 9" in all_content
        assert "**iter**: 5" in all_content
        assert "**iter**: 4" not in all_content


class TestStats:
    def test_stats(self, fm: FileMemory) -> None:
        fm.init_if_missing()
        fm.append_memory("test fact", category="fact")
        fm.heartbeat({"status": "ok"})

        stats = fm.stats()
        assert stats["soul"]["exists"]
        assert stats["user"]["exists"]
        assert stats["memory"]["exists"]
        assert stats["memory"]["entries"] >= 1
        assert stats["heartbeat"]["entries"] >= 1


class TestP1P2Fixes:
    """P1/P2 修复测试：中文 category / tags / 原子写入 / search 增强。"""

    def test_chinese_category(self, fm: FileMemory) -> None:
        """P1 修复：中文 category 应被正确解析。"""
        fm.init_if_missing()
        fm.append_memory("用户喜欢简洁回复", category="偏好")
        entries = fm.read_memory()
        assert any(e.category == "偏好" for e in entries)

    def test_tags_roundtrip(self, fm: FileMemory) -> None:
        """P2 修复：tags 写入与解析。"""
        fm.init_if_missing()
        fm.append_memory("Python 3.12 项目", category="fact", tags=["python", "tech"])
        entries = fm.read_memory()
        # 找到刚追加的条目
        matched = [e for e in entries if "Python 3.12" in e.content]
        assert len(matched) == 1
        assert "python" in matched[0].tags
        assert "tech" in matched[0].tags

    def test_chinese_tags(self, fm: FileMemory) -> None:
        """P2 修复：中文 tags 应被正确解析。"""
        fm.init_if_missing()
        fm.append_memory("用户是 koko", category="basic", tags=["中文", "用户"])
        entries = fm.read_memory()
        matched = [e for e in entries if "koko" in e.content]
        assert len(matched) == 1
        assert "中文" in matched[0].tags
        assert "用户" in matched[0].tags

    def test_search_memory_with_tags(self, fm: FileMemory) -> None:
        """P2 修复：search_memory 支持 tags 过滤。"""
        fm.init_if_missing()
        fm.append_memory("Rust 编程", tags=["rust", "systems"])
        fm.append_memory("Python 编程", tags=["python", "scripting"])
        results = fm.search_memory("", tags=["python"])
        assert any("Python" in r.content for r in results)
        assert not any("Rust" in r.content for r in results)

    def test_search_memory_with_query(self, fm: FileMemory) -> None:
        """P2 修复：search_memory 评分排序。"""
        fm.init_if_missing()
        fm.append_memory("用户喜欢 Python", category="preference")
        fm.append_memory("项目使用 Rust", category="fact")
        results = fm.search_memory("Python")
        assert len(results) >= 1
        assert "Python" in results[0].content

    def test_atomic_write_no_corruption(self, fm: FileMemory) -> None:
        """P1 修复：heartbeat 应原子写入（崩溃后文件仍可读）。"""
        fm.init_if_missing()
        # 模拟多次心跳
        for i in range(3):
            fm.heartbeat({"iter": i})
        # 文件应存在且可解析
        entries = fm.read_heartbeat()
        assert len(entries) >= 3
        # 验证最后一次心跳内容
        assert any("**iter**: 2" in e.content for e in entries)

    def test_empty_search_returns_all(self, fm: FileMemory) -> None:
        """P2 修复：空 query + 空 tags 返回全部。"""
        fm.init_if_missing()
        fm.append_memory("first", category="fact")
        fm.append_memory("second", category="fact")
        results = fm.search_memory("")
        assert len(results) >= 2
        contents = [r.content for r in results]
        assert "first" in contents
        assert "second" in contents
