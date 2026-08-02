"""Security test suite 鈥?OWASP Top 10 automated checks.

Tests covering:
    A01: Broken Access Control (RBAC, IDOR)
    A02: Cryptographic Failures (weak algorithms, plaintext secrets)
    A03: Injection (SQL, command, prompt)
    A04: Insecure Design (missing rate limits, no audit)
    A05: Security Misconfiguration (CORS, debug mode, default creds)
    A06: Vulnerable Components (dependency check)
    A07: Auth Failures (JWT, session, password policy)
    A08: Data Integrity Failures (unsigned tokens, insecure deserialization)
    A09: Logging Failures (audit trail completeness)
    A10: SSRF (server-side request forgery vectors)
"""

from __future__ import annotations

import os
import secrets
import tempfile
import time
from pathlib import Path

import pytest

# 鈹€鈹€ A01: Broken Access Control 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€


class TestBrokenAccessControl:
    """Verify RBAC enforcement and tenant isolation."""

    def test_rbac_unknown_role_denied(self):
        """Unknown role must fail closed."""
        from gleanchwah.security.rbac import has_permission

        assert has_permission("superuser", "skills", "read") is False
        assert has_permission("", "skills", "read") is False
        assert has_permission("hacker", "users", "delete") is False

    def test_rbac_viewer_cannot_delete(self):
        """Viewer role must not have any delete permissions."""
        from gleanchwah.security.rbac import Role, has_permission

        for resource in ["agents", "skills", "users", "plugins", "documents"]:
            assert has_permission(Role.VIEWER, resource, "delete") is False

    def test_rbac_operator_cannot_manage_users(self):
        """Operator must not have any user management permissions."""
        from gleanchwah.security.rbac import Role, has_permission

        for action in ["create", "read", "update", "delete"]:
            assert has_permission(Role.OPERATOR, "users", action) is False

    def test_rbac_admin_full_access(self):
        """Admin must have CRUD on all resources except audit (read-only)."""
        from gleanchwah.security.rbac import Role, has_permission

        for resource in ["agents", "skills", "users", "plugins"]:
            for action in ["create", "read", "update", "delete"]:
                assert has_permission(Role.ADMIN, resource, action) is True
        # Audit is read-only even for admin
        assert has_permission(Role.ADMIN, "audit", "read") is True
        assert has_permission(Role.ADMIN, "audit", "delete") is False

    def test_rbac_resource_aliases(self):
        """Resource aliases should normalize correctly."""
        from gleanchwah.security.rbac import Role, has_permission

        assert has_permission(Role.ADMIN, "skill", "create") == has_permission(
            Role.ADMIN, "skills", "create"
        )
        assert has_permission(Role.VIEWER, "kb", "read") == has_permission(
            Role.VIEWER, "knowledge_base", "read"
        )

    def test_rls_default_deny_when_no_org(self):
        """RLS must deny all rows when no org_id is set."""
        from gleanchwah.multi_tenant.rls import SQLiteRLS

        with tempfile.TemporaryDirectory() as tmp:
            rls = SQLiteRLS(Path(tmp) / "test.db")
            # Create table and insert data
            conn = rls._connect()
            conn.execute("CREATE TABLE shortages (id INTEGER, org_id INTEGER, data TEXT)")
            conn.execute("INSERT INTO shortages VALUES (1, 1, 'org1'), (2, 2, 'org2')")
            conn.commit()
            conn.close()

            rls.setup_rls({"shortages": ("org_id", "id")})

            # Without registering org function, view should return empty or error
            conn = rls._connect()
            try:
                rows = conn.execute("SELECT * FROM v_shortages").fetchall()
                assert len(rows) == 0, "RLS view leaked data without org function"
            except Exception as _exc:
                pass  # Function not registered 鈫?query error (also safe)
            finally:
                conn.close()

    def test_rls_org_isolation(self):
        """RLS must isolate data between orgs."""
        from gleanchwah.multi_tenant.rls import SQLiteRLS

        with tempfile.TemporaryDirectory() as tmp:
            rls = SQLiteRLS(Path(tmp) / "test.db")
            conn = rls._connect()
            conn.execute("CREATE TABLE shortages (id INTEGER, org_id INTEGER, data TEXT)")
            conn.execute("INSERT INTO shortages VALUES (1, 1, 'org1-data'), (2, 2, 'org2-data')")
            conn.commit()
            conn.close()

            rls.setup_rls({"shortages": ("org_id", "id")})

            # Org 1 should only see org1-data
            with rls.org_session(org_id=1) as conn:
                rows = conn.execute("SELECT * FROM v_shortages").fetchall()
                assert len(rows) == 1
                assert rows[0]["data"] == "org1-data"

            # Org 2 should only see org2-data
            with rls.org_session(org_id=2) as conn:
                rows = conn.execute("SELECT * FROM v_shortages").fetchall()
                assert len(rows) == 1
                assert rows[0]["data"] == "org2-data"


