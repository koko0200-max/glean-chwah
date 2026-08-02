"""JWT-based API authentication for GleanChwah desktop server.

Provides:
    - JWT access tokens (short-lived, HS256)
    - Refresh tokens (long-lived, stored in SQLite)
    - Token endpoint: POST /api/auth/login
    - Refresh endpoint: POST /api/auth/refresh
    - Role-based claims (admin / operator / viewer)

Replaces the simple shared-token model in ``desktop/server/auth.py``
with a proper stateless JWT + refresh flow.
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

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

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

# ── JWT impl (no external dependency — uses hash chain) ─────────────────────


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


class JWTManager:
    """Stateless JWT-like token manager backed by HMAC-SHA256.

    Uses HKDF to derive a signing key from a master secret.
    Tokens are base64-encoded JSON payloads with an HMAC signature.
    """

    ALGORITHM = "HS256"
    ACCESS_TTL = 3600  # 1 hour
    REFRESH_TTL = 604800  # 7 days

    def __init__(self, secret: str | None = None, data_dir: str | Path = "~/.gleanchwah") -> None:
        self.data_dir = Path(data_dir).expanduser()
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # Derive signing key
        if secret is None:
            secret_path = self.data_dir / ".jwt_secret"
            if secret_path.exists():
                secret = secret_path.read_text().strip()
            else:
                secret = secrets.token_hex(32)
                secret_path.write_text(secret)
                secret_path.chmod(0o600)
                logger.info("Generated new JWT secret at %s", secret_path)

        hkdf = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"gleanchwah-jwt-v1")
        self._signing_key = hkdf.derive(secret.encode())

        logger.debug("JWT manager initialised (alg=%s)", self.ALGORITHM)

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
        # Store hash in refresh token DB
        self._store_refresh(username, raw)
        return raw

    # ── Token verification ──────────────────────────────────────────────────

    def verify(self, token: str) -> TokenPayload | None:
        """Verify a JWT token and return payload, or None if invalid."""
        try:
            payload = self._unsign(token)
            if payload is None:
                return None
            if payload.exp < int(time.time()):
                logger.debug("Token expired: sub=%s, exp=%d", payload.sub, payload.exp)
                return None
            return payload
        except Exception as _exc:
            logger.debug("Token verification failed", exc_info=True)
            return None

    def refresh(self, refresh_token: str) -> tuple[str, str] | None:
        """Validate refresh token and return new (access, refresh) pair."""
        username = self._validate_refresh(refresh_token)
        if not username:
            return None
        # Invalidate old refresh token
        self._revoke_refresh(username, refresh_token)
        # Issue new pair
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
        import base64
        import json

        header = base64.urlsafe_b64encode(
            json.dumps({"alg": self.ALGORITHM, "typ": "JWT"}).encode()
        ).rstrip(b"=")
        body = base64.urlsafe_b64encode(json.dumps(payload.to_dict()).encode()).rstrip(b"=")
        signing_input = header + b"." + body

        import hmac

        sig = hmac.new(self._signing_key, signing_input, hashlib.sha256).digest()
        sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=")
        return (signing_input + b"." + sig_b64).decode()

    def _unsign(self, token: str) -> TokenPayload | None:
        import base64
        import hashlib
        import hmac
        import json

        try:
            raw = token.encode()
            parts = raw.split(b".")
            if len(parts) != 3:
                return None

            # Pad body for base64 decoding
            body_b64 = parts[1] + b"=" * (-len(parts[1]) % 4)

            # Verify signature
            signing_input = parts[0] + b"." + parts[1]
            expected_sig = hmac.new(self._signing_key, signing_input, hashlib.sha256).digest()
            expected_b64 = base64.urlsafe_b64encode(expected_sig).rstrip(b"=")

            if not hmac.compare_digest(parts[2], expected_b64):
                return None

            # Verify algorithm in header
            header_b64 = parts[0] + b"=" * (-len(parts[0]) % 4)
            header = json.loads(base64.urlsafe_b64decode(header_b64))
            if header.get("alg") != "HS256":
                return None

            body = json.loads(base64.urlsafe_b64decode(body_b64))
            return TokenPayload.from_dict(body)
        except Exception as _exc:
            return None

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
