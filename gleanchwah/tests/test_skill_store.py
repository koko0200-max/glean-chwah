"""SkillStore 测试 — B9 Skill 商店。"""

from __future__ import annotations

from gleanchwah.community.skill_store import SkillStore, StoreSkill


class TestSkillStore:
    def test_publish(self):
        store = SkillStore()
        assert store.publish(StoreSkill(id="s1", name="review"))
        assert store.total_skills == 1

    def test_publish_duplicate(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        assert not store.publish(StoreSkill(id="s1", name="b"))

    def test_unpublish(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        assert store.unpublish("s1")
        assert store.total_skills == 0

    def test_update(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        assert store.update("s1", name="b", description="updated")
        skill = store.get_skill("s1")
        assert skill.name == "b"
        assert skill.description == "updated"

    def test_search_by_name(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="code-review"))
        store.publish(StoreSkill(id="s2", name="data-parser"))
        results = store.search("code")
        assert len(results) == 1
        assert results[0].name == "code-review"

    def test_search_by_tags(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a", tags=["code"]))
        store.publish(StoreSkill(id="s2", name="b", tags=["data"]))
        results = store.search(tags=["code"])
        assert len(results) == 1

    def test_search_empty_query(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        store.publish(StoreSkill(id="s2", name="b"))
        results = store.search()
        assert len(results) == 2

    def test_install(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        assert store.install("s1")
        assert store.is_installed("s1")
        assert store.installed_count == 1

    def test_install_nonexistent(self):
        store = SkillStore()
        assert not store.install("nonexistent")

    def test_install_already_installed(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        store.install("s1")
        assert store.install("s1")
        assert store.get_skill("s1").install_count == 1

    def test_uninstall(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        store.install("s1")
        assert store.uninstall("s1")
        assert not store.is_installed("s1")

    def test_rate(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        assert store.rate("s1", rating=4.5)
        assert store.get_skill("s1").rating == 4.5

    def test_rate_invalid(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        assert not store.rate("s1", rating=6.0)

    def test_list_installed(self):
        store = SkillStore()
        store.publish(StoreSkill(id="s1", name="a"))
        store.publish(StoreSkill(id="s2", name="b"))
        store.install("s1")
        installed = store.list_installed()
        assert len(installed) == 1

    def test_store_skill_defaults(self):
        skill = StoreSkill(id="x", name="test")
        assert skill.version == "0.1.0"
        assert skill.tags == []
        assert skill.rating == 0.0