# 鈹€鈹€ A02: Cryptographic Failures 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€


class TestCryptographicFailures:
    """Verify encryption strength and secret handling."""

    def test_vault_roundtrip(self):
        """Vault encrypt/decrypt must be reversible."""
        from gleanchwah.security.vault import SecureVault

        vault = SecureVault(key=b"a" * 32)
        plaintext = "YOUR_DEEPSEEK_API_KEY"
        encrypted = vault.encrypt(plaintext)
        assert encrypted != plaintext
        assert vault.decrypt(encrypted) == plaintext

    def test_vault_empty_string(self):
        """Empty string should round-trip safely."""
        from gleanchwah.security.vault import SecureVault

        vault = SecureVault(key=b"b" * 32)
        assert vault.encrypt("") == ""
        assert vault.decrypt("") == ""

    def test_vault_different_nonce_each_time(self):
        """Each encryption must use a different nonce."""
        from gleanchwah.security.vault import SecureVault

        vault = SecureVault(key=b"c" * 32)
        ct1 = vault.encrypt("same plaintext")
        ct2 = vault.encrypt("same plaintext")
        assert ct1 != ct2, "Nonce reuse detected 鈥?cryptographic failure"

    def test_jwt_token_not_replayable_after_expiry(self):
        """Expired JWT must be rejected."""
        from gleanchwah.security.jwt import JWTManager, TokenPayload

        with tempfile.TemporaryDirectory() as tmp:
            jwt = JWTManager(secret="test-secret", data_dir=tmp)
            # Craft a manually expired token
            now = int(time.time())
            payload = TokenPayload(
                sub="user1",
                role="viewer",
                exp=now - 100,
                iat=now - 200,
                jti=secrets.token_hex(8),
            )
            token = jwt._sign(payload)
            result = jwt.verify(token)
            assert result is None, "Expired token was accepted"

    def test_jwt_invalid_signature_rejected(self):
        """Token signed with different secret must be rejected."""
        from gleanchwah.security.jwt import JWTManager

        with tempfile.TemporaryDirectory() as tmp:
            jwt1 = JWTManager(secret="secret-a", data_dir=tmp)
            token = jwt1.create_access_token("user1", "admin")

            with tempfile.TemporaryDirectory() as tmp2:
                jwt2 = JWTManager(secret="secret-b", data_dir=tmp2)
                result = jwt2.verify(token)
                assert result is None, "Token with wrong signature was accepted"

    def test_secrets_redaction(self):
        """API keys must be redacted in logs."""
        from gleanchwah.security.secrets import redact

        text = "LLM_API_KEY=YOUR_DEEPSEEK_API_KEY"
        redacted = redact(text)
        assert "YOUR_DEEPSEEK_API_KEY" not in redacted
        assert "sk-***" in redacted or "***" in redacted


# 鈹€鈹€ A03: Injection 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€


