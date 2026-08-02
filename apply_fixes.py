#!/usr/bin/env python3
"""Apply P0/P1 security and engineering fixes to local GleanChwah repo.

Run inside the cloned repository root:
    python apply_fixes.py

What it does:
1. Renames gleanchwah/engine/sql_gen.py -> gleanchwah/engine/sql_gen.py
2. Fixes Dockerfile version label (0.4.0 -> 0.7.0)
3. Replaces custom JWT with python-jose implementation
4. Fixes desktop/server/api.py:
   - removes hardcoded admin/admin123
   - tightens CORS from allow_origins=["*"] to env-controlled whitelist
   - makes /api/health version dynamic
5. Fixes gleanchwah/enterprise/sso.py:
   - adds Redis-backed OAuth state store with memory fallback
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path.cwd()


def ensure_repo() -> None:
    if not (REPO_ROOT / "gleanchwah" / "__init__.py").exists():
        print("ERROR: please run this script from the glean-chwah repository root.")
        sys.exit(1)


def run_git(args: list[str]) -> None:
    subprocess.run(["git", *args], cwd=REPO_ROOT, check=True)


# ── Fix 1: rename sql_gen.py path typo ───────────────────────────────────

def fix_sql_gen_path() -> None:
    wrong = REPO_ROOT / "gleanchwah" / "engine" / "sql_gen.py"
    right = REPO_ROOT / "gleanchwah" / "engine" / "sql_gen.py"
    if wrong.exists() and not right.exists():
        print("[P0] Renaming sql_gen.py -> sql_gen.py")
        run_git(["mv", str(wrong), str(right)])
    elif right.exists():
        print("[OK] sql_gen.py already at correct path")
    else:
        print("[WARN] sql_gen.py not found; skipping path rename")


# ── Fix 2: Dockerfile version label ──────────────────────────────────────

def fix_dockerfile() -> None:
    path = REPO_ROOT / "Dockerfile"
    text = path.read_text("utf-8")
    if 'org.opencontainers.image.version="0.4.0"' in text:
        print("[P1] Updating Dockerfile version label 0.4.0 -> 0.7.0")
        path.write_text(
            text.replace('org.opencontainers.image.version="0.4.0"', 'org.opencontainers.image.version="0.7.0"'),
            "utf-8",
        )
    else:
        print("[OK] Dockerfile version label already correct")


# ── Fix 3: replace custom JWT with python-jose ───────────────────────────

JWT_NEW_CONTENT = r'''"""JWT-based API authentication for GleanChwah desktop server.

Provides:
    - JWT access tokens (short-lived, HS256)
    - Refresh tokens (long-lived, stored in SQLite)
    - Token endpoint: POST /api/auth/login
    - Refresh endpoint: POST /api/auth/refresh
    - Role-based claims (admin / operator / viewer)

Uses python-jose for standard JWT encode/decode/verify.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from jose import jwt as _jwt
from jose.exceptions import ExpiredSignatureError, JWTError

logger = logging.getLogger(__name__)

# ── Roles ───────────────────────────────────────────────────────────────────

class Role:
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"

    _HIERARCHY = {ADMIN: 3, OPERATOR: 2, VIEWER: 1}

    @classmethod
    def at_least(cls, role: str, minimum: str) -> bool:
        return cls._HIERARCHY.get(role, 0) >= cls._HIERARCHY.get(minimum, 0)

ROLES = [Role.ADMIN, Role.OPERATOR, Role.VIEWER]

# ── Token payload ───────────────────────────────────────────────────────────

