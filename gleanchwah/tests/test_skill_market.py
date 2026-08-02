"""Tests for SkillMarketDB + SkillMarketAPI."""

import tempfile
from pathlib import Path

import pytest

from gleanchwah.desktop.server.skill_market_api import (
    SkillMarketDB,
    SkillMarketEntry,
)


@pytest.fixture
def tmp_db():
    """Create a temporal DB for testing."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db = SkillMarketDB(db_path)
    yield db
    # Windows 上必须先关闭 SQLite 连接才能删除文件（WinError 32）
    db.close()
    Path(db_path).unlink(missing_ok=True)


class TestSkillMarketDB:
    def test_publish_new(self, tmp_db):
        entry = SkillMarketEntry(skill_id="test-skill", name="Test", description="Desc")
        tmp_db.publish(entry)
        result = tmp_db.get("test-skill")
        assert result["name"] == "Test"
        assert result["description"] == "Desc"
        assert result["version"] == "1.0.0"

    def test_publish_update(self, tmp_db):
        e1 = SkillMarketEntry(skill_id="s1", name="Old", description="Old", version="1.0.0")
        tmp_db.publish(e1)
        e2 = SkillMarketEntry(skill_id="s1", name="New", description="New", version="2.0.0")
        tmp_db.publish(e2)
        result = tmp_db.get("s1")
        assert result["name"] == "New"
        assert result["version"] == "2.0.0"

    def test_unpublish(self, tmp_db):
        tmp_db.publish(SkillMarketEntry(skill_id="s1", name="X", description="Test skill"))
        assert tmp_db.get("s1") is not None
        tmp_db.unpublish("s1")
        assert tmp_db.get("s1") is None

    def test_list_empty(self, tmp_db):
        assert tmp_db.list() == []

    def test_list_filtered(self, tmp_db):
        for i in range(5):
            tmp_db.publish(
                SkillMarketEntry(
                    skill_id=f"s{i}",
                    name=f"Skill {i}",
                    description=f"Skill {i}",
                    category="test" if i < 3 else "other",
                )
            )
        result = tmp_db.list(category="test")
        assert len(result) == 3

    def test_search(self, tmp_db):
        tmp_db.publish(SkillMarketEntry(skill_id="a", name="Hello World", description="Hello"))
        tmp_db.publish(SkillMarketEntry(skill_id="b", name="Goodbye", description="Goodbye"))
        result = tmp_db.list(q="hello")
        assert len(result) == 1
        assert result[0]["skill_id"] == "a"

    def test_popular(self, tmp_db):
        for i in range(15):
            e = SkillMarketEntry(
                skill_id=f"s{i}", name=f"S{i}", description=f"S{i}", downloads=i * 10
            )
            tmp_db.publish(e)
        top = tmp_db.popular(limit=5)
        assert len(top) == 5
        assert top[0]["downloads"] >= top[1]["downloads"]

    def test_rate(self, tmp_db):
        tmp_db.publish(SkillMarketEntry(skill_id="s1", name="X", description="X"))
        tmp_db.rate("s1", "user1", 5)
        tmp_db.rate("s1", "user2", 3)
        entry = tmp_db.get("s1")
        assert entry["rating_count"] == 2
        assert entry["avg_rating"] == 4.0

    def test_rate_idempotent(self, tmp_db):
        tmp_db.publish(SkillMarketEntry(skill_id="s1", name="X", description="X"))
        tmp_db.rate("s1", "user1", 5)
        tmp_db.rate("s1", "user1", 3)  # update
        entry = tmp_db.get("s1")
        assert entry["rating_count"] == 1
        assert entry["avg_rating"] == 3.0

    def test_increment_downloads(self, tmp_db):
        tmp_db.publish(SkillMarketEntry(skill_id="s1", name="X", description="X"))
        tmp_db.increment_downloads("s1")
        tmp_db.increment_downloads("s1")
        assert tmp_db.get("s1")["downloads"] == 2

    def test_categories(self, tmp_db):
        tmp_db.publish(
            SkillMarketEntry(skill_id="a", name="A", description="A", category="analytics")
        )
        tmp_db.publish(
            SkillMarketEntry(skill_id="b", name="B", description="B", category="analytics")
        )
        tmp_db.publish(SkillMarketEntry(skill_id="c", name="C", description="C", category="chat"))
        cats = tmp_db.categories()
        assert sorted(cats) == ["analytics", "chat"]

    def test_get_nonexistent(self, tmp_db):
        assert tmp_db.get("nonexistent") is None