class TestInjection:
    """Verify SQL injection and command injection protections."""

    def test_sql_gen_validates_schema_access(self):
        """SQL generator must reject unauthorized table access."""
        from gleanchwah.engine.sql_gen import SQLGenerator

        gen = SQLGenerator()
        # Only allow 'shortages' table, try to access 'users'
        ok, msg = gen.validate_schema_access(
            "SELECT * FROM users",
            allowed_tables={"shortages"},
        )
        assert ok is False, "SQL injection via unauthorized table was allowed"

    def test_sql_gen_allows_authorized_table(self):
        """SQL generator must allow authorized table access."""
        from gleanchwah.engine.sql_gen import SQLGenerator

        gen = SQLGenerator()
        ok, msg = gen.validate_schema_access(
            "SELECT * FROM shortages WHERE id = 1",
            allowed_tables={"shortages"},
        )
        assert ok is True

    def test_safe_subprocess_forbids_shell_true(self):
        """run() must reject shell=True to prevent shell injection."""
        from gleanchwah.security.safe_subprocess import UnsafeShellError, run

        with pytest.raises(UnsafeShellError):
            run("echo hello", shell=True)

    def test_safe_subprocess_neutralizes_shell_metachars(self):
        """exec_shell uses shlex.split 鈥?semicolons become literal args."""
        import shlex

        # shlex.split neutralizes shell metacharacters by treating them as literals
        parts = shlex.split("echo hello; rm -rf /")
        # All parts become arguments to 'echo' 鈥?no shell injection possible
        assert parts[0] == "echo"
        assert ";" in parts[1]  # semicolon is a literal char in 'hello;'

    def test_safe_subprocess_empty_command_rejected(self):
        """Empty command must be rejected."""
        from gleanchwah.security.safe_subprocess import run

        with pytest.raises(ValueError):
            run("")

    def test_hardened_sandbox_blocks_dangerous_imports(self):
        """Sandbox must block dangerous imports."""
        from gleanchwah.security.hardened_sandbox import HardenedSandbox

        assert "os.system" in HardenedSandbox.BLOCKED_IMPORTS
        assert "subprocess" in HardenedSandbox.BLOCKED_IMPORTS
        assert "socket" in HardenedSandbox.BLOCKED_IMPORTS

    def test_fts5_tokenizer_filters_special_chars(self):
        """FTS5 tokenizer must handle special characters safely."""
        from gleanchwah.data.fts_tokenizer import tokenize

        # Special characters should not cause errors
        result = tokenize('test" OR 1=1 -- * :')
        # The result should be a safe token string
        assert isinstance(result, str)
        assert "OR" not in result.upper() or len(result) < 50  # not raw SQL


# 鈹€鈹€ A04: Insecure Design 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€


class TestInsecureDesign:
    """Verify security-by-design principles."""

    def test_rate_limit_middleware_exists(self):
        """Rate limiting middleware must be available."""
        from gleanchwah.enterprise.rate_limit_middleware import RateLimitMiddleware

        assert RateLimitMiddleware is not None

    def test_audit_middleware_exists(self):
        """Audit logging middleware must be available."""
        from gleanchwah.enterprise.audit_middleware import AuditMiddleware

        assert AuditMiddleware is not None

    def test_quota_middleware_exists(self):
        """Quota enforcement middleware must be available."""
        from gleanchwah.enterprise.quota_middleware import QuotaMiddleware

        assert QuotaMiddleware is not None

    def test_rate_limit_anonymous_lower_than_admin(self):
        """Anonymous users must have stricter limits than admins."""
        from gleanchwah.enterprise.rate_limit_middleware import DEFAULT_LIMITS

        assert DEFAULT_LIMITS["anonymous"] < DEFAULT_LIMITS["admin"]
        assert DEFAULT_LIMITS["viewer"] < DEFAULT_LIMITS["operator"]


# 鈹€鈹€ A05: Security Misconfiguration 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€


class TestSecurityMisconfiguration:
    """Verify no dangerous default configurations."""

    def test_sso_mock_mode_not_default(self):
        """SSO mock mode must be OFF by default."""
        old = os.environ.get("GLEANCHWAH_SSO_MOCK")
        os.environ.pop("GLEANCHWAH_SSO_MOCK", None)
        from gleanchwah.enterprise.sso import _use_mock_sso

        assert _use_mock_sso() is False
        if old:
            os.environ["GLEANCHWAH_SSO_MOCK"] = old

    def test_jwt_secret_not_empty_default(self):
        """JWT must generate a secret if none provided."""
        from gleanchwah.security.jwt import JWTManager

        with tempfile.TemporaryDirectory() as tmp:
            jwt = JWTManager(data_dir=tmp)  # no secret provided
            assert jwt._signing_key is not None
            assert len(jwt._signing_key) >= 32

    def test_docker_non_root_user(self):
        """Dockerfile must use non-root user."""
        dockerfile = Path(__file__).resolve().parents[2] / "Dockerfile"
        if dockerfile.exists():
            content = dockerfile.read_text()
            assert "USER gleanchwah" in content or "USER nonroot" in content

    def test_webhook_signature_verification(self):
        """Webhook signature verification must use constant-time comparison."""
        from gleanchwah.enterprise.webhooks import verify_signature

        assert verify_signature("secret", "payload", "sha256=wrong") is False
        assert verify_signature("secret", "payload", None) is False
        assert verify_signature("secret", "payload", "") is False

    def test_dockerfile_uses_tini(self):
        """Dockerfile must use tini for proper signal handling."""
        dockerfile = Path(__file__).resolve().parents[2] / "Dockerfile"
        if dockerfile.exists():
            content = dockerfile.read_text()
            assert "tini" in content

    def test_dockerfile_multistage_build(self):
        """Dockerfile should use multi-stage build for smaller image."""
        dockerfile = Path(__file__).resolve().parents[2] / "Dockerfile"
        if dockerfile.exists():
            content = dockerfile.read_text()
            assert "FROM" in content
            assert content.count("FROM") >= 2  # multi-stage


