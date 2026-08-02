"""Phase 9 E2E — Multi-tenant architecture.

Covers:
  - 9.1 User system: register/login/password reset/email verify
  - 9.2 Organization: create/invite/join/role management
  - 9.3 Data isolation: org_scope context manager + inject_org_filter
  - 9.4 PostgreSQL: engine creation + manual migration (SQLite fallback)
  - 9.6 Rate limiting: TokenBucket + RateLimiter + middleware
"""

from __future__ import annotations

import tempfile
import threading
from pathlib import Path

import pytest

# ══════════════════════════════════════════════════════════════════════
# 9.1 — User System
# ══════════════════════════════════════════════════════════════════════


class TestUserSystem:
    @pytest.fixture
    def users(self):
        from gleanchwah.multi_tenant.users import UserManager

        d = tempfile.mkdtemp()
        mgr = UserManager(db_path=Path(d) / "users.db")
        yield mgr
        mgr.close()
        import shutil

        shutil.rmtree(d, ignore_errors=True)

    def test_register(self, users):
        user = users.register("alice@test.com", "password123", "Alice")
        assert user.id > 0
        assert user.email == "alice@test.com"
        assert user.role == "member"
        assert not user.email_verified

    def test_register_duplicate(self, users):
        users.register("alice@test.com", "password123", "Alice")
        with pytest.raises(ValueError, match="already registered"):
            users.register("alice@test.com", "password12345678", "Duplicate")

    def test_register_short_password(self, users):
        with pytest.raises(ValueError, match="Password must be at least"):
            users.register("bob@test.com", "123", "Bob")

    def test_login(self, users):
        users.register("alice@test.com", "password123", "Alice")
        token = users.login("alice@test.com", "password123")
        assert token is not None
        assert len(token) > 20

    def test_login_bad_password(self, users):
        users.register("alice@test.com", "password123", "Alice")
        with pytest.raises(ValueError, match="Invalid email or password"):
            users.login("alice@test.com", "wrong")

    def test_email_verify_flow(self, users):
        users.register("alice@test.com", "password123", "Alice")
        token = users.request_verification("alice@test.com")
        assert len(token) > 10

        result = users.verify_email(token)
        assert result is True

        user = users.get_by_email("alice@test.com")
        assert user is not None
        assert user.email_verified is True

    def test_password_reset_flow(self, users):
        users.register("alice@test.com", "password123", "Alice")
        # Old password works
        users.login("alice@test.com", "password123")

        # Request reset
        reset_token = users.request_reset("alice@test.com")
        assert len(reset_token) > 10

        # Reset
        ok = users.reset_password(reset_token, "new_password_456")
        assert ok is True

        # New password works, old fails
        users.login("alice@test.com", "new_password_456")
        with pytest.raises(ValueError):
            users.login("alice@test.com", "password123")

    def test_list_by_org(self, users):
        users.register("a@t.com", "pw12345678", "A", org_id=1)
        users.register("b@t.com", "pw12345678", "B", org_id=1)
        users.register("c@t.com", "pw12345678", "C", org_id=2)

        org1 = users.list_by_org(1)
        assert len(org1) == 2
        org2 = users.list_by_org(2)
        assert len(org2) == 1

    def test_set_role(self, users):
        users.register("alice@test.com", "password123", "Alice")
        users.set_role("alice@test.com", "admin")
        user = users.get_by_email("alice@test.com")
        assert user.role == "admin"

    def test_reset_nonexistent_user(self, users):
        # Should not crash, returns token but reset fails silently
        token = users.request_reset("no@one.com")
        ok = users.reset_password(token, "newpass123")
        assert ok is False

    def test_verify_bad_token(self, users):
        users.register("alice@test.com", "password123", "Alice")
        result = users.verify_email("bogus-token")
        assert result is False


# ══════════════════════════════════════════════════════════════════════
# 9.2 — Organization
# ══════════════════════════════════════════════════════════════════════


