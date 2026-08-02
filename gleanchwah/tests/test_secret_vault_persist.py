"""Tests — SecretVault encrypted persistence at rest (F4 closure)."""

import json
import os
import sys
import tempfile

from gleanchwah.security.secrets import SecretVault
from gleanchwah.security.vault import SecureVault


def test_save_and_load_encrypted():
    key = b"z" * 32
    vault = SecretVault({"db_password": "s3cr3t!", "token": "abc"}, vault_key=key)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "vault.json")
        vault.save(p)
        with open(p, encoding="utf-8") as f:
            text = f.read()
        # At rest the secret must NOT be recoverable from the raw file.
        assert "s3cr3t!" not in text
        assert SecureVault(key=key).is_encrypted(text)
        # Round-trip restores the plaintext values.
        loaded = SecretVault.from_file(p, vault_key=key)
        assert loaded.resolve("db_password").value == "s3cr3t!"
        assert loaded.resolve("token").value == "abc"
        # File content is encrypted at rest — that is the real protection.
        # On POSIX we additionally verify owner-only mode (0o600); Windows
        # has no POSIX permission model so os.chmod(0o600) is a no-op there.
        if sys.platform != "win32":
            mode = os.stat(p).st_mode & 0o777
            assert mode == 0o600


def test_legacy_plaintext_still_loads():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "plain.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(json.dumps({"a": "b"}))
        loaded = SecretVault.from_file(p)
        assert loaded.resolve("a").value == "b"