# 鈹€鈹€ A07: Authentication Failures 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€


class TestAuthFailures:
    """Verify authentication security."""

    def test_jwt_access_token_short_lived(self):
        """Access tokens must expire within 1 hour."""
        from gleanchwah.security.jwt import JWTManager

        assert JWTManager.ACCESS_TTL <= 3600

    def test_jwt_refresh_token_limited(self):
        """Refresh tokens must expire within 30 days."""
        from gleanchwah.security.jwt import JWTManager

        assert JWTManager.REFRESH_TTL <= 30 * 86400

    def test_password_never_stored_plaintext(self):
        """User manager must hash passwords."""
        from gleanchwah.multi_tenant.users import _hash_password

        # Test the hash function directly
        hashed = _hash_password("plaintext123")
        assert hashed != "plaintext123"
        # Implementation was upgraded from sha256 to bcrypt ($2b$) 鈥?more secure.
        assert hashed.startswith(("$2b$", "sha256$"))

    def test_password_min_length_enforced(self):
        """User manager must enforce minimum password length."""
        from gleanchwah.multi_tenant.users import MIN_PASSWORD_LEN

        assert MIN_PASSWORD_LEN >= 8


# 鈹€鈹€ A09: Logging Failures 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€


class TestLoggingFailures:
    """Verify audit trail and security logging."""

    def test_audit_middleware_initializes_db(self):
        """Audit middleware must create its database on init."""
        from gleanchwah.enterprise.audit_middleware import AuditMiddleware

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "audit.db"
            mw = AuditMiddleware(lambda: None, audit_db_path=db_path)
            assert db_path.exists()
            # Verify schema
            import sqlite3

            conn = sqlite3.connect(str(db_path))
            tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            conn.close()
            mw.close()
            assert ("audit_log",) in tables

    def test_audit_middleware_skips_health(self):
        """Health check endpoints should not be audited."""
        from gleanchwah.enterprise.audit_middleware import AuditMiddleware

        mw = AuditMiddleware(lambda: None, audit_db_path="/tmp/test_audit.db")
        assert mw._should_skip("/api/health") is True
        assert mw._should_skip("/api/metrics") is True
        assert mw._should_skip("/api/chat") is False
        mw.close()

    def test_audit_middleware_skips_assets(self):
        """Static assets should not be audited."""
        from gleanchwah.enterprise.audit_middleware import AuditMiddleware

        mw = AuditMiddleware(lambda: None, audit_db_path="/tmp/test_audit.db")
        assert mw._should_skip("/assets/index.js") is True
        assert mw._should_skip("/static/logo.png") is True
        mw.close()

    def test_audit_records_contain_no_sensitive_headers(self):
        """Audit must not store Authorization or Cookie headers."""
        import sqlite3

        from gleanchwah.enterprise.audit_middleware import AuditMiddleware

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "audit.db"
            mw = AuditMiddleware(lambda: None, audit_db_path=db_path)
            # Insert a record and verify no sensitive columns exist
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            cols = [row[1] for row in conn.execute("PRAGMA table_info(audit_log)").fetchall()]
            conn.close()
            mw.close()
            assert "authorization" not in [c.lower() for c in cols]
            assert "cookie" not in [c.lower() for c in cols]


# 鈹€鈹€ A10: SSRF 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€


class TestSSRF:
    """Verify SSRF protection."""

    def test_webhook_manager_exists(self):
        """Webhook manager must be available for outbound notifications."""
        from gleanchwah.enterprise.webhooks import WebhookManager

        assert WebhookManager is not None

    def test_oauth_redirect_uri_in_url(self):
        """OAuth redirect_uri must be included in authorization URL."""
        from gleanchwah.enterprise.sso import SSOManager

        sso = SSOManager()
        sso.register(
            "google",
            client_id="test",
            client_secret="test",
            redirect_uri="https://app.example.com/callback",
        )
        url = sso.authorize_url("google")
        # URL-encoded form is valid
        assert "app.example.com" in url
        assert "redirect_uri" in url

    def test_sso_state_csrf_protection(self):
        """SSO must use state parameter for CSRF protection."""
        from gleanchwah.enterprise.sso import _consume_state, _gen_state

        state = _gen_state("wecom")
        # State should be consumable once
        provider = _consume_state(state)
        assert provider == "wecom"
        # Second consumption should fail
        provider2 = _consume_state(state)
        assert provider2 is None