class TestOrganization:
    @pytest.fixture
    def orgs(self):
        from gleanchwah.multi_tenant.orgs import OrgManager

        d = tempfile.mkdtemp()
        mgr = OrgManager(db_path=Path(d) / "orgs.db")
        yield mgr
        mgr.close()
        import shutil

        shutil.rmtree(d, ignore_errors=True)

    def test_default_org_exists(self, orgs):
        default = orgs.get(1)
        assert default is not None
        assert default.slug == "default"

    def test_create_org(self, orgs):
        org = orgs.create("测试公司", "test-company")
        assert org.id > 1
        assert org.slug == "test-company"

        fetched = orgs.get(org.id)
        assert fetched.name == "测试公司"

    def test_list_orgs(self, orgs):
        orgs.create("A公司")
        orgs.create("B公司")
        all_orgs = orgs.list_all()
        # includes default + 2 new
        assert len(all_orgs) >= 3

    def test_add_and_remove_member(self, orgs):
        from gleanchwah.multi_tenant.users import UserManager

        d = tempfile.mkdtemp()
        users = UserManager(db_path=Path(d) / "users.db")
        user = users.register("alice@test.com", "password123", "Alice")

        orgs.add_member(1, user.id, "admin")
        assert orgs.is_member(1, user.id)
        assert orgs.get_user_role(1, user.id) == "admin"

        members = orgs.get_members(1)
        assert any(m["user_id"] == user.id for m in members)

        orgs.remove_member(1, user.id)
        assert not orgs.is_member(1, user.id)

        users.close()
        import shutil

        shutil.rmtree(d, ignore_errors=True)

    def test_invite_flow(self, orgs):
        from gleanchwah.multi_tenant.users import UserManager

        d = tempfile.mkdtemp()
        users = UserManager(db_path=Path(d) / "users.db")
        user = users.register("bob@test.com", "password123", "Bob")

        token = orgs.create_invite(1, "bob@test.com", "member")
        assert len(token) > 10

        ok = orgs.accept_invite(token, user.id)
        assert ok is True
        assert orgs.is_member(1, user.id)

        # Bad token fails
        assert orgs.accept_invite("bad-token", user.id) is False

        users.close()
        import shutil

        shutil.rmtree(d, ignore_errors=True)


# ══════════════════════════════════════════════════════════════════════
# 9.3 — Data Isolation
# ══════════════════════════════════════════════════════════════════════


class TestDataIsolation:
    def test_org_scope_context_manager(self):
        from gleanchwah.multi_tenant.isolation import OrgScope, get_current_org

        assert get_current_org() is None

        with OrgScope(42):
            assert get_current_org() == 42

        assert get_current_org() is None

    def test_set_clear_org(self):
        from gleanchwah.multi_tenant.isolation import clear_org, get_current_org, set_org

        set_org(99)
        assert get_current_org() == 99
        clear_org()
        assert get_current_org() is None

    def test_inject_org_filter_select(self):
        from gleanchwah.multi_tenant.isolation import inject_org_filter

        sql, params = inject_org_filter(
            "SELECT * FROM shortages",
            org_id=7,
        )
        assert "WHERE org_id = ?" in sql
        assert params == (7,)

    def test_inject_org_filter_with_existing_where(self):
        from gleanchwah.multi_tenant.isolation import inject_org_filter

        sql, params = inject_org_filter(
            "SELECT * FROM shortages WHERE base_id = ?",
            params=(1,),
            org_id=7,
        )
        assert "AND org_id = ?" in sql
        assert params == (1, 7)

    def test_inject_skip_non_select(self):
        from gleanchwah.multi_tenant.isolation import inject_org_filter

        sql, params = inject_org_filter("INSERT INTO bases VALUES (1)", org_id=7)
        assert "INSERT" in sql
        assert "org_id" not in sql.lower()

    def test_inject_skip_already_filtered(self):
        from gleanchwah.multi_tenant.isolation import inject_org_filter

        sql, params = inject_org_filter(
            "SELECT * FROM bases WHERE ORG_ID = 5",
            org_id=7,
        )
        assert params == ()  # untouched

    def test_require_org_default(self):
        from gleanchwah.multi_tenant.isolation import require_org

        # Without request context, returns default org 1
        org = require_org()
        assert org == 1


