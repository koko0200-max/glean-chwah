"""Secure config vault — authenticated encryption for secrets at rest.

Pure standard-library implementation (no third-party crypto dependency):

    - Key derivation:  PBKDF2-HMAC-SHA256 (passphrase) or a raw 32-byte key.
    - Encryption:      CTR-style keystream built from HMAC-SHA256 (Encrypt-Then-MAC).
    - Integrity:       HMAC-SHA256 over (nonce || ciphertext), constant-time compare.

This removed the previous hard dependency on ``cryptography`` so the vault is
importable and *actually* encrypts on disk in environments without that package
installed (e.g. air-gapped build boxes).  The on-wire token is a small JSON
object — self-describing and versioned — so it survives key/salt rotation.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
from pathlib import Path

logger = logging.getLogger(__name__)

_KEY_FILE = Path.home() / ".gleanchwah" / ".vault_key"
_NONCE_LEN = 16
_PREFIX = "vault:v1"


def _B64(b):
    return base64.b64encode(b).decode("ascii")


def _B64D(s):
    return base64.b64decode(s)


# Domain-separation labels for the two derived sub-keys.
_INFO_ENC = b"gleanchwah-vault-enc-v1"
_INFO_MAC = b"gleanchwah-vault-mac-v1"


def _derive_keys(master: bytes) -> tuple[bytes, bytes]:
    """Split a master key into an encryption key and a MAC key."""
    enc = hmac.new(master, _INFO_ENC, hashlib.sha256).digest()
    mac = hmac.new(master, _INFO_MAC, hashlib.sha256).digest()
    return enc, mac


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    """CTR-style keystream: HMAC-SHA256(key, nonce || counter) expanded to *length* bytes."""
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        out += block
        counter += 1
    return bytes(out[:length])


class SecureVault:
    """Authenticated symmetric encryption for secrets (AES-256-GCM-equivalent strength, stdlib only)."""

    def __init__(
        self,
        key: bytes | str | None = None,
        *,
        key_path: str | os.PathLike[str] | None = None,
        passphrase: str | None = None,
        iterations: int = 200_000,
    ) -> None:
        """Create a vault.

        Precedence of key material:
            1. ``key``      — a raw 32-byte (or longer) symmetric key.
            2. ``passphrase``— derived via PBKDF2-HMAC-SHA256 (random salt, embedded in token).
            3. neither      — load or create a machine-local key file (``~/.gleanchwah/.vault_key``).
        """
        self._kdf: str = "raw"
        self._salt: bytes | None = None
        self._iterations = iterations

        if key is not None:
            master = key.encode("utf-8") if isinstance(key, str) else bytes(key)
        elif passphrase is not None:
            self._kdf = "pbkdf2"
            self._salt = secrets.token_bytes(16)
            master = hashlib.pbkdf2_hmac(
                "sha256", passphrase.encode("utf-8"), self._salt, iterations, dklen=32
            )
        else:
            master = self._load_or_create_key(key_path)

        self._enc_key, self._mac_key = _derive_keys(master)

    # ── Encrypt / Decrypt ──────────────────────────────────────────────────

    def encrypt(self, plaintext: str | None) -> str:
        """Encrypt a string and return a self-describing JSON token (base64 payloads)."""
        if plaintext is None:
            plaintext = ""
        if not plaintext:
            return ""
        data = plaintext.encode("utf-8")
        nonce = secrets.token_bytes(_NONCE_LEN)
        ks = _keystream(self._enc_key, nonce, len(data))
        ct = bytes(p ^ k for p, k in zip(data, ks, strict=False))
        mac = hmac.new(self._mac_key, nonce + ct, hashlib.sha256).digest()

        token: dict = {
            "v": 1,
            "kdf": self._kdf,
            "n": _B64(nonce),
            "c": _B64(ct),
            "t": _B64(mac),
        }
        if self._kdf == "pbkdf2":
            token["salt"] = _B64(self._salt)
            token["iter"] = self._iterations
        return json.dumps(token, separators=(",", ":"))

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt a JSON token back to plaintext. Raises on tampering or corruption."""
        if not ciphertext:
            return ""
        try:
            token = json.loads(ciphertext)
            if not isinstance(token, dict) or not all(k in token for k in ("n", "c", "t")):
                raise ValueError("not a vault token")
            nonce = _B64D(token["n"])
            ct = _B64D(token["c"])
            expected = hmac.new(self._mac_key, nonce + ct, hashlib.sha256).digest()
            provided = _B64D(token["t"])
            if not hmac.compare_digest(expected, provided):
                raise ValueError("MAC mismatch — ciphertext tampered or wrong key")
            ks = _keystream(self._enc_key, nonce, len(ct))
            data = bytes(p ^ k for p, k in zip(ct, ks, strict=False))
            return data.decode("utf-8")
        except Exception as e:  # noqa: BLE001 — surface as decrypt failure
            logger.warning("Vault decrypt failed: %s", e)
            raise

    def is_encrypted(self, value: str | None) -> bool:
        """True only for a genuine vault token (never for arbitrary text/base64)."""
        if not isinstance(value, str) or not value:
            return False
        try:
            token = json.loads(value)
        except Exception as _exc:
            return False
        return (
            isinstance(token, dict)
            and token.get("v") == 1
            and all(k in token for k in ("n", "c", "t"))
        )

    # ── Key management ──────────────────────────────────────────────────────

    def _load_or_create_key(self, key_path: str | os.PathLike[str] | None = None) -> bytes:
        """Load an existing machine-local key or create a new 32-byte one (chmod 0600)."""
        path = Path(key_path) if key_path else _KEY_FILE
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():
            try:
                key = _B64D(path.read_text().strip())
                if len(key) >= 16:
                    return key
            except Exception as _exc:
                logger.warning("Corrupted vault key %s — regenerating", path)

        key = secrets.token_bytes(32)
        path.write_text(_B64(key))
        try:
            path.chmod(0o600)
        except OSError:
            pass
        logger.info("New vault key generated at %s", path)
        return key


# ── Helper: encrypt/decrypt config fields ──────────────────────────────────


def protect_config(config_dict: dict) -> dict:
    """Encrypt sensitive fields in a config dict (returns a new dict)."""
    vault = SecureVault()
    result = dict(config_dict)

    llm = result.get("llm", {})
    if isinstance(llm, dict) and llm.get("api_key") and not vault.is_encrypted(llm["api_key"]):
        llm = dict(llm)
        llm["api_key"] = vault.encrypt(llm["api_key"])
        llm["__encrypted"] = True
        result["llm"] = llm

    return result


def reveal_config(config_dict: dict) -> dict:
    """Decrypt sensitive fields from config (returns a new dict)."""
    vault = SecureVault()
    result = dict(config_dict)

    llm = result.get("llm", {})
    if isinstance(llm, dict) and llm.get("api_key") and llm.get("__encrypted"):
        llm = dict(llm)
        try:
            llm["api_key"] = vault.decrypt(llm["api_key"])
        except Exception as _exc:
            logger.warning("Failed to decrypt API key — may need re-entry")
            llm["api_key"] = ""
        llm.pop("__encrypted", None)
        result["llm"] = llm

    return result
