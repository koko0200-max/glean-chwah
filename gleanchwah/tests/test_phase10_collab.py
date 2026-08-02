"""Phase 10 E2E — Collaboration & sharing.

Covers:
  - 10.1 SkillMarket: publish / search / install / rate
  - 10.2 SharedMemory: FTS5 search / write / pin / author stats
  - 10.3 AgentTemplate: built-in seed / list / clone / custom
  - 10.4 CollabDashboard: aggregated stats
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

# ══════════════════════════════════════════════════════════════════════
# 10.1 — SkillMarket
# ══════════════════════════════════════════════════════════════════════


class TestSkillMarket:
    @pytest.fixture
    def market(self):
        from gleanchwah.multi_tenant.skill_market import SkillMarket

        d = tempfile.mkdtemp()
        m = SkillMarket(org_id=1, db_path=Path(d) / "market.db")
        yield m
        m.close()
        import shutil

        shutil.rmtree(d, ignore_errors=True)

    def test_publish_and_search(self, market):
        from gleanchwah.types import Skill

        skill = Skill(
            name="test-skill",
            description="A test skill with detailed description",
            category="data",
            instructions="do stuff",
        )
        market.publish(skill, publisher_id=10)

        results = market.search("test")
        assert len(results) == 1
        assert results[0]["name"] == "test-skill"
        assert results[0]["installs"] == 0

    def test_search_by_category(self, market):
        from gleanchwah.types import Skill

        market.publish(
            Skill(
                name="s1", description="Data skill description", category="data", instructions=""
            ),
            10,
        )
        market.publish(
            Skill(name="s2", description="Dev skill description", category="dev", instructions=""),
            10,
        )

        results = market.search(category="data")
        assert len(results) == 1
        assert results[0]["name"] == "s1"

    def test_install(self, market):
        from gleanchwah.types import Skill

        market.publish(
            Skill(name="my-skill", description="My skill description here", instructions="x"), 10
        )
        ok = market.install("my-skill", user_id=20)
        assert ok is True

        # Install count incremented
        results = market.search("my-skill")
        assert results[0]["installs"] == 1

        installed = market.get_installed(20)
        assert "my-skill" in installed

    def test_rate(self, market):
        from gleanchwah.types import Skill

        market.publish(
            Skill(name="r-skill", description="Rateable skill description", instructions="x"), 10
        )
        market.rate("r-skill", user_id=10, stars=5, comment="Great!")
        market.rate("r-skill", user_id=20, stars=3)

        rating = market.get_rating("r-skill")
        assert rating["avg"] == 4.0
        assert rating["count"] == 2

    def test_rate_bounds(self, market):
        from gleanchwah.types import Skill

        market.publish(
            Skill(name="b-skill", description="Boundary test skill desc", instructions="x"), 10
        )
        assert market.rate("b-skill", 10, 5) is True
        assert market.rate("b-skill", 10, 0) is False
        assert market.rate("b-skill", 10, 6) is False

    def test_install_nonexistent(self, market):
        assert market.install("nope", 10) is False

    def test_stats(self, market):
        from gleanchwah.types import Skill

        market.publish(
            Skill(name="s1", description="Stats skill description test", instructions="x"), 10
        )
        market.publish(
            Skill(name="s2", description="Another stats skill desc test", instructions="x"), 10
        )

        s = market.stats
        assert s["total_skills"] == 2
        assert s["org_id"] == 1


# ══════════════════════════════════════════════════════════════════════
# 10.2 — SharedMemory
# ══════════════════════════════════════════════════════════════════════


class TestSharedMemory:
    @pytest.fixture
    def sm(self):
        from gleanchwah.multi_tenant.shared_memory import SharedMemory

        d = tempfile.mkdtemp()
        m = SharedMemory(org_id=1, base_dir=d)
        yield m
        m.close()
        import shutil

        shutil.rmtree(d, ignore_errors=True)

    def test_write_and_search(self, sm):
        sm.write("广东基地缺货率 18%，需要补货", author_id=10, author_name="Alice")
        sm.write("福建基地运费上涨 12%", author_id=10, author_name="Alice")

        results = sm.search("缺货")
        assert len(results) >= 1
        assert any("18%" in r["content"] for r in results)

    def test_recent(self, sm):
        sm.write("Entry 1", 10, "A")
        sm.write("Entry 2", 10, "A")
        recent = sm.recent(limit=2)
        assert len(recent) == 2
        assert recent[0]["content"] == "Entry 2"  # newest first

    def test_by_author(self, sm):
        sm.write("Alice's entry", 10, "Alice")
        sm.write("Bob's entry", 20, "Bob")

        alice = sm.by_author(10)
        assert len(alice) == 1
        assert alice[0]["author_name"] == "Alice"

    def test_pin(self, sm):
        eid = sm.write("Important", 10)
        sm.pin(eid)
        pinned = sm.pinned()
        assert len(pinned) == 1
        assert pinned[0]["id"] == eid

    def test_unpin(self, sm):
        eid = sm.write("Temp", 10)
        sm.pin(eid)
        sm.unpin(eid)
        assert len(sm.pinned()) == 0

    def test_delete(self, sm):
        eid = sm.write("Bye", 10)
        assert sm.delete(eid) is True
        assert sm.get(eid) is None

    def test_count(self, sm):
        sm.write("A", 10)
        sm.write("B", 10)
        assert sm.count == 2

    def test_author_stats(self, sm):
        sm.write("A1", 10, "Alice")
        sm.write("A2", 10, "Alice")
        sm.write("B1", 20, "Bob")

        stats = sm.author_stats
        alice = [s for s in stats if s["author_id"] == 10][0]
        assert alice["entries"] == 2


# ══════════════════════════════════════════════════════════════════════
# 10.3 — Agent Templates
# ══════════════════════════════════════════════════════════════════════


class TestAgentTemplates:
    @pytest.fixture
    def atm(self):
        from gleanchwah.multi_tenant.agent_templates import AgentTemplateManager

        d = tempfile.mkdtemp()
        m = AgentTemplateManager(org_id=1, db_path=Path(d) / "templates.db")
        yield m
        m.close()
        import shutil

        shutil.rmtree(d, ignore_errors=True)

    def test_builtin_seeded(self, atm):
        builtins = atm.list_builtin()
        assert len(builtins) == 6
        names = {t["name"] for t in builtins}
        assert "supply-chain-analyst" in names
        assert "report-writer" in names
        assert "code-assistant" in names

    def test_search(self, atm):
        results = atm.search("supply", scope="builtin")
        assert len(results) >= 1
        assert results[0]["name"] == "supply-chain-analyst"

    def test_clone(self, atm):
        tpl = atm.clone("supply-chain-analyst", user_id=42)
        assert tpl is not None
        assert tpl["display_name"] == "供应链分析师"

        # Clone again (idempotent)
        tpl2 = atm.clone("supply-chain-analyst", user_id=42)
        assert tpl2 is not None

    def test_clone_nonexistent(self, atm):
        assert atm.clone("nope", 42) is None

    def test_create_custom(self, atm):
        atm.create_custom(
            creator_id=10,
            scope="org",
            name="custom-org-agent",
            display_name="自定义Agent",
            description="Org custom",
            skills=["web-search"],
            temperature=0.5,
        )
        org_tpls = atm.list_org()
        assert len(org_tpls) == 1
        assert org_tpls[0]["name"] == "custom-org-agent"

    def test_stats(self, atm):
        s = atm.stats
        assert s["builtin"] == 6
        assert s["org_custom"] == 0


# ══════════════════════════════════════════════════════════════════════
# 10.4 — Collaboration Dashboard
# ══════════════════════════════════════════════════════════════════════


class TestCollabDashboard:
    @pytest.fixture
    def dash(self):
        from gleanchwah.multi_tenant.collab_dashboard import CollaborationDashboard
        from gleanchwah.multi_tenant.shared_memory import SharedMemory
        from gleanchwah.multi_tenant.users import UserManager

        d = tempfile.mkdtemp()
        dp = Path(d)

        um = UserManager(db_path=dp / "users.db")
        um.register("a@t.com", "pass1234", "Alice", org_id=1)
        um.register("b@t.com", "pass1234", "Bob", org_id=1)

        sm = SharedMemory(org_id=1, base_dir=str(dp))
        sm.write("Entry 1", 10, "Alice")
        sm.write("Entry 2", 20, "Bob")

        cd = CollaborationDashboard(org_id=1, users=um, shared_memory=sm)
        yield cd

        um.close()
        sm.close()
        import shutil

        shutil.rmtree(d, ignore_errors=True)

    def test_get_members(self, dash):
        members = dash._get_members()
        assert len(members) == 2
        emails = {m.get("email", "") for m in members}
        assert "a@t.com" in emails

    def test_get_activity_summary(self, dash):
        summary = dash._get_activity_summary()
        assert summary["total_entries"] == 2

    def test_get_top_contributors(self, dash):
        contributors = dash._get_top_contributors()
        assert len(contributors) >= 1

    def test_get_stats(self, dash):
        stats = dash._get_stats()
        assert stats["member_count"] == 2
        assert stats["memory_entries"] == 2

    def test_get_dashboard(self, dash):
        data = dash.get_dashboard()
        assert "members" in data
        assert "top_skills" in data
        assert "top_contributors" in data
        assert "activity_summary" in data
        assert "stats" in data

    def test_no_users_no_crash(self):
        from gleanchwah.multi_tenant.collab_dashboard import CollaborationDashboard

        cd = CollaborationDashboard(org_id=1)
        data = cd.get_dashboard()
        assert data["members"] == []
        assert data["stats"]["member_count"] == 0
