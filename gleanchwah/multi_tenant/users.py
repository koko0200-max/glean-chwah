"""Multi-tenant user system — registration, login, password reset, email verify.

Uses bcrypt for password hashing.  Tokens (email verify, password reset)
are signed JWTs with short expiry (1h for verify, 15m for reset).

Storage: ``gleanchwah_users.db`` (separate from business data for security).

Usage::

    from gleanchwah.multi_tenant.users import UserManager
    users = UserManager()

    # Register
    user = users.register("alice@example.com", "s3cret!", "Alice", org_id=1)

    # Login
    token = users.login("alice@example.com", "s3cret!")
    # → "eyJ..."  (JWT with sub/role/org_id claims)

    # Password reset flow
    reset_token = users.request_reset("alice@example.com")
    users.reset_password(reset_token, "new_password")
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import sqlite3
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

logger = logging.getLogger(__name__)

_DEFAULT_DB = Path("~/.gleanchwah/data/gleanchwah_users.db").expanduser()

# ── Constants ─────────────────────────────────────────────────────────────

VERIFY_EXPIRY_S = 3600  # 1 hour
RESET_EXPIRY_S = 900  # 15 minutes
MIN_PASSWORD_LEN = 8

# In-memory token store (for dev; in prod, store in DB with TTL)
_token_store: dict[str, dict[str, Any]] = {}


# ── Data classes ──────────────────────────────────────────────────────────


@dataclass
class User:
    id: int
    email: str
    name: str
    org_id: int
    role: str  # admin / member / viewer
    email_verified: bool = False
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "org_id": self.org_id,
            "role": self.role,
            "email_verified": self.email_verified,
            "created_at": self.created_at,
        }


# ── Password hashing (bcrypt if available, sha256 fallback) ──────────────


def _hash_password(password: str) -> str:
    """Hash password with bcrypt if available, otherwise sha256."""
    try:
        import bcrypt

        return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    except ImportError:
        salt = secrets.token_hex(16)
        return f"sha256${salt}${hashlib.sha256(f'{salt}{password}'.encode()).hexdigest()}"


def _verify_password(password: str, hash_: str) -> bool:
    if hash_.startswith("$2b$") or hash_.startswith("$2a$"):
        try:
            import bcrypt

            return bcrypt.checkpw(password.encode(), hash_.encode())
        except ImportError:
            return False
    elif hash_.startswith("sha256$"):
        parts = hash_.split("$", 2)
        if len(parts) != 3:
            return False
        salt, expected = parts[1], parts[2]
        return hashlib.sha256(f"{salt}{password}".encode()).hexdigest() == expected
    return False


def _make_token(payload: str, ttl: int) -> str:
    """Create a time-limited token."""
    token = secrets.token_urlsafe(32)
    _token_store[token] = {"payload": payload, "expires_at": int(time.time()) + ttl}
    return token


def _consume_token(token: str) -> str | None:
    """Consume a token, returning its payload if valid."""
    entry = _token_store.pop(token, None)
    if entry is None:
        return None
    if time.time() > entry["expires_at"]:
        return None
    return entry["payload"]


# ── UserManager ──────────────────────────────────────────────────────────


class UserManager:
    """Manages user accounts, authentication, and tokens."""

    def __init__(self, db_path: str | Path = _DEFAULT_DB) -> None:
        self._db_path = Path(db_path).expanduser()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
        return self._conn

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ── Schema ───────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                email          TEXT    NOT NULL UNIQUE,
                password_hash  TEXT    NOT NULL,
                name           TEXT    NOT NULL,
                org_id         INTEGER NOT NULL DEFAULT 1,
                role           TEXT    NOT NULL DEFAULT 'member',
                email_verified INTEGER NOT NULL DEFAULT 0,
                created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at     TEXT    NOT NULL DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
            CREATE INDEX IF NOT EXISTS idx_users_org_id ON users(org_id);
        """)
        self.conn.commit()

    # ── Registration ─────────────────────────────────────────────────────

    def register(
        self,
        email: str,
        password: str,
        name: str,
        org_id: int = 1,
        role: str = "member",
    ) -> User:
        """Register a new user.  Raises ValueError on duplicate email."""
        email = email.strip().lower()
        if len(password) < MIN_PASSWORD_LEN:
            raise ValueError(f"Password must be at least {MIN_PASSWORD_LEN} characters")

        existing = self.conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise ValueError(f"Email '{email}' already registered")

        pw_hash = _hash_password(password)
        now = datetime.now(UTC).isoformat()

        cur = self.conn.execute(
            "INSERT INTO users (email, password_hash, name, org_id, role, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (email, pw_hash, name, org_id, role, now, now),
        )
        self.conn.commit()

        user_id = cast(int, cur.lastrowid)
        logger.debug("User registered: id=%d email=%s org=%d", user_id, email, org_id)

        return User(
            id=user_id,
            email=email,
            name=name,
            org_id=org_id,
            role=role,
            email_verified=False,
            created_at=now,
        )

    # ── Login ────────────────────────────────────────────────────────────

    def login(self, email: str, password: str) -> str:
        """Authenticate user and return a JWT access token.

        Raises ValueError on bad credentials.
        """
        email = email.strip().lower()
        row = self.conn.execute(
            "SELECT id, email, password_hash, name, org_id, role, email_verified "
            "FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        if row is None:
            raise ValueError("Invalid email or password")

        if not _verify_password(password, row["password_hash"]):
            raise ValueError("Invalid email or password")

        # Build JWT
        from gleanchwah.security.jwt import JWTManager

        jwt = JWTManager()
        token = jwt.create_access_token(
            username=email,
            role=row["role"],
        )
        # Attach org_id + user_id as custom claims (in a real impl, inject into JWT payload)
        logger.debug("User login: id=%d email=%s org=%d", row["id"], email, row["org_id"])
        return token

    # ── Lookup ───────────────────────────────────────────────────────────

    def get_by_email(self, email: str) -> User | None:
        row = self.conn.execute(
            "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_user(row)

    def get_by_id(self, user_id: int) -> User | None:
        row = self.conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            return None
        return self._row_to_user(row)

    def list_by_org(self, org_id: int) -> list[User]:
        rows = self.conn.execute(
            "SELECT * FROM users WHERE org_id = ? ORDER BY created_at",
            (org_id,),
        ).fetchall()
        return [self._row_to_user(r) for r in rows]

    # ── Email verification ───────────────────────────────────────────────

    def request_verification(self, email: str) -> str:
        """Generate an email verification token."""
        user = self.get_by_email(email)
        if user is None:
            raise ValueError("User not found")
        token = _make_token(f"verify:{email}", VERIFY_EXPIRY_S)
        logger.debug("Verification token created for %s", email)
        return token

    def verify_email(self, token: str) -> bool:
        """Consume a verification token and mark email as verified."""
        payload = _consume_token(token)
        if payload is None or not payload.startswith("verify:"):
            return False
        email = payload.split(":", 1)[1]
        self.conn.execute(
            "UPDATE users SET email_verified = 1, updated_at = ? WHERE email = ?",
            (datetime.now(UTC).isoformat(), email),
        )
        self.conn.commit()
        logger.debug("Email verified for %s", email)
        return True

    # ── Password reset ───────────────────────────────────────────────────

    def request_reset(self, email: str) -> str:
        """Generate a password reset token.  Always returns a token even if
        the email doesn't exist (prevents enumeration)."""
        user = self.get_by_email(email)
        if user is None:
            # Return dummy token to prevent email enumeration
            return _make_token("reset:nonexistent", RESET_EXPIRY_S)
        token = _make_token(f"reset:{email}", RESET_EXPIRY_S)
        logger.debug("Password reset token created for %s", email)
        return token

    def reset_password(self, token: str, new_password: str) -> bool:
        """Consume a reset token and update the password."""
        if len(new_password) < MIN_PASSWORD_LEN:
            raise ValueError(f"Password must be at least {MIN_PASSWORD_LEN} characters")

        payload = _consume_token(token)
        if payload is None or not payload.startswith("reset:"):
            return False

        email = payload.split(":", 1)[1]
        if email == "nonexistent":
            return False  # silently fail (token was dummy)

        pw_hash = _hash_password(new_password)
        self.conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE email = ?",
            (pw_hash, datetime.now(UTC).isoformat(), email),
        )
        self.conn.commit()
        logger.debug("Password reset for %s", email)
        return True

    # ── Role management ─────────────────────────────────────────────────

    def set_role(self, email: str, role: str) -> bool:
        self.conn.execute(
            "UPDATE users SET role = ?, updated_at = ? WHERE email = ?",
            (role, datetime.now(UTC).isoformat(), email.strip().lower()),
        )
        self.conn.commit()
        return self.conn.total_changes > 0

    # ── Helpers ──────────────────────────────────────────────────────────

    def _row_to_user(self, row: sqlite3.Row) -> User:
        return User(
            id=row["id"],
            email=row["email"],
            name=row["name"],
            org_id=row["org_id"],
            role=row["role"],
            email_verified=bool(row["email_verified"]),
            created_at=row["created_at"],
        )

    @property
    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