@dataclass
class TokenPayload:
    sub: str  # username
    role: str  # admin / operator / viewer
    exp: int  # unix timestamp
    iat: int  # issued at
    jti: str  # token id

    def to_dict(self) -> dict[str, Any]:
        return {
            "sub": self.sub,
            "role": self.role,
            "exp": self.exp,
            "iat": self.iat,
            "jti": self.jti,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> TokenPayload:
        return cls(sub=d["sub"], role=d["role"], exp=d["exp"], iat=d["iat"], jti=d["jti"])

# ── JWT Manager ─────────────────────────────────────────────────────────────

class JWTManager:
    """JWT token manager backed by HMAC-SHA256 via python-jose."""

    ALGORITHM = "HS256"
    ACCESS_TTL = 3600  # 1 hour
    REFRESH_TTL = 604800  # 7 days

    def __init__(self, secret: str | None = None, data_dir: str | Path = "~/.gleanchwah") -> None:
        self.data_dir = Path(data_dir).expanduser()
        self.data_dir.mkdir(parents=True, exist_ok=True)

        if secret is None:
            secret_path = self.data_dir / ".jwt_secret"
            if secret_path.exists():
                secret = secret_path.read_text().strip()
            else:
                secret = secrets.token_hex(32)
                secret_path.write_text(secret)
                secret_path.chmod(0o600)
                logger.debug("Generated new JWT secret at %s", secret_path)

        self._signing_key = secret
        logger.debug("JWT manager initialised (alg=%s, std=python-jose)", self.ALGORITHM)

    # ── Token creation ──────────────────────────────────────────────────────

    def create_access_token(self, username: str, role: str = Role.VIEWER) -> str:
        now = int(time.time())
        payload = TokenPayload(
            sub=username,
            role=role,
            exp=now + self.ACCESS_TTL,
            iat=now,
            jti=secrets.token_hex(8),
        )
        return self._sign(payload)

    def create_refresh_token(self, username: str) -> str:
        """Create a refresh token and store its hash in the DB."""
        raw = secrets.token_hex(32)
        self._store_refresh(username, raw)
        return raw

    # Backward-compatible aliases
    issue_access_token = create_access_token
    issue_refresh_token = create_refresh_token

    # ── Token verification ──────────────────────────────────────────────────

    def verify(self, token: str) -> TokenPayload | None:
        """Verify a JWT token and return payload, or None if invalid."""
        try:
            claims = _jwt.decode(token, self._signing_key, algorithms=[self.ALGORITHM])
            return TokenPayload.from_dict(claims)
        except ExpiredSignatureError:
            logger.debug("Token expired")
            return None
        except JWTError:
            logger.debug("Token verification failed", exc_info=True)
            return None

    def refresh(self, refresh_token: str) -> tuple[str, str] | None:
        """Validate refresh token and return new (access, refresh) pair."""
        username = self._validate_refresh(refresh_token)
        if not username:
            return None
        self._revoke_refresh(username, refresh_token)
        access = self.create_access_token(username)
        new_refresh = self.create_refresh_token(username)
        return access, new_refresh

    def logout(self, username: str) -> None:
        """Revoke all refresh tokens for a user."""
        db = self._refresh_db()
        db.execute("DELETE FROM refresh_tokens WHERE username = ?", (username,))
        db.commit()

    # ── Internal: signing ───────────────────────────────────────────────────

    def _sign(self, payload: TokenPayload) -> str:
        return _jwt.encode(payload.to_dict(), self._signing_key, algorithm=self.ALGORITHM)

    # ── Internal: refresh token DB ──────────────────────────────────────────

    def _refresh_db_path(self):
        return self.data_dir / "data" / "refresh_tokens.db"

    def _refresh_db(self):
        import sqlite3

        db_path = self._refresh_db_path()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS refresh_tokens (
                username    TEXT NOT NULL,
                token_hash  TEXT NOT NULL,
                created_at  TEXT NOT NULL DEFAULT (datetime('now')),
                expires_at  TEXT NOT NULL,
                PRIMARY KEY (username, token_hash)
            )
        """)
        conn.commit()
        return conn

    def _store_refresh(self, username: str, token: str) -> None:
        db = self._refresh_db()
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        expires = datetime.now(UTC) + timedelta(seconds=self.REFRESH_TTL)
        db.execute(
            "INSERT INTO refresh_tokens (username, token_hash, expires_at) VALUES (?, ?, ?)",
            (username, token_hash, expires.isoformat()),
        )
        db.commit()

    def _validate_refresh(self, token: str) -> str | None:
        db = self._refresh_db()
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        row = db.execute(
            "SELECT username, expires_at FROM refresh_tokens WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        if not row:
            return None
        if row["expires_at"] < datetime.now(UTC).isoformat():
            db.execute("DELETE FROM refresh_tokens WHERE token_hash = ?", (token_hash,))
            db.commit()
            return None
        return row["username"]

    def _revoke_refresh(self, username: str, token: str) -> None:
        db = self._refresh_db()
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        db.execute(
            "DELETE FROM refresh_tokens WHERE username = ? AND token_hash = ?",
            (username, token_hash),
        )
        db.commit()
'''


def fix_jwt() -> None:
    path = REPO_ROOT / "gleanchwah" / "security" / "jwt.py"
    print("[P1] Replacing custom JWT with python-jose implementation")
    path.write_text(JWT_NEW_CONTENT, "utf-8")


# ── Fix 4: api.py security (CORS + password + version) ───────────────────

def fix_api() -> None:
    path = REPO_ROOT / "desktop" / "server" / "api.py"
    text = path.read_text("utf-8")
    original = text

    # 4.1 Dynamic version import
    if "from gleanchwah import __version__ as _GC_VERSION" not in text:
        text = text.replace(
            "from gleanchwah.config import load_config",
            "from gleanchwah import __version__ as _GC_VERSION\nfrom gleanchwah.config import load_config",
        )

    # 4.2 Replace CORS allow_origins=["*"]
    old_cors = 'app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])'
    new_cors = '''# CORS: production must not allow "*". Read origins from env or default to localhost only.
_cors_origins_env = os.environ.get("GLEANCHWAH_CORS_ORIGINS", "")
if _cors_origins_env.strip():
    _cors_origins = [o.strip() for o in _cors_origins_env.split(",") if o.strip()]
else:
    _cors_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)'''
    if old_cors in text:
        text = text.replace(old_cors, new_cors)

    # 4.3 Dynamic version in health endpoint
    if '"version": "0.7.0"' in text:
        text = text.replace('"version": "0.7.0"', '"version": _GC_VERSION')

    # 4.4 Replace hardcoded admin/admin123
    old_default = '''# Default admin user (for initial setup — change after first login)
_DEFAULT_USERS = {
    "admin": {"password": "admin123", "role": Role.ADMIN},
}'''
    new_default = '''def _load_admin_password() -> str:
    """Load admin password from env, or generate and persist a random one."""
    env_pw = os.environ.get("GLEANCHWAH_ADMIN_PASSWORD")
    if env_pw:
        return env_pw
    pw_path = DATA_DIR / ".admin_password"
    if pw_path.exists():
        return pw_path.read_text().strip()
    generated = secrets.token_urlsafe(24)
    pw_path.parent.mkdir(parents=True, exist_ok=True)
    pw_path.write_text(generated)
    pw_path.chmod(0o600)
    logger.warning("Generated random admin password and saved to %s", pw_path)
    return generated


_DEFAULT_USERS = {
    "admin": {"password": _load_admin_password(), "role": Role.ADMIN},
}'''
    if old_default in text:
        text = text.replace(old_default, new_default)

    # 4.5 Remove admin123 from LoginRequest example
    if 'examples=["admin123"]' in text:
        text = text.replace('examples=["admin123"]', 'examples=[""]', 1)

    # 4.6 Update login docstring
    text = text.replace(
        "First use: login with admin / admin123, then change via config.",
        "First use: set GLEANCHWAH_ADMIN_PASSWORD or read ~/.gleanchwah/.admin_password.",
    )

    if text != original:
        print("[P0/P1] Patching desktop/server/api.py (CORS, admin password, dynamic version)")
        path.write_text(text, "utf-8")
    else:
        print("[OK] desktop/server/api.py already patched or structure differs")


# ── Fix 5: sso.py Redis-backed state store ───────────────────────────────

STATE_STORE_CLASS = r'''

class _StateStore:
    """Pluggable OAuth state store: Redis in prod, memory dict for dev/tests."""

    def __init__(self) -> None:
        self._mem: dict[str, dict[str, Any]] = {}
        self._redis = None
        redis_url = os.environ.get("GLEANCHWAH_REDIS_URL", "")
        if redis_url:
            try:
                import redis
                self._redis = redis.from_url(redis_url, decode_responses=True)
                self._redis.ping()
                logger.info("SSO state store using Redis: %s", redis_url)
            except Exception as exc:
                logger.warning("Failed to connect to Redis (%s); falling back to in-memory state", exc)
                self._redis = None
        if self._redis is None:
            logger.warning(
                "SSO state store is in-memory. Set GLEANCHWAH_REDIS_URL for multi-instance deployments."
            )

    def _key(self, state_id: str) -> str:
        return f"gleanchwah:sso:state:{state_id}"

    def set(self, state_id: str, entry: dict[str, Any]) -> None:
        if self._redis is not None:
            import json
            self._redis.setex(self._key(state_id), STATE_TTL, json.dumps(entry))
        else:
            self._mem[state_id] = entry

    def get(self, state_id: str) -> dict[str, Any] | None:
        if self._redis is not None:
            import json
            raw = self._redis.get(self._key(state_id))
            if raw is None:
                return None
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return None
        return self._mem.get(state_id)

    def pop(self, state_id: str) -> dict[str, Any] | None:
        if self._redis is not None:
            import json
            key = self._key(state_id)
            pipe = self._redis.pipeline()
            pipe.get(key)
            pipe.delete(key)
            raw, _ = pipe.execute()
            if raw is None:
                return None
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return None
        return self._mem.pop(state_id, None)


_state_store = _StateStore()
'''


def fix_sso() -> None:
    path = REPO_ROOT / "gleanchwah" / "enterprise" / "sso.py"
    text = path.read_text("utf-8")
    original = text

    # Replace in-memory dict with StateStore class
    old_decl = "# Dev: in-memory; prod: Redis\n_state_store: dict[str, dict[str, Any]] = {}\nSTATE_TTL = 600  # 10 minutes"
    new_decl = "# Dev: in-memory; prod: Redis\nSTATE_TTL = 600  # 10 minutes" + STATE_STORE_CLASS
    if old_decl in text:
        text = text.replace(old_decl, new_decl)

    # Replace set/pop calls
    text = text.replace(
        '_state_store[state_id] = {"provider": provider, "expires": time.time() + STATE_TTL}',
        '_state_store.set(state_id, {"provider": provider, "expires": time.time() + STATE_TTL})',
    )
    text = text.replace(
        "entry = _state_store.pop(state_id, None)",
        "entry = _state_store.pop(state_id)",
    )

    if text != original:
        print("[P1] Patching gleanchwah/enterprise/sso.py (Redis-backed state store)")
        path.write_text(text, "utf-8")
    else:
        print("[OK] gleanchwah/enterprise/sso.py already patched or structure differs")


# ── Verification ─────────────────────────────────────────────────────────

def verify() -> None:
    print("\n[VERIFY] Running quick checks...")
    errors = []

    # Check sql_gen path
    if not (REPO_ROOT / "gleanchwah" / "engine" / "sql_gen.py").exists():
        errors.append("sql_gen.py not at correct path")
    else:
        print("  OK: sql_gen.py path")

    # Check Dockerfile version
    df = (REPO_ROOT / "Dockerfile").read_text("utf-8")
    if 'org.opencontainers.image.version="0.7.0"' not in df:
        errors.append("Dockerfile version label not fixed")
    else:
        print("  OK: Dockerfile version label")

    # Check JWT uses python-jose
    jwt = (REPO_ROOT / "gleanchwah" / "security" / "jwt.py").read_text("utf-8")
    if "from jose import jwt" not in jwt:
        errors.append("JWT does not use python-jose")
    else:
        print("  OK: JWT uses python-jose")

    # Check api.py
    api = (REPO_ROOT / "desktop" / "server" / "api.py").read_text("utf-8")
    if "admin123" in api:
        errors.append("api.py still contains admin123")
    else:
        print("  OK: api.py admin123 removed")
    if 'allow_origins=["*"]' in api:
        errors.append("api.py CORS still allows *")
    else:
        print("  OK: api.py CORS tightened")
    if "_GC_VERSION" not in api:
        errors.append("api.py version not dynamic")
    else:
        print("  OK: api.py dynamic version")

    # Check sso.py
    sso = (REPO_ROOT / "gleanchwah" / "enterprise" / "sso.py").read_text("utf-8")
    if "class _StateStore" not in sso:
        errors.append("sso.py state store not patched")
    else:
        print("  OK: sso.py state store")

    if errors:
        print("\n[FAIL] Verification errors:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    else:
        print("\n[PASS] All P0/P1 fixes applied successfully.")
        print("\nNext steps:")
        print("  1. Review the changes: git diff")
        print("  2. Run tests: pytest gleanchwah/tests/ --tb=short")
        print("  3. Stage and commit: git add -A && git commit -m 'fix: P0/P1 security and engineering issues'")


def main() -> None:
    ensure_repo()
    fix_sql_gen_path()
    fix_dockerfile()
    fix_jwt()
    fix_api()
    fix_sso()
    verify()


if __name__ == "__main__":
    main()
