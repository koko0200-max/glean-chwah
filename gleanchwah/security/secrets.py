"""Secret resolution — prefer environment / secret store over plaintext (§5.7).

Centralises the rule the roadmap demands: never rely on a secret persisted
in cleartext ``config.json`` when an environment variable or a dedicated
secret store is available.  ``resolve_secret`` prefers env → vault →
plaintext, and *warns* whenever it falls back to plaintext.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


def redact(secret: str | None, visible: int = 4) -> str:
    """Mask all but the last *visible* chars of a secret for safe logging."""
    if not secret:
        return "<empty>"
    if len(secret) <= visible:
        return "*" * len(secret)
    return "*" * (len(secret) - visible) + secret[-visible:]


@dataclass
class SecretResolution:
    """Result of resolving a secret."""

    value: str | None
    source: str  # "env" | "vault" | "plaintext" | "missing"
    used_plaintext: bool = False


def resolve_secret(
    name: str,
    *,
    env_var: str | None = None,
    vault_value: str | None = None,
    plaintext: str | None = None,
    required: bool = False,
) -> SecretResolution:
    """Resolve a secret, preferring env > vault > plaintext.

    Args:
        name: Logical secret name (for logs/warnings).
        env_var: Environment variable to read first.
        vault_value: Value from a dedicated secret store (2nd priority).
        plaintext: Fallback value (e.g. from ``config.json``) — unsafe.
        required: If True, log an error when the secret is ultimately missing.

    Returns:
        A :class:`SecretResolution` describing the value and where it came from.
    """
    if env_var:
        val = os.environ.get(env_var)
        if val:
            return SecretResolution(value=val, source="env")
    if vault_value:
        return SecretResolution(value=vault_value, source="vault")
    if plaintext:
        logger.warning(
            "Secret %r resolved from plaintext config — prefer the %s env var",
            name,
            env_var,
        )
        return SecretResolution(value=plaintext, source="plaintext", used_plaintext=True)
    if required:
        logger.error("Required secret %r is missing", name)
    return SecretResolution(value=None, source="missing")


class SecretVault:
    """In-memory secret store, with **encrypted** persistence at rest (§5.7).

    Secrets on disk are sealed with :class:`SecureVault` (machine-local key,
    AES-256-GCM-equivalent authenticated encryption).  A legacy plaintext file
    is still readable for backward compatibility, but a warning is emitted and
    the next ``save()`` rewrites it encrypted.
    """

    def __init__(
        self,
        store: dict[str, str] | None = None,
        *,
        vault_key: bytes | str | None = None,
    ) -> None:
        self._store = dict(store or {})
        self._vault_key = vault_key

    # ── Persistence (encrypted at rest) ────────────────────────────────────

    def save(self, path: str | os.PathLike[str]) -> Path:
        """Encrypt the store to *path* (0600). Returns the path written."""
        import json
        from pathlib import Path

        from gleanchwah.security.vault import SecureVault

        p = Path(path).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(self._store, ensure_ascii=False)
        vault = SecureVault(key=self._vault_key)
        token = vault.encrypt(raw)
        p.write_text(token, encoding="utf-8")
        try:
            os.chmod(p, 0o600)
        except OSError:
            logger.warning("Could not chmod secret vault %s to 0600", p)
        return p

    @classmethod
    def from_file(
        cls,
        path: str | os.PathLike[str],
        *,
        vault_key: bytes | str | None = None,
    ) -> SecretVault:
        import json
        from pathlib import Path

        from gleanchwah.security.vault import SecureVault

        p = Path(path).expanduser()
        if not p.is_file():
            return cls({}, vault_key=vault_key)
        text = p.read_text("utf-8")

        vault = SecureVault(key=vault_key)
        if vault.is_encrypted(text):
            try:
                data = json.loads(vault.decrypt(text))
                if isinstance(data, dict):
                    return cls({k: str(v) for k, v in data.items()}, vault_key=vault_key)
            except Exception as _exc:
                logger.warning("Failed to decrypt secret vault %s", p)
                return cls({}, vault_key=vault_key)

        # Legacy plaintext fallback (will be migrated to encryption on next save).
        try:
            mode = p.stat().st_mode & 0o777
            if mode & 0o077:
                logger.warning(
                    "Secret vault %s is group/world readable (mode %o) — tightening to 0600",
                    p,
                    mode,
                )
                try:
                    os.chmod(p, 0o600)
                except OSError:
                    logger.warning("Could not chmod secret vault %s to 0600", p)
        except OSError:
            pass
        try:
            data = json.loads(text)
        except Exception as _exc:
            logger.warning("Failed to load secret vault %s", p)
            return cls({}, vault_key=vault_key)
        if not isinstance(data, dict):
            return cls({}, vault_key=vault_key)
        logger.warning("Secret vault %s stored in CLEARTEXT — call .save() to encrypt at rest", p)
        return cls({k: str(v) for k, v in data.items()}, vault_key=vault_key)

    def resolve(
        self,
        name: str,
        *,
        env_var: str | None = None,
        plaintext: str | None = None,
        required: bool = False,
    ) -> SecretResolution:
        return resolve_secret(
            name,
            env_var=env_var,
            vault_value=self._store.get(name),
            plaintext=plaintext,
            required=required,
        )