# ══════════════════════════════════════════════════════════════════════
# 9.4 — DB/PostgreSQL
# ══════════════════════════════════════════════════════════════════════


class TestDatabase:
    def test_get_database_url_default(self):
        from gleanchwah.multi_tenant.db import get_database_url

        url = get_database_url()
        assert "sqlite" in url or "postgresql" in url
        assert len(url) > 10

    def test_engine_creation_sqlite(self):
        import tempfile

        from gleanchwah.multi_tenant.db import create_engine_from_url

        d = tempfile.mkdtemp()
        try:
            engine = create_engine_from_url(f"sqlite:///{d}/test.db")
            assert engine is not None
            # Verify it works
            with engine.connect() as conn:
                conn.execute(__import__("sqlalchemy").text("SELECT 1"))
            engine.dispose()
        except ImportError:
            pytest.skip("SQLAlchemy not installed")
        finally:
            import shutil

            shutil.rmtree(d, ignore_errors=True)

    def test_manual_migration_works(self):
        import tempfile

        from gleanchwah.multi_tenant.db import _manual_migrate

        d = tempfile.mkdtemp()
        try:
            from sqlalchemy import create_engine

            engine = create_engine(f"sqlite:///{d}/test.db")
            _manual_migrate(engine)
            from sqlalchemy import inspect

            inspector = inspect(engine)
            assert inspector.has_table("orgs")
            assert inspector.has_table("users")
            engine.dispose()
        except ImportError:
            pytest.skip("SQLAlchemy not installed")
        finally:
            import shutil

            shutil.rmtree(d, ignore_errors=True)


# ══════════════════════════════════════════════════════════════════════
# 9.6 — Rate Limiting
# ══════════════════════════════════════════════════════════════════════


class TestRateLimiting:
    def test_token_bucket_allows_and_limits(self):
        from gleanchwah.multi_tenant.rate_limit import TokenBucket

        bucket = TokenBucket(rate=100, capacity=100)

        # First 100 should pass
        for _ in range(100):
            assert bucket.consume() is True

        # 101st should be rejected
        assert bucket.consume() is False

    def test_rate_limiter_per_key(self):
        from gleanchwah.multi_tenant.rate_limit import RateLimiter

        # Use very low rate so burst doesn't interfere
        limiter = RateLimiter(default_rate=3, default_period=1, burst_multiplier=1.0)

        for _ in range(3):
            assert limiter.check("user:alice") is True
        assert limiter.check("user:alice") is False

        # User B gets full quota
        assert limiter.check("user:bob") is True

    def test_rate_limiter_remaining(self):
        from gleanchwah.multi_tenant.rate_limit import RateLimiter

        limiter = RateLimiter(default_rate=100, default_period=60)
        assert limiter.remaining("test") >= 180  # capacity = rate * 2 burst

        limiter.check("test")
        assert limiter.remaining("test") < limiter._capacity

    def test_rate_limiter_reset(self):
        from gleanchwah.multi_tenant.rate_limit import RateLimiter

        limiter = RateLimiter(default_rate=3, default_period=1, burst_multiplier=1.0)
        for _ in range(3):
            limiter.check("test")
        assert limiter.check("test") is False

        limiter.reset("test")
        assert limiter.check("test") is True

    def test_custom_rate_per_key(self):
        from gleanchwah.multi_tenant.rate_limit import RateLimiter

        limiter = RateLimiter(default_rate=100, default_period=60)
        limiter.configure("vip:user", rate=1000, period=60)

        # VIP gets 1000
        for _ in range(500):
            assert limiter.check("vip:user") is True

    def test_concurrent_access(self):
        from gleanchwah.multi_tenant.rate_limit import RateLimiter

        limiter = RateLimiter(default_rate=1000, default_period=1)
        errors = []

        def hammer():
            try:
                for _ in range(100):
                    limiter.check("concurrent")
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=hammer) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0, f"Concurrent errors: {errors}"
